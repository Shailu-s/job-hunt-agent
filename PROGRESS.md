# Job Hunt Agent Improvement Progress

Last updated: 2026-07-18

## Objective

Increase the number of genuinely applicable backend and blockchain jobs without
adding noise. Target worldwide remote roles workable from India, remote roles
within India, and hybrid roles within India.

## Working rules

- Complete tasks in priority order unless a prerequisite blocks progress.
- Add or update automated tests for every policy or parser change.
- Record commands and results in the work log below.
- Do not weaken eligibility merely to inflate the daily job count.
- Keep the `Apply now` feed high confidence; introduce a separate `Review` feed
  for promising jobs with uncertain eligibility.

## Progress

| ID | Task | Status | Acceptance check |
|---|---|---|---|
| P0.1 | Centralize Candidate Eligibility policy | Complete | Discovery and scoring consume one policy; India hybrid is accepted |
| P0.2 | Synchronize `config/profile.json` with `general-1 copy.pdf` | Complete | Qiro/current dates/contact links and recent evidence are present |
| P0.3 | Improve role-specific scoring context | Complete | Backend evidence is no longer omitted by the 15-skill truncation |
| P0.4 | Add scraper parser fixtures | Complete | web3.career layout/date/company/location regression is tested |
| P0.5 | Add source-health and funnel anomaly guards | Complete | Zero dated jobs and all-skip runs are surfaced as failures/alerts |
| P0.6 | Harden OpenAI failure handling | Complete | connection/timeouts retry; failed scoring does not silently lose jobs |
| P0.7 | Make Sheet dedup fail closed | Complete | auth/read failure cannot masquerade as an empty Sheet |
| P1.1 | Expand backend/blockchain search vocabulary | Complete | Go, distributed systems, platform, EVM, L2 and Web3 backend queries covered |
| P1.2 | Replace blanket title exclusions with profile policy | Complete | infrastructure/staff/full-stack/lead roles are evaluated, not blindly dropped |
| P1.3 | Introduce `Apply now` and `Review` lanes | Complete | uncertain but plausible jobs remain visible without polluting high confidence |
| P1.4 | Add canonical cross-source deduplication | Complete | same company/title job is merged despite different source URLs |
| P2.1 | Add BNB Chain ecosystem source | Skipped | Owner requested that the Getro API task be ignored |
| P2.2 | Add direct Greenhouse/Lever/Ashby company-board adapters | Complete | stable ATS jobs include real dates, locations, and apply URLs |
| P2.3 | Refactor discovery into source adapters plus one runner | Complete | shared freshness/health/metrics behavior has one interface |
| P2.4 | Add structured `DiscoveryRun` funnel reporting | Complete | fetched → fresh → eligible → relevant → new → scored → pushed is recorded |
| P3.1 | Deepen canonical Job model and identity | Complete | date provenance and snapshots do not rely on shared mutable dictionaries |
| P3.2 | Improve Sheet application workflow | Complete | eligibility, confidence, resume variant, applied/follow-up fields supported |
| P3.3 | Create backend and blockchain resume variants | Complete | each scored job selects the relevant evidence/resume variant |

## Decisions

- Current user preference overrides the old remote-only policy: hybrid roles
  within India are eligible.
- BNB Chain's Getro board blocks ordinary automated HTTP clients and advertises
  API access. Do not add bot-evasion scraping; prefer authorized access or the
  underlying companies' ATS boards.
- The existing Google Sheet is the tracking adapter, but its current 115-row
  backlog means precision and workflow must improve before maximizing volume.

## Work log

### 2026-07-15 16:38 IST — Started

- Converted the architecture, search, Sheet, and resume audit into this ordered
  implementation ledger.
- Preserved the user's untracked `general-1 copy.pdf`; no cleanup or Git mutation.
- Baseline from the audit: 11 tests pass; July 15 fetched 780 jobs but pushed 0;
  the Sheet contains 115 job rows.
