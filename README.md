<div align="center">
  <img src="frontend/app/icon.svg" alt="Signal Stack mark" width="72" height="72" />
  <h1>Signal Stack</h1>
  <p><strong>Clarity today. Advantage tomorrow.</strong></p>
  <p>From scattered signals to strategic clarity.</p>
  <p>
    <img src="https://img.shields.io/badge/Next.js-15-151922?style=flat-square&amp;logo=next.js" alt="Next.js 15" />
    <img src="https://img.shields.io/badge/React-19-151922?style=flat-square&amp;logo=react" alt="React 19" />
    <img src="https://img.shields.io/badge/TypeScript-151922?style=flat-square&amp;logo=typescript" alt="TypeScript" />
    <img src="https://img.shields.io/badge/FastAPI-151922?style=flat-square&amp;logo=fastapi" alt="FastAPI" />
    <img src="https://img.shields.io/badge/Python-3.11-151922?style=flat-square&amp;logo=python" alt="Python 3.11" />
    <img src="https://img.shields.io/badge/SQLite-151922?style=flat-square&amp;logo=sqlite" alt="SQLite" />
  </p>
</div>

## Contents

- [Project overview](#project-overview)
- [Problem and motivation](#problem-and-motivation)
- [Evidence-to-Decision Intelligence Engine](#evidence-to-decision-intelligence-engine)
- [Product capabilities](#product-capabilities)
- [Four intelligence categories](#four-intelligence-categories)
- [System architecture](#system-architecture)
- [Intelligence processing pipeline](#intelligence-processing-pipeline)
- [Source discovery and qualification](#source-discovery-and-qualification)
- [Adaptive founder interview](#adaptive-founder-interview)
- [Evidence integrity, change detection and deduplication](#evidence-integrity-change-detection-and-deduplication)
- [Strategic ranking](#strategic-ranking)
- [Monday Morning Brief](#monday-morning-brief)
- [Weekly and monthly automation](#weekly-and-monthly-automation)
- [Technology stack](#technology-stack)
- [Application screenshots](#application-screenshots)
- [Local installation](#local-installation)
- [Environment configuration](#environment-configuration)
- [Usage workflow](#usage-workflow)
- [Testing and verification](#testing-and-verification)
- [Three-company demonstration](#three-company-demonstration)
- [Assignment deliverables](#assignment-deliverables)
- [Repository structure](#repository-structure)
- [Security considerations](#security-considerations)
- [Cost and limitations](#cost-and-limitations)
- [Developer attribution](#developer-attribution)

## Project overview

I built Signal Stack as a local company-intelligence prototype: it researches a company, captures founder context, discovers and monitors sources, analyses collected material and prepares a decision-oriented weekly brief. A Next.js interface talks to a FastAPI service; SQLAlchemy stores the workspace in SQLite by default, and Groq supplies structured model outputs for AI-dependent steps.

This is a prototype, not a hosted, authenticated multi-tenant service. Implementation, offline tests and partial live checks are distinct from a completed live acceptance demonstration; I describe that distinction in [testing and verification](#testing-and-verification).

## Problem and motivation

Founders have to interpret customer feedback, competitor moves, market developments and internal context that arrive in different places and at different levels of reliability. A generic summary can hide where a claim came from or why it matters. I wanted a workflow that preserves the path back to the material, makes the ranking inspectable and leaves consequential source decisions with a person.

## Evidence-to-Decision Intelligence Engine

My central design decision is to separate **what was collected** from **what the system infers**. The engine retains source and record context, looks for a matching quotation, attaches model-generated analysis and uses a visible weighted score to order signals. The brief brings these elements together for review rather than presenting the model's output as established fact.

A source URL establishes provenance; a source's reliability is a separate assessment. A matching quotation shows that words appear in collected text, not that the source is truthful, that the evidence is strong enough, or that an interpretation follows from it. Every strategic implication and action remains a proposal for human judgment.

## Product capabilities

| Area | Implemented workflow |
| --- | --- |
| Company context | Research a company from its name, website and optional context; inspect the profile and its evidence references. |
| Founder interview | Generate company-specific questions, capture answers and bounded follow-ups, and persist interview state. |
| Sources and competitors | Discover candidates, inspect qualification and source status, approve, reject or pause sources, and reassess against context. |
| Collection and intelligence | Crawl approved sources, ingest supported internal documents, identify changes, analyse records and inspect ranked signals with evidence. |
| Briefs | Generate, read and print a Monday Morning Brief, track actions and export Markdown. |
| Operations | Configure and trigger automation, inspect job status and logs, and review source-audit recommendations. |

These are implementation capabilities, not a claim that every live workflow has been completed or that every candidate will be reachable.

## Four intelligence categories

| Category | Intended perspective | Examples of material |
| --- | --- | --- |
| Customers | Needs, friction and feedback | Public discussions, reviews and other relevant customer sources |
| Competitors | Competitive activity and positioning | Qualified competitor sites and public updates |
| Market | External shifts affecting the company | Industry news, regulation and public market sources |
| Internal | Founder-supplied context and operational evidence | Interview answers and permitted uploaded documents |

Internal material is user-provided, not independently verified public evidence. The discovery process and availability of sources vary by company.

## System architecture

```mermaid
flowchart LR
    User[Founder / reviewer] --> UI[Next.js workspace]
    UI -->|relative /api proxy| API[FastAPI service]
    API --> DB[(SQLAlchemy · SQLite by default)]
    API --> Research[Research and interview]
    API --> Discovery[Discovery and qualification]
    API --> Crawl[Approved-source collection]
    API --> Analysis[Analysis and deterministic ranking]
    API --> Brief[Brief and action tracking]
    Research --> Groq[Groq model API]
    Discovery --> Groq
    Analysis --> Groq
    Brief --> Groq
    Discovery --> Public[Public websites and optional RSS search]
    Crawl --> Public
    Scheduler[APScheduler / GitHub Actions configuration] --> APIJobs[Weekly pipeline / monthly audit]
    APIJobs --> DB
```

The scheduler invokes backend jobs; the diagram is conceptual and does not imply an independently deployed service. Details and boundaries are in the [technical overview](docs/TECHNICAL_OVERVIEW.md).

## Intelligence processing pipeline

```mermaid
flowchart LR
    A[Company research] --> B[Founder interview]
    B --> C[Discover candidates]
    C --> D[Human source review]
    D --> E[Crawl approved sources / ingest documents]
    E --> F[Hash and compare content]
    F --> G[Evidence-linked analysis]
    G --> H[Score and rank]
    H --> I[Brief and recommended actions]
    I --> J[Review and monitor]
    J --> C
```

I keep discovery, qualification, approval and monitoring separate. A source can be pending or rejected rather than automatically entering the crawl. Partial results, provider failures and insufficient evidence must be read as such; the pipeline is not a guarantee that a brief can be produced for every run.

## Source discovery and qualification

Discovery uses public company context, model suggestions and publicly reachable links, including one-hop links and sitemaps. Optional Google News RSS search is disabled by default. Public queries exclude founder interview answers. The system fetches candidate content, records a reason and excerpt for assessment, and keeps candidate history; competitor proposals require corroborating evidence. A successful fetch or model assessment is not verification of relevance or truth.

New candidates remain **pending** until a person approves them. Discovery is bounded by timeouts and worker limits; fetched candidate text and assessment state are retained so a later run can resume queued or provider-deferred work. Network workers that have timed out cannot always be forcibly cancelled. The isolated [discovery verifier](scripts/verify_discovery.py) can exercise this process without touching the default application database; it does not approve sources or run the entire pipeline.

## Adaptive founder interview

I use the researched profile to generate ten company-specific questions. Answers are stored one at a time; the system can offer a follow-up when an answer is vague, with at most three follow-ups per interview. Answers and interview metadata persist across server restarts. They help tailor the company's monitoring context and assessments, but they remain user-supplied statements rather than independently verified facts.

## Evidence integrity, change detection and deduplication

| Concept | What I retain or calculate | What it does **not** establish |
| --- | --- | --- |
| Provenance | Source URL, stored record and a quotation matched to collected content when available | The factual truth of the source or claim |
| Source reliability | A source-level reliability value used in scoring | Independent verification of each statement |
| Evidence strength | Whether a usable excerpt supports review of a record | That a quote alone proves a claim or entails generated prose |
| Strategic interpretation | Model-generated relevance, implications and suggested actions | An objective or validated business conclusion |

Exact content hashes identify duplicate content. For versions and near-duplicates I use normalized token Jaccard similarity; the thresholds distinguish minor and material changes heuristically, and cross-URL comparison is bounded to 500 recent records. This is not semantic equivalence or fact-checking. Brief generation selects analysed records with matching excerpts and filters unknown citation IDs and uncited draft items, but does not perform sentence-level entailment verification.

## Strategic ranking

The score is calculated from normalized components:

```text
Score = 100 × (0.25 × Relevance + 0.25 × Impact + 0.15 × Urgency
             + 0.15 × Credibility + 0.10 × Recency + 0.10 × Novelty)
```

| Component | How it is used |
| --- | --- |
| Relevance | Stored analysis relevance, averaged with strategic relevance when supplied |
| Impact and urgency | Stored AI assessments |
| Credibility | Source reliability; a default is used when a source is unavailable |
| Recency | Linear decay over a 30-day window from publication or discovery time |
| Novelty | Prior text similarity where available; otherwise a new/update heuristic |

The components and contribution explanation are stored with the score. **Deterministic aggregation does not make underlying AI assessments objectively correct.** Source reliability and similarity are also approximations, not proof of importance or truth.

## Monday Morning Brief

The brief has eleven fixed sections: Executive Summary; Company Snapshot; Customer Signals; Competitor Moves; Market & Regulatory Shifts; Founder Intelligence; Top Five Signals This Week; Strategic Implications; Risks & Watchlist; Recommended Actions; and Sources & Method. It draws on eligible analysed records and citations, with actions available for review and tracking. The application supports a print view and Markdown export; it does not provide a server-side PDF renderer or email delivery.

## Weekly and monthly automation

The weekly job runs **crawl → analysis → ranking → brief**, records stage results and reports incomplete work as failure. The monthly audit checks source reachability, duplicate URLs, observed inactivity and changes in relevance, then discovers potential additions and records recommendations. It does not automatically approve or delete sources; sparse history and temporary fetch errors can make the heuristics misleading.

APScheduler is disabled by default and uses a persistent job store and local single-instance lock when enabled. The repository also contains GitHub Actions schedule definitions. GitHub-hosted runners are ephemeral: a persistent external database and appropriate secrets/configuration are needed for data to survive runs. Configuration is not proof of successful timed operation; actual weekly and monthly production execution remains unverified.

## Technology stack

| Layer | Implementation |
| --- | --- |
| Interface | Next.js 15, React 19, TypeScript, Tailwind CSS, TanStack Query, Framer Motion |
| API and persistence | Python, FastAPI, Pydantic, SQLAlchemy; SQLite by default |
| AI | Groq API with schema-constrained outputs and application-side validation |
| Collection | HTTPX, Beautiful Soup, Trafilatura, feedparser and document parsers |
| Automation | APScheduler and GitHub Actions workflow definitions |
| Tests | pytest and Node's built-in test runner |

See the manifests for exact constraints and dependencies.

## Application screenshots

No application screenshots are committed in this repository. I do not substitute mock screens or illustrative images for verified product evidence. Run the application locally to inspect the interface; any screenshots captured during development outside the repository are not included here.

## Local installation

### Prerequisites

- Python **3.11.9**, successfully tested locally; Python 3.12 is included in the CI configuration but a configured matrix is not proof of a passing run.
- Node.js 20 or newer and npm; PowerShell on Windows for the commands below.
- Internet access and a Groq API key for AI-dependent and live network operations.

### Windows PowerShell

From the repository root, create a virtual environment, install dependencies and prepare a local configuration file. Do not overwrite an existing `.env` or database you need to keep.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item .env.example .env
notepad .env
cd frontend
npm.cmd ci
cd ..
```

Set `GROQ_API_KEY` and choose an available `GROQ_MODEL` in `.env`; never commit or share the key. In a first PowerShell terminal, from the repository root:

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

In a second PowerShell terminal, from the repository root:

```powershell
cd frontend
npm.cmd run dev
```

Open [http://localhost:3000](http://localhost:3000). Next.js proxies relative `/api` requests to `http://127.0.0.1:8000` by default. Use `npm.cmd` in PowerShell to avoid npm's PowerShell script execution-policy issue. Stop each server with `Ctrl+C`. With both running, the optional preflight checks configuration, health, model access and network reachability:

```powershell
.\.venv\Scripts\python.exe scripts\preflight.py
```

<details>
<summary>macOS / Linux alternative</summary>

From the repository root:

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
cp .env.example .env
# Edit .env locally before starting the services.
(cd frontend && npm ci)
(cd backend && ../.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000)
```

In a second terminal, run `cd frontend && npm run dev`. Open `http://localhost:3000`.

</details>

## Environment configuration

The backend loads repository-root `.env` before `backend/.env`; already-set environment variables take precedence. Restart services after changing configuration. See [`.env.example`](.env.example) for the full list.

| Variable | Guidance |
| --- | --- |
| `GROQ_API_KEY` | Local secret for Groq; leave out of source control, screenshots, logs and shared reports. |
| `GROQ_MODEL` | The example/default is `llama-3.3-70b-versatile`. The originally configured model returned HTTP 404 in live testing; `openai/gpt-oss-120b` passed local preflight. Set a model available to **your** account and verify current free-tier eligibility and limits with Groq; a successful call does not establish free-tier eligibility. |
| `DATABASE_URL` | Optional SQLAlchemy URL; unset uses `backend/signalstack.db`. Relative SQLite paths resolve against the process working directory. Back up existing data; use a separate path for verification. Other databases require a suitable driver and deployment configuration. |
| `ENABLE_SCHEDULER` | `0` by default; `1` enables the in-process APScheduler. Only enable it where a persistent process and database are intended. |
| `LLM_TOKENS_PER_MINUTE` | Default `8000`; shared token budget **within one process**, not across processes or other clients. Match it to provider limits. |
| `LLM_REQUESTS_PER_MINUTE` | Default `30` per process; coordinate externally if multiple processes share an account. |
| `LLM_MAX_WAIT_SECONDS` | Default `180`; bounds waiting for budget availability. Provider calls use bounded retries; quota errors can still cause partial work. |
| `DISCOVERY_TIMEOUT_SECONDS` | Default `240`; bounds a discovery run, which can be resumed. |
| `DISCOVERY_PUBLIC_RSS_SEARCH` | Default `0`; `1` opts into Google News RSS search and sends the public company name to Google. |
| `BACKEND_URL` | Server-side Next.js proxy target, default `http://127.0.0.1:8000`. |

## Usage workflow

1. Start both services and enter a company name, website and optional non-confidential context on the landing page.
2. Review research output and complete the founder interview; treat unverified profile claims and answers accordingly.
3. Discover sources and competitors; inspect each candidate's reason and evidence before approving, rejecting or pausing it.
4. Crawl approved sources and, if appropriate, upload permitted internal documents. Clearly label synthetic material.
5. Analyse collected records, inspect source excerpts and the scoring explanation, and review signals rather than relying on rank alone.
6. Generate and review a brief when qualifying evidence exists; track actions and use print or Markdown export as needed.
7. Configure automation and review job logs and audit recommendations. Record actual results and failures rather than assuming scheduled runs succeeded.

## Testing and verification

The following are **reported development results**, not a claim of a passing remote CI run:

| Scope | Reported result | Boundary |
| --- | --- | --- |
| Offline backend | 250 tests passed, with 4 warnings | Mocked and synthetic coverage does not prove live source quality or production operation. |
| Offline frontend | 5 tests passed; TypeScript, ESLint and production build passed; npm audit reported zero vulnerabilities | These results do not prove all user flows end to end. |
| Local live checks | Windows application startup and Groq preflight succeeded; MeetUniversity's website returned HTTP 200 | Model availability and network behavior are account- and time-dependent. |
| Live discovery | Yocket and Manya Group were qualified as **pending** sources; the latest fresh discovery evaluated 20 candidates and queued 10 additional assessments | Pending is not approved; queued assessments are not completed qualifications. |
| Remote GitHub Actions | The merged run is currently marked **failed** | I do not infer the cause or present it as passing. |

Three complete live company demonstrations, 20 approved MeetUniversity sources, 30 genuine collected records, three completed briefs and actual timed production pipeline execution remain **unverified**. The separate one-off scheduler proof does not establish a weekly or monthly production run. Python dependency audit reported three advisories for `soupsieve` 2.10; see [submission status](docs/SUBMISSION_STATUS.md).

<details>
<summary>Reproduce offline checks on Windows</summary>

From the repository root after installation:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
cd frontend
npm.cmd test
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
npm.cmd audit
cd ..
```

Results depend on the installed environment and package advisory data. The tests do not require a live Groq call.

</details>

## Three-company demonstration

I use three inputs to exercise different contexts: **MeetUniversity** (university discovery and admission assistance), **Razorpay** (payments and business banking), and **Apollo Hospitals** (healthcare). The inputs are defined in [`scripts/demo_companies.json`](scripts/demo_companies.json); they are not hardcoded as the only supported companies.

For each company, research and interview, review and approve sources, crawl, analyse, inspect evidence and generate a brief. Capture actual source and record counts, failures, provider limitations and job outcomes; distinguish pre-run data from a live action. Use only permitted uploads and label the included synthetic sample. Export actual database-backed results with [`scripts/export_reports.py`](scripts/export_reports.py) only after reviewing their contents for sensitive material. No complete reports or recording are claimed here. See the [demo script](docs/DEMO_SCRIPT.md) for the walkthrough.

For a narrower **discovery-only** check, select a new disposable database and run:

```powershell
.\.venv\Scripts\python.exe scripts\verify_discovery.py --db .\verification\meet.db --name MeetUniversity --website https://www.meetuniversity.com --context "University discovery and admission assistance" --run
```

Rerun with `--run --discovery-only` and the same arguments/database to resume source discovery without repeating competitor discovery. The verifier uses a marker to protect unrelated existing databases, does not approve sources and does not perform an interview, crawl or brief. Review outputs before sharing.

## Assignment deliverables

| Resource | Purpose |
| --- | --- |
| [Technical overview](docs/TECHNICAL_OVERVIEW.md) | Concise architecture, evidence boundaries and operational design |
| [Cost and limitations](docs/COST_AND_LIMITATIONS.md) | Cost assumptions and explicit product limitations |
| [Demo script](docs/DEMO_SCRIPT.md) | Proposed three-company walkthrough, not a completed recording |
| [Submission status](docs/SUBMISSION_STATUS.md) | Verified results, remaining acceptance gaps and dependency audit |
| [Discovery verifier](scripts/verify_discovery.py) | Isolated, resumable live discovery check |
| [Report exporter](scripts/export_reports.py) | Export reports and counts from the selected database |
| [Backend tests](backend/tests/) · [Frontend tests](frontend/tests/) | Executable regression coverage |
| [Historical scope / PRD](docs/PRD.md) | Internal scope and acceptance targets; not a substitute for the assignment |

No live report exports, demonstration recording or deployment link are represented as existing deliverables.

## Repository structure

```text
.
├── .env.example                 # Local configuration template (no credentials)
├── .github/workflows/           # Test and scheduled-job workflow definitions
├── backend/
│   ├── main.py, routes.py       # FastAPI application and endpoints
│   ├── config.py, db.py         # Settings, persistence and models
│   ├── research.py, interview.py, context.py
│   ├── discovery.py, discovery_pipeline.py, competitors.py
│   ├── crawler.py, safe_fetch.py, documents.py, dedup.py
│   ├── analysis.py, evidence.py, ranking.py, brief.py, brief_api.py
│   ├── automation.py, scheduler.py, jobs.py, audit.py
│   ├── run_weekly.py, run_audit.py
│   └── tests/                   # Backend regression tests and fixtures
├── frontend/
│   ├── app/                     # Next.js routes, theme and application icon
│   ├── components/              # Landing, workspace and shared UI
│   ├── lib/                     # API client, types and supporting logic
│   ├── tests/                   # Frontend tests
│   └── package.json             # Frontend scripts and dependencies
├── scripts/                     # Verification, export and local operations
├── demo_data/                   # Clearly labelled synthetic example data
├── docs/                        # Technical overview, demo and limitations
└── README.md
```

## Security considerations

The local prototype has no authentication or production multi-tenant isolation. Do not expose it publicly or use sensitive data without appropriate controls and consent. Uploads and fetched pages are untrusted; source text and user-provided documents may be sent to the external AI provider for analysis. Prompt boundaries and validation reduce but do not eliminate prompt injection. Network safeguards, URL checks, rate limits and robots handling are not a substitute for independent security review. Keep keys and databases private, review exports and logs, and never disable TLS verification to work around a network issue.

## Cost and limitations

I use open-source local components and Groq; the design does not require a paid API, but provider model eligibility, free-tier quotas and pricing may change. Local compute, network access and optional hosting or paid services can cost money. I have not verified a live bill or hosting cost. Restricted pages, rate limits, timeouts, heuristic source assessments and unsupported dynamic content can limit collection. There is no demonstrated hosted deployment, authentication, email delivery or server-side PDF generation. See [cost and limitations](docs/COST_AND_LIMITATIONS.md) for details.

## Developer attribution

I developed Signal Stack as an engineering prototype and documented its verified boundaries here. I used AI assistance during development and documentation; I remain responsible for reviewing the code, results and claims. Third-party components remain subject to their respective licenses and provider terms.
