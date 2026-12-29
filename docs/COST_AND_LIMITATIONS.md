# Cost and limitations

I used open-source local components and configured Groq for inference. No paid API is required by the design, but free-tier availability, model eligibility, quotas and pricing can change; check the provider before running. I have not verified a current live bill or deployed hosting cost. Local compute, bandwidth, and any optional paid provider or hosting usage may incur costs.

Crawling respects robots and does not bypass access controls. Restricted or dynamic pages may be unavailable. Discovery is bounded and uses one-hop public links and model suggestions, not a broad search index. Candidate qualification and relevance are probabilistic. Approval is always a human decision.

Matching quotations show provenance, not truth or entailment. AI interpretations, rankings, inferred opportunities and suggested actions need human review. Token similarity is an approximation, bounded to the latest 500 records for cross-URL matching, not semantic deduplication. Inactivity is estimated from collected evidence and cannot prove a site is inactive. Relevance decline requires at least two audit snapshots. Fetch failures may be temporary or caused by access restrictions.

Uploads are user-provided untrusted content and may be transmitted to Groq during analysis. Avoid confidential uploads without permission. Prompt-injection defenses and local network protections do not replace a security review. The prototype has no user authentication or production multi-tenant guarantees. No email transport, hosted deployment or server-side PDF renderer is provided; print or export Markdown.

The offline suite uses mocks and synthetic fixtures. No current three-company live demonstration, real target counts or actual report exports are asserted here. See [submission status](SUBMISSION_STATUS.md).

Python dependency audit reports three advisories for transitive `soupsieve` 2.10; the reported fixed versions are not available on the configured package index. See submission status for IDs.