- Next: implement P0.1 with policy tests before changing production behavior.

### 2026-07-15 16:40 IST — P0.1 complete

- Added `stages/eligibility.py` as the single profile-driven location and work-
  authorization policy used by discovery and scoring.
- Changed intended behavior: hybrid roles within India are eligible; foreign
  hybrid and onsite-only roles remain ineligible.
- The scorer now respects the deterministic eligibility decision instead of
  inventing a location restriction for an already-accepted job.
- Replaced duplicated scorer location prose with rules rendered by the policy.
- Verification: `python -m unittest discover -s tests -v` — 14 tests passed;
  `python -m py_compile agent.py stages/*.py` — passed.
- Next: P0.2, synchronize the candidate profile with the supplied resume.

### 2026-07-15 16:41 IST — P0.2 complete

- Updated `config/profile.json` from `general-1 copy.pdf`: Qiro Finance is now
  current, Tokamak has an end date, Syvora naming matches the supplied resume,
  and the current GitHub/LinkedIn/email details are present.
- Added current Qiro vault/accounting evidence, Tokamak RAG adoption, current
  cross-chain/AI skills, and recent projects.
- Recorded job preferences explicitly, including India hybrid eligibility.
- Verification: JSON parsing passed and all 14 tests passed.
- Next: P0.3, select role-specific skills and achievements for scoring and cover
  letters instead of truncating the first 15 profile skills.

### 2026-07-15 16:43 IST — P0.3 complete

- Replaced first-15-skill truncation with per-job skill selection.
- Added per-job selection of three verified resume achievements.
- Cover letters now receive role-specific evidence and up to 1,500 characters
  of the job description.
- Added tests proving backend roles receive gRPC/PostgreSQL/AWS context and vault
  roles receive current Qiro ERC-4626 evidence.

### 2026-07-15 16:43 IST — P0.4 complete

- Added a saved web3.career 2026-layout fixture and parser regression test.
- Fixed relative age parsing for hours, days, weeks, months, and years; the July
  15 `12h` format now becomes a known date instead of silently becoming today as
  an unknown date.
- Verification: 17 tests passed; Python compilation passed.
- Next: P0.5, quarantine structurally unhealthy source output and fail loudly on
  anomalous all-skip scoring runs.

### 2026-07-15 16:45 IST — P0.5 complete

- web3.career output is quarantined if fewer than 50% of fetched jobs contain
  real dates; this turns a parser layout change into a visible source failure.
- Runs with at least 10 scored jobs and zero P1/P2/P3 results now abort before a
  Sheet write instead of reporting a misleading success.

### 2026-07-15 16:45 IST — P0.6 complete

- OpenAI connection and timeout errors now use the existing 1s/2s/4s retries.
- A job that still cannot be scored is retained as a capped P3 review candidate
  with `scoring_status=fallback`; it no longer disappears from the run.

### 2026-07-15 16:45 IST — P0.7 complete

- Sheet URL reads now raise `SheetAccessError` on authentication, credentials,
  or read failures instead of returning an unsafe empty set.
- Verification: 23 tests passed; Python compilation passed.
- Next: P1.1, expand search vocabulary while keeping per-query volume bounded.

### 2026-07-15 16:47 IST — P1.1 complete

- Added bounded searches for senior Go backend, Go distributed systems,
  blockchain infrastructure, L2 rollups, and EVM engineering.
- Removed UAE-specific searches that consumed runtime but did not match the
  stated location policy; foreign coverage remains through remote USA/global
  listings and niche remote boards.
- India JobSpy searches no longer force `is_remote=True`, allowing hybrid jobs
  to reach deterministic eligibility while onsite jobs are still rejected.
- Added configuration tests; 25 tests now pass.
- Next: P1.2, remove blanket exclusions that hide relevant infrastructure,
  staff, technical-lead, security, and blockchain full-stack roles.

