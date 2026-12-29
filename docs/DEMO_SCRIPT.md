# Three-company demonstration script

This is a proposed walkthrough (target eight minutes, maximum ten), **not** a completed recording or evidence of completed live runs. Use MeetUniversity, Razorpay and Apollo Hospitals. The current acceptance gaps and reported local checks are documented in [submission status](SUBMISSION_STATUS.md).

## Preparation

- Start the application using the [README](../README.md#local-installation), check the configured Groq model and account limits, and run the optional preflight. Keep credentials and terminal history off camera.
- Have the company inputs in [`scripts/demo_companies.json`](../scripts/demo_companies.json) ready. Existing data may be used only if it actually exists; label it as pre-run and do not describe it as live.
- The sample in `demo_data/` is synthetic. If used, label it explicitly and do not count it as genuine evidence.
- Record actual timestamps, source statuses, counts, errors and job outcomes. A reachable URL or model assessment does not verify a claim. Do not imply that targets are complete when they have not been observed.

## Walkthrough

| Time | Suggested action | Point to make |
| --- | --- | --- |
| 0:00 | Introduce the workspace and MeetUniversity input. | The application links collection, evidence and decisions, with human review. |
| 0:40 | Run or show company research and inspect the profile. | An evidence URL provides provenance, not proof that a claim is true. |
| 1:30 | Answer, skip or edit interview questions and show a follow-up if offered. | Questions adapt to company context; answers are user-provided. |
| 2:30 | Review the four source categories and candidate reasons. | Candidates remain pending until reviewed; show actual statuses and counts. |
| 3:15 | Inspect competitor candidates and approve or reject a source if appropriate. | Corroboration and model qualification still require human judgment. |
| 4:00 | Crawl approved sources; inspect any changes and duplicate results. | Report only observed results. Network failures and rate limits can limit collection. |
| 4:45 | Analyse a record and inspect its excerpt and score explanation. | Matching text is not independent fact-checking; scores combine assessments and heuristics. |
| 5:30 | Generate or show a real brief if sufficient eligible evidence exists. | Explain citations, generated interpretations and the eleven-section structure. |
| 6:15 | Review actions, print or export Markdown, and inspect automation logs. | Show actual persisted outcomes, not a promise that timed production jobs have run. |
| 7:00 | If permitted, demonstrate a clearly labelled synthetic upload and source audit. | Audit recommendations are heuristic and require review, not automatic deletion. |
| 7:40 | Switch to Razorpay and Apollo Hospitals if real outputs exist. | The same workflow supports different contexts; distinguish observed output from intended coverage. |
| 8:10 | Show [cost and limitations](COST_AND_LIMITATIONS.md) and [submission status](SUBMISSION_STATUS.md). | State remaining unverified targets and current CI status. |

## If a live step fails or has not been completed

- Show the actual error or partial result and explain it; do not fabricate counts, sources or brief contents.
- A previously generated result can be shown only if it exists and is identified as pre-run. Never present mock or synthetic material as real collected evidence.
- Review exports for secrets, private content and personal data before sharing. [`scripts/export_reports.py`](../scripts/export_reports.py) reads the selected database; an exporter is not itself a completed report.
- A one-off scheduler proof or workflow definition does not prove a timed weekly or monthly production run.
