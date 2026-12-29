# Technical overview

I designed Signal Stack as a local evidence-to-decision pipeline, with Next.js calling FastAPI via a relative `/api` proxy. SQLAlchemy persists companies, interviews, sources, records, reports and job history in SQLite by default. Groq receives schema-constrained prompts for research, assessment, analysis and drafts; this does not make its outputs factual.

## Flow and boundaries

1. Research fetches public pages and creates an initial company profile. An evidence URL indicates provenance, not proof that the text supports the claim.
2. Founder interview answers are persisted and used to tailor the monitoring context. Public discovery queries exclude confidential founder answers.
3. Discovery combines model proposals and links on public pages. Bounded requests, deadlines and a globally bounded number of potentially lingering network workers reduce resource exhaustion. Fetched candidate content is assessed for relevance with an excerpt; candidates remain pending until human approval. Competitor candidates require corroborating evidence but remain probabilistic.
4. The crawler uses approved sources, safe-fetch URL/network checks, robots rules, limits and rate control. Exact hashes detect duplicates. Versions and near-duplicate candidates are linked using normalized token Jaccard similarity; minor/material thresholds are heuristics and cross-URL comparisons are bounded to 500 recent records.
5. Analysis stores a quotation and deterministic ranking factors. A matching quotation proves only that text occurs in the fetched content, not that the source or interpretation is correct.
6. New briefs select only analysed records with matching excerpts, remove unknown citation IDs, and omit uncited draft items. They preserve quotation/provenance and label evidence as source-reported or user-provided. Generated statements are not sentence-level verified, so readers must review the underlying record.
7. Weekly automation calls crawl, analysis, ranking and brief in sequence, logs stage summaries and fails if a stage reports errors or no approved sources. Monthly source audit independently checks reachability, duplicate URLs, inactivity from observed record dates and declining relevance from earlier snapshots, then runs discovery and persists recommendations in job logs. It does not delete or approve sources; sparse data and relevance heuristics limit confidence.

Crawled pages and uploads are untrusted input. Prompt boundaries and validation reduce but do not eliminate prompt injection. The local prototype lacks authentication and tenant security guarantees appropriate for an internet deployment. Human approval remains necessary before source monitoring or removal.

## Operations and testing

Use the README for Windows setup and the isolated discovery-only verifier. SQLite schema creation and additive migration tests do not replace backups. The test suite uses mocks and synthetic fixtures, so it demonstrates implementation behavior, not real-world source quality or provider availability. Live company/interview/brief and scheduling acceptance remain pending. See [submission status](SUBMISSION_STATUS.md) and [cost and limitations](COST_AND_LIMITATIONS.md).