### 2026-07-15 16:49 IST — P1.2 complete

- Removed blanket title blocks for Staff/Principal, infrastructure, technical
  lead, security engineer, and full-stack roles.
- Kept hard blocks for management, non-engineering functions, and clearly wrong
  stacks; relevant adjacent roles must still pass the core-signal filter and
  scoring.
- Added regression coverage for five adjacent senior role families; 26 tests
  pass.
- Next: P1.3, map high-confidence jobs to `Apply now` and uncertain/P3/fallback
  jobs to `Review` using the existing Sheet Status column.

### 2026-07-15 16:51 IST — P1.3 complete

- Added `Apply now` for P1/P2 and `Review` for P3/fallback jobs.
- Reused the existing Sheet Status column, so no migration is required.
- Existing manually edited statuses are untouched; only newly appended rows use
  the lanes.
- Verification: 27 tests passed; Python compilation passed.
- Next: P1.4, deduplicate against both canonical company/title identity and URL
  across prior Sheet rows.

### 2026-07-15 16:54 IST — P1.4 complete

- Added a canonical company/title fingerprint that normalizes HTML entities,
  senior-title variants, remote/hybrid markers, punctuation, case, and common
  corporate suffixes.
- Discovery and Sheet writes deduplicate by URL plus fingerprint; prior Sheet
  rows are now considered before scoring even when a new source URL appears.
- Unknown/`nan` companies deliberately do not produce fingerprints.
- Verification: 30 tests passed; Python compilation passed.

### 2026-07-15 16:54 IST — P2.1 awaiting API access

- Verified that Getro returns an explicit API-access message to automated HTTP
  requests for the BNB Chain board, including robots/sitemap/RSS paths.
- Will not add proxy or bot-evasion scraping. To enable the board directly, the
  owner must obtain access from `api@getro.com`.
- Proceeding with P2.2: underlying company Greenhouse/Lever/Ashby boards provide
  a compliant and more stable alternative.

### 2026-07-15 16:58 IST — P2.2 complete

- Added official JSON adapters for Greenhouse, Lever, and Ashby.
- Configured seven live-verified boards: Fireblocks, Consensys, Offchain Labs,
  Ledger, Alchemy, Eigen Labs, and OP Labs.
- All adapters preserve real date, location, remote signal, description, company,
  and direct job URL before entering the standard freshness/eligibility/relevance
  funnel.
- Added normalization tests covering all three ATS formats.
- Endpoint slug validation returned HTTP 200 for all configured boards. A combined
  live Python funnel check was interrupted by the execution environment after DNS
  delays, so the first scheduled run must confirm live fetched/kept counts.
- Updated `README.md`, `AGENT.md`, and `CLAUDE.md` for the new eligibility policy,
  lanes, deduplication, and sources.
- Verification: 31 tests passed; Python compilation passed.
- Next: P2.3, move source implementations behind adapters and one discovery runner
  before adding more sources.

### 2026-07-15 — P2.1 closed

- Owner requested that the BNB/Getro API task be ignored. No further work will
  be spent on API access or board scraping; direct company ATS sources remain.

### Checkpoint commit

- `26d6d09` — Improve job eligibility, scoring, and source coverage.

### 2026-07-15 — P2.3 complete

- Added `SourceAdapter` and one `run_sources` interface for all eight active
  source families.
- The runner owns freshness, unknown-date policy, required-date health checks,
  unhandled adapter failures, durations, and uniform source summaries.
- Removed repeated fetch/filter/summary orchestration from `discover_jobs`.
- Added runner behavior and failure-containment tests.
- Verification: 33 tests passed; Python compilation and diff checks passed.
- Next: P2.4, preserve the source summary and every funnel count in a structured
  `DiscoveryRun` result rather than log-only strings.

### Checkpoint commit

- `84b69ab` — Centralize discovery source execution.

### 2026-07-15 — P2.4 complete

