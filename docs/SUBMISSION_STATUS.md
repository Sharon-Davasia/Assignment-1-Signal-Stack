# Submission status and evidence

This prototype has offline test coverage, not a verified live acceptance submission. Do not treat mock fixtures as evidence of real-world outcomes.

| Requirement | Status |
| --- | --- |
| Research, adaptive interview, discovery, source approval and reassessment | Implemented; three live interviews, 20 approved MeetUniversity sources and 5–10 qualified competitors remain unverified. |
| Collection, ranking, briefs, upload and export | Implemented; 30 real records and three actual current briefs remain unverified. Quotations do not prove generated claims. |
| Weekly pipeline | Scheduled crawl → analysis → ranking → brief; live scheduled execution remains unverified. |
| Monthly audit | Separate schedule, persistent health/duplicate/activity/relevance assessments and discovery recommendations; heuristic thresholds and live operation remain unverified. Human approval required. |
| Changes | Version history and token-similarity classifications implemented; bounded heuristic, not semantic verification. |
| Security | Network controls and untrusted-content handling exist; no authentication, independent security audit or complete prompt-injection defense. |
| Demonstration | Actual reports, counts and recorded demo remain to be captured locally. Do not use synthetic files as real evidence. |

## Offline verification (2026-12-01)

- Backend: 250 tests passed, including synthetic integrated API workflow and audit/change tests; 4 dependency/parser warnings.
- Frontend: 5 tests, typecheck, lint and production build passed; npm audit reported zero vulnerabilities.
- A one-off APScheduler proof fired against a disposable SQLite database and persisted its proof log. This does not prove an actual timed weekly/monthly pipeline.
- Python dependency audit reported three advisories for transitive `soupsieve` 2.10 (CVE-2026-126190, CVE-2026-126193, CVE-2026-126191); the reported fixed versions were not available from the configured package index. Review and update when available. This is not a comprehensive security assessment.

## Reported local live checks

Windows application startup succeeded with Python 3.11.9. The original configured Groq model returned HTTP 404; `openai/gpt-oss-120b` passed local preflight. A successful call does not establish free-tier eligibility for every account. MeetUniversity returned HTTP 200. Discovery qualified Yocket and Manya Group as pending sources, not approved sources. The latest fresh discovery evaluated 20 candidates and queued 10 additional assessments; queued work is not a completed assessment.

The merged GitHub Actions run is currently marked failed; its failure cause is not established here. Three complete live company demonstrations, 30 genuine records, three completed briefs and actual timed production pipeline execution remain unverified.
