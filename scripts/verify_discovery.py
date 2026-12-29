#!/usr/bin/env python3
"""Non-destructive, isolated real-network discovery check; see --help.

Creates or reuses only a dedicated SQLite DB with a companion marker. It never
approves sources or resets data. Results may contain company/source details;
review before sharing. Secrets are read from local environment configuration.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'backend'))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, help='Dedicated SQLite database path; never use your existing application database')
    parser.add_argument('--name', required=True)
    parser.add_argument('--website', required=True, help='Public company homepage (http or https)')
    parser.add_argument('--context', default='', help='Non-confidential business context (never use secrets)')
    parser.add_argument('--run', action='store_true', help='After successful preflight, run research, competitor and source discovery')
    parser.add_argument('--discovery-only', action='store_true', help='Resume source discovery without repeating competitor discovery')
    args = parser.parse_args()

    path = Path(args.db).expanduser().resolve()
    marker = path.with_name(path.name + '.discovery-verification')
    # Explicit marker prevents accidentally opening or migrating an unrelated existing database.
    if path.exists() and not marker.is_file():
        parser.error('database already exists without the dedicated verification marker; choose a new path')
    if path == (ROOT / 'backend' / 'signalstack.db').resolve():
        parser.error('refusing to use the application default database')
    os.environ['DATABASE_URL'] = 'sqlite:///' + path.as_posix()
    os.environ['ENABLE_SCHEDULER'] = '0'

    import config
    import llm
    import safe_fetch

    result = {'mode': 'run' if args.run else 'preflight', 'database': str(path),
              'database_isolation': 'dedicated marker', 'provider': 'public links, sitemaps and optional public RSS search',
              'interview_verification': 'not performed', 'checks': {}, 'errors': []}
    start = time.monotonic()
    result['checks']['groq_key_configured'] = bool(config.get_settings().has_groq_key)
    result['checks']['configured_model'] = config.get_settings().groq_model
    try:
        page = safe_fetch.fetch(args.website, total_timeout=20, max_attempts=1)
        result['checks']['company_website'] = {'reachable': bool(page.ok and page.text), 'status': page.status}
    except safe_fetch.FetchError as exc:
        result['checks']['company_website'] = {'reachable': False, 'error': exc.as_detail()}
    if result['checks']['groq_key_configured']:
        try:
            # healthcheck makes a real schema-validated request to the configured model.
            llm.healthcheck()
            result['checks']['model_call'] = {'ok': True, 'note': 'availability tested; free-tier eligibility not established by a successful call'}
        except llm.LLMError as exc:
            result['checks']['model_call'] = {'ok': False, 'error': str(exc)}
    else:
        result['checks']['model_call'] = {'ok': False, 'error': 'GROQ_API_KEY is not configured'}

    ready = result['checks']['company_website'].get('reachable') and result['checks']['model_call']['ok']
    if args.run and ready:
        path.parent.mkdir(parents=True, exist_ok=True)
        marker.touch(exist_ok=True)
        import competitors
        import db
        import discovery
        import research
        from sqlalchemy import select

        db.init_db()
        with db.SessionLocal() as session:
            company = session.scalar(select(db.Company).where(db.Company.name == args.name, db.Company.website == args.website))
            if company is None:
                company = db.Company(name=args.name, website=args.website, context=args.context)
                session.add(company)
                session.commit()
                session.refresh(company)
            result['company_id'] = company.id
            if args.context and company.context != args.context:
                result['checks']['context'] = 'Existing context retained; supplied context was not applied.'
            try:
                if not (company.profile or {}).get('summary'):
                    research.research_company(session, company)
                result['research'] = {'status': 'profile available'}
            except Exception as exc:
                session.rollback()
                result['errors'].append({'stage': 'research', 'type': type(exc).__name__, 'detail': str(exc)[:500]})
            if (company.profile or {}).get('summary'):
                operations = [('discovery', discovery.discover)] if args.discovery_only else [('competitors', competitors.discover_competitors), ('discovery', discovery.discover)]
                for name, operation in operations:
                    try:
                        result[name] = operation(session, company)
                    except Exception as exc:
                        session.rollback()
                        result['errors'].append({'stage': name, 'type': type(exc).__name__, 'detail': str(exc)[:500]})
                sources = session.scalars(select(db.Source).where(db.Source.company_id == company.id)).all()
                events = session.scalars(select(db.DiscoveryCandidate).where(db.DiscoveryCandidate.company_id == company.id).order_by(db.DiscoveryCandidate.id.desc()).limit(100)).all()
                result['candidate_history'] = [{'url': e.original_url, 'channel': e.channel, 'result': e.result,
                    'reason': e.reason, 'evidence_url': e.evidence_url, 'evidence_excerpt': e.evidence_excerpt} for e in events]
                result['sources'] = [{'id': s.id, 'name': s.name, 'url': s.url, 'category': s.category,
                                      'status': s.status, 'reason': s.reason, 'feed_url': s.feed_url} for s in sources]
                result['approval_counts'] = {status: sum(s.status == status for s in sources)
                                             for status in ('pending', 'approved', 'paused', 'rejected')}
    elif args.run:
        result['errors'].append({'stage': 'preflight', 'detail': 'required checks failed; no database was changed'})
    result['elapsed_seconds'] = round(time.monotonic() - start, 2)
    result['limitations'] = ['Public RSS search is opt-in and sends the public company name; model-assessed relevance is not proof.',
                             'New sources stay pending; successful HTTP responses do not verify relevance or facts.',
                             'No sources are approved by this script. Free-tier model eligibility must be checked with the provider.']
    partial = args.run and any(result.get(stage, {}).get('status') == 'partial' for stage in ('discovery', 'competitors'))
    result['status'] = 'error' if result['errors'] or not ready else ('partial' if partial else 'ok')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result['status'] == 'error' else (2 if partial else 0)


if __name__ == '__main__':
    raise SystemExit(main())