- Added structured `DiscoveryRun` with raw/fresh, deduped, eligible, relevant,
  and per-source results.
- Added timestamped `generated/run_metrics_*.json` artifacts containing the
  complete funnel through Sheet push, scoring fallbacks, lanes, and source
  health/durations.
- Early no-job and no-new-job exits also persist metrics.
- Verification: 34 tests passed; Python compilation and diff checks passed.
- Next: P3.1, remove shared dictionary mutation from discovery snapshots and
  make normalized job/date provenance explicit.

### Checkpoint commit

- `83db23b` — Record structured job funnel metrics.

### 2026-07-15 — P3.1 complete

- Added frozen `JobPosting` normalization with explicit `source` versus
  `unknown` date provenance.
- Unknown dates are now blank instead of being falsely written as today's date.
- Discovery stages use deep independent tuple snapshots; enrichment and scoring
  receive copies and cannot rewrite earlier artifacts.
- Source adapters retain the existing dictionary interface while normalization
  invariants live in one model.
- Verification: 36 tests passed; Python compilation and diff checks passed.
- Next: P3.2, extend the Sheet tracking workflow while preserving current rows
  and manually edited statuses.

### Checkpoint commit

- `d841d15` — Preserve immutable job discovery snapshots.

### 2026-07-15 — P3.2 complete

- Extended the Sheet from 12 to 18 columns by appending Eligibility, Confidence,
  Resume Variant, Applied Date, Follow-up Date, and Notes.
- Header upgrade only appends new headers; it does not rewrite existing rows or
  manually edited Status values.
- New scored jobs carry deterministic eligibility and confidence values.
- Updated the rebuild script to use the same row interface as normal writes.

### 2026-07-15 — P3.3 complete

- Added ATS-oriented `resumes/BACKEND-GO.md` and
  `resumes/BLOCKCHAIN-SOLIDITY.md` variants based on the supplied resume.
- Added deterministic per-job resume selection; the chosen variant is written to
  the Sheet and uses the existing role-specific evidence selection.
- Verification: 38 tests passed; Python compilation and diff checks passed.
- Remaining action: observe the next scheduled live run and use its structured
  metrics to tune source/query thresholds. No additional Getro/BNB API work is
  planned.

### Final implementation checkpoint

- `c5bae13` — Add application workflow and resume variants.
- Full verification after commit: 38 tests passed; Python compilation passed.

## 2026-07-17 Coverage Diagnosis

No pipeline behavior was changed during this diagnosis.

- The July 17 run fetched 1,566 listings, retained 715 fresh listings, deduped
  them to 515, accepted 206 by location, retained only 23 by relevance, found
  four not already in the Sheet, and pushed three.
- The primary India coverage defect is deterministic: 81 India listings were
  rejected because an ordinary office location had no remote/hybrid keyword.
  This prevents Bengaluru, Hyderabad, and Pune office roles from reaching the
  relevance model.
- The relevance vocabulary is overly centered on Go and blockchain. Of 206
  location-eligible listings, 183 were removed before AI scoring: 111 for no
  recognized signal and 72 by the blocklist.
- Search acquisition is missing broad, language-flexible SDE titles and major
  India employers' first-party career pages. The existing seven direct ATS
  boards are mainly Web3 companies.
- Cross-day Sheet deduplication correctly reduces repeated listings, so daily
  additions should not be treated as the only health measure. Active inventory,
  newly discovered jobs, source coverage, and eligible funnel counts are all
  required.
- Current false positives include networking `L2/L3`, trading, client operations,
  and US-only roles with misleading remote flags. These need explicit regression
  cases before search volume is expanded.
- Upgrading the model alone cannot solve the coverage problem because 492 of the
  515 deduped listings never reached scoring on July 17.

## Finalized Search Policy

### Role scope

- Include backend roles using Go, Python, JavaScript, TypeScript, Node.js, or
  Rust, plus language-flexible Software Engineer and SDE roles.
- Include SDE I, SDE II, SDE III, Senior, Staff, and Principal levels when the
  job otherwise fits. Junior roles are eligible only when disclosed compensation
  clears the applicable floor.
- Include full-stack roles with meaningful backend work in an accepted language;
  exclude pure frontend and mobile roles.
- Include Solidity, smart-contract, protocol, EVM, Ethereum/Geth, blockchain
  backend, L2/rollup, DeFi, Web3, P2P, distributed-systems, indexer, MEV, SDK,
  and blockchain developer-tooling roles.
- Include software-heavy SRE roles requiring Go, Python, or Rust and substantial
  distributed-systems development. Exclude operations-heavy SRE and DevOps.
- Include software-heavy application, smart-contract, protocol, and blockchain
  security engineering. Exclude SOC, compliance, network security, cloud
  security, and DevSecOps.
- Exclude specialist roles centered on Java, Kotlin, Scala, C#, PHP, Ruby, or
  C++, while retaining language-flexible SDE roles that mention them incidentally.
- Exclude cloud, data engineering, AI/LLM, pure infrastructure administration,
  management, sales, operations, and non-engineering roles.

### Geography and compensation

- Bengaluru, Hyderabad, and Pune: accept onsite, hybrid, or remote roles. If
  compensation is disclosed, require at least INR 30 LPA. If undisclosed,
  accept roles requiring more than three years of experience; technically
  relevant roles with both experience and salary missing go to `Review`.
- Other India cities: accept only when disclosed compensation is at least INR
  50 LPA.
- Foreign roles: require that the role can be performed remotely from India. If
  compensation is disclosed, require at least USD 50,000 annualized. If
  undisclosed, accept roles requiring more than three years of experience;
  technically relevant roles with both fields missing go to `Review`.
- Contract, freelance, and night-shift roles are permitted. Normalize hourly,
  monthly, and contract compensation to an annual comparison value without
  hiding the original terms.

### Freshness and publication

- Search published jobs only. Recruiter outreach and inbound-generation work are
  explicitly deferred.
- First-party company and ATS listings may be discovered up to 90 days old when
  the application endpoint remains live. Recheck them daily and archive them as
  soon as the application closes.
- Aggregator-only listings without a verifiable first-party application page may
  be at most 14 days old.

## Executable Plan

Each item is an independently testable checkpoint and should be committed after
its acceptance checks pass. Implementation begins only after owner approval of
this plan.

| ID | Deliverable | Status | Acceptance check |
|---|---|---|---|
| C0 | Freeze a labeled coverage/precision benchmark | Complete | July 17 policy boundaries, India/global remote cases, and known false positives are committed as fixtures |
| C1 | Introduce normalized eligibility facts | Complete | City, work arrangement, remote geography, employment type, experience range, salary/currency/period, normalized compensation, and evidence provenance are represented independently |
| C2 | Implement the finalized geography/compensation policy | Complete | Preferred-city office roles pass; other-city and disclosed-pay floors behave exactly as documented; uncertain roles route to `Review` |
| C3 | Replace narrow relevance rules with a role taxonomy | Complete | All included role families pass fixtures and every excluded family fails; `L2/L3` networking cannot impersonate blockchain L2 |
| C4 | Expand the search-query matrix | Complete | 38 backend-language, flexible SDE, blockchain-specialist, full-stack, software-SRE, and software-security queries are bounded and carry query provenance |
| C5 | Add India first-party employer coverage | Complete | PhonePe, Postman, CRED, and Google Careers official sources are configured; live Google parsing returned 20 India jobs |
| C6 | Add global remote and published Web3 recruiter feeds | Complete | Remotive, We Work Remotely, Arbeitnow, Jobicy, Plexus, RecruitBlock, and Proof of Talent adapters preserve source and application provenance |
| C7 | Add first-party liveness and active-inventory tracking | Complete | 90/14-day lifecycle, daily liveness, active artifacts, and protected physical archiving are implemented |
| C8 | Separate hard policy from AI classification/ranking | Complete | Role/location/pay exclusions are deterministic and AI receives only qualified or uncertain roles for ranking |
| C9 | Benchmark current and newer OpenAI models | Complete | Fixed evaluation compared quality, tokens, estimated cost, errors, and latency; `gpt-4o-mini` retained at 86.7% exact priority agreement |
| C10 | Extend the Sheet for auditability | Complete | 23 audit columns are appended while existing manual fields stay in place; applied/interview/offer rows are protected from archiving |
| C11 | Shadow-run, tune, and roll out | Complete | Live acquisition plus post-fix replay produced 103 relevant jobs (59 preferred-city India) with all benchmark exclusions blocked |

### Planned commit sequence

1. `Add job coverage benchmark fixtures` (C0)
2. `Model normalized job eligibility facts` (C1)
3. `Apply India and foreign compensation policy` (C2)
4. `Expand role taxonomy and relevance tests` (C3)
5. `Broaden traceable job search queries` (C4)
6. `Add first-party India career sources` (C5)
7. `Add global remote and Web3 published sources` (C6)
8. `Track job liveness and active inventory` (C7)
9. `Separate AI ranking from hard eligibility` (C8)
10. `Benchmark and select scoring models` (C9)
11. `Expose search decisions in the Sheet` (C10)
12. `Validate expanded search in shadow mode` (C11)

### Rollout gates

- Do not optimize for a fixed number of daily Sheet rows. Report new jobs and
  the complete active inventory separately.
- No known hard-excluded fixture may enter `Apply now` or `Review`.
- Every rejection must expose a machine-readable reason and the evidence used.
- Source failures must not be reported as zero available jobs.
- Search expansion remains in shadow mode until a reviewed sample demonstrates
  materially higher India and global-remote recall with acceptable precision.
- Existing manually managed Sheet fields and user-owned local files remain
  untouched throughout migration.

## Deferred

- Recruiter outreach, LinkedIn inbound generation, and direct messaging are a
  separate future project. This plan consumes only published job listings.
- BNB Chain/Getro API access remains intentionally out of scope; underlying
  company ATS listings and other published sources provide the supported path.

## 2026-07-17 Implementation Results

- Completed C0–C11 using behavior-first regression tests and checkpoint commits.
- Test suite increased from 38 to 61 passing tests; Python compilation and Git
  whitespace validation pass.
- Live shadow acquisition completed in 3m17s with 2,544 fetched, 1,487 fresh,
  and 1,113 deduplicated listings. One JobSpy query failed on an unsupported
  Google Jobs country value; the source recorded the error and continued.
- The post-fix replay retained 355 geographically/compensation-eligible jobs and
  103 role-relevant jobs, including 59 in Bengaluru, Hyderabad, or Pune. The
  prior July 17 run retained only 23 relevant jobs in total.
- Replay admitted none of the labeled role, geography, compensation, networking
  L2, AI, cloud, firmware, testing, trading, operations, or foreign-location
  false positives.
- Offline fallback scoring kept all 103 qualified jobs visible: two `Apply now`,
  101 `Review`, zero silent skips. The high Review count is expected because
  many aggregators omit both salary and explicit experience; live AI ranking
  cannot override that deterministic uncertainty lane.
- Model benchmark retained `gpt-4o-mini`: 86.7% exact priority agreement and an
  estimated $0.00025 for the fixture, versus 60% for both evaluated GPT-5.6
  variants.
- The first live write is permitted only after this shadow checkpoint; scheduled
  runs will use the same tested policy and append-only Sheet migration.
- First production attempt was stopped before Sheet writes after live scoring
  showed generic fact-missing jobs being over-promoted to P1. Added a tested
  calibration guard: uncertain-policy jobs remain P3/`Review` while preserving
  their AI fit score, P1 requires direct stack/domain evidence, and cover letters
  are generated only for P1 `Apply now` jobs. Artifact resume avoids rescraping
  after an interrupted scoring run.
- A second pre-write review caught spaced/abbreviated frontend titles, plain
  JavaScript roles without backend evidence, and OpenShift/Kubernetes platform
  operations. Added regression cases and made artifact resume reapply the latest
  deterministic filters before scoring.
- Final production artifact run revalidated 110 jobs, removed five newly covered
  noise titles, skipped 11 Sheet duplicates, and scored 99 jobs with zero API
  errors. Liveness withheld four dead listings and 94 new rows were appended.
- The Sheet upgraded additively from 18 to 41 columns. Inventory checked 25 old
  unapplied rows and moved all 25 closed/expired listings to `Archive`.
- Read-only post-write verification: 208 active Sheet rows, 41 columns, 323 total
  archived rows, 29 `Apply now`, 85 `Review`, and 94 legacy `To Apply` rows.
- Final verification: 63 tests pass, Python compilation passes, and all C0–C11
  deliverables are complete.

## 2026-07-18 Sheet Feedback and Scheduler Hardening

- Reviewed the user's GOOD/BAD markings. Four foreign-restricted LinkedIn rows
  arrived with blank locations and descriptions, while the positively marked
  remote row resolved to India. The missing upstream facts—not the intended
  geography policy—were the false-positive path.
- Added bounded concurrent enrichment from LinkedIn's public guest job detail
  before eligibility. Unresolved LinkedIn/Indeed/Google locations now fail closed
  unless the listing explicitly states an India-compatible remote scope.
- Tightened remote-scope recognition: generic claims such as serving customers
  “worldwide” or having a “global team” no longer imply worldwide remote work.
- Added Web2/Web3 classification without another visible column. Source now reads
  `Web3 • linkedin` or `Web2 • linkedin`, and every day is sorted Web3 first,
  Web2 second, then by score.
- Simplified the Sheet view by hiding audit/automation columns while preserving
  them for deduplication, liveness, compensation rules, and later diagnosis.
  Existing manual Priority, Status, Notes, and application data remain attached
  to their rows.
- Fixed a malformed scraped salary token that caused the latest local scheduled
  run to exit before writing. Salary numbers now require at least one digit.
- Verification: 70 tests pass, including blank LinkedIn location, misleading
  worldwide prose, Web2/Web3 labeling, simple Sheet view, and malformed salary
  regressions. Python compilation and whitespace validation pass.
- Full live-source/no-write replay completed in 4m25s: 2,537 fetched, 1,473
  fresh, 1,047 deduplicated, 306 location-eligible, and 70 role-relevant jobs;
  scoring completed without the prior salary-parser crash.
- Applied the simplified view to all 219 live rows. Every Source is labeled,
  the eight user-marked GOOD/BAD rows were preserved, and audit columns were
  hidden rather than deleted.
- Pushed implementation commit `3290ce6` to `origin/main`. GitHub Actions remains
  scheduled daily at 02:30 UTC (08:00 IST), with five recent scheduled runs
  successful; GitHub may start scheduled workflows later during queue delays.
- The loaded local launchd backup remains scheduled at 12:00 IST. Its recorded
  last exit is the pre-fix salary-parser failure; the same acquisition/scoring
  path completed successfully in the post-fix no-write replay above.

### 2026-07-21 — Date Found visibility correction

- User feedback identified that `Date Found` was absent from the simplified
  Sheet view. Its data was preserved, but column K had been included in the
  H–K hidden audit range.
- Narrowed that range to H–J and explicitly unhide K whenever the agent refreshes
  the view, keeping `Date Found` visible and editable after every scheduled run.
- Added a regression assertion for both the hidden range and explicit K-column
  visibility. All 70 tests pass.
