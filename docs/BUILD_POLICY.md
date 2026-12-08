# Build Policy (CI/CD)

This is the binding CI/CD policy for PEJIP. Every change, by a person or by Claude,
must comply with it. When the policy changes, update this file in the same change
(see [Keeping this policy current](#keeping-this-policy-current)). The coding
practices shared with Babu's other repositories (strict typing, complexity limits,
supply chain, licenses, guardrails for AI-written code, errors and logging,
mutation, property-based and visual tests) are in
[CODING_STANDARDS.md](CODING_STANDARDS.md) and bind in the same way.

_Owner: Babu (@madduri-ops). Last updated: 2026-12-08._

## 1. Code quality and coverage

- **Line coverage:** 100%.
- **Branch coverage:** 95%, measured across functional, integration and system tests.
- **Lint:** must pass; the lint step fails when warnings exceed a set threshold.
- **Coverage ratchet:** a committed coverage baseline is the enforced threshold. It is
  raised on `main` whenever coverage improves and never goes down.

## 2. Testing

- Every bug fix adds matching functional, integration and/or system tests.
- Non-functional aspects of the app are tested: performance, security, reliability,
  accessibility, and others as they apply.
- **API smoke test:** every endpoint is exercised against the real running server.
- **Build-artifact check:** verifies that dev/demo-only code is stripped from
  production builds.

## 3. Security gates

Security gates must **fail the build**. No `|| true`, no `continue-on-error`, no
forcing exit code 0.

| Gate | Blocks the build | Reported only (uploaded as artifacts) |
|---|---|---|
| Secrets scanning | Any finding | n/a |
| SAST | High, critical | Medium, low |
| DAST (against the real app surface) | High, critical | Medium, low |
| Dependency audit | High, critical | Medium, low |

## 4. Pipeline shape

Staged pipeline, in this order:

1. Lint
2. Unit tests
3. In parallel: integration tests, SAST, system tests
4. DAST

CI hygiene:

- Cancel superseded runs.
- Skip CI on docs-only changes.
- Run the heaviest gates on pull requests.
- Upload coverage, DAST and system-test reports as artifacts.

## 5. Deployment and infrastructure

- Continuous deploy on `main`.
- Cloud auth via OIDC; no long-lived keys. One exception, approved by Babu on
  2026-10-05: the ranking routine's key (ADR-0008), which opens only the two
  ranking endpoints, is held on AWS only as a hash, and is rotated every 90 days.
- Post-deploy health gate that polls a health endpoint.
- Infrastructure as code (Terraform), including alarms.

### 5.1 AWS hosting

PEJIP runs on AWS as its own application, isolated from the CyberSecurity-KRI
dashboard. The full decision is [ADR-0001](adr/0001-aws-hosting-isolated-from-kri.md).

- **Account and region:** AWS account `275704950192`, region `us-west-2` (shared with
  KRI); isolation comes from separate resources, scoped IAM and separate state.
- **Nothing shared with KRI:** PEJIP has its own Terraform state, VPC, ALB, ECR
  repository, ECS cluster and service, IAM roles, KMS key, secrets, log groups, SNS
  topic and alarms. No PEJIP Terraform references a KRI resource, and no KRI resource
  is granted access to PEJIP's. The GitHub OIDC identity provider is the one
  account-wide object both use; PEJIP reads it with a data source and does not manage it.
- **Naming:** every resource name starts with `pejip-` (`pejip-prod` for the
  environment-scoped ones); secrets live under `pejip/`, logs under `/ecs/pejip-prod`,
  metrics in the `PEJIP` namespace.
- **Tags:** provider `default_tags` set `Project = "PEJIP"`, `Application = "pejip"`,
  `Environment`, `ManagedBy = "Terraform"`, `Owner = "Babu"` and
  `Repository = "madduri-ops/PEJIP"`; resources holding career data add
  `DataClassification = "personal"`. `Project` is a cost allocation tag and the
  PEJIP AWS Budget filters on it.
- **Terraform state:** S3 bucket `pejip-tfstate-275704950192`, key
  `pejip/prod/terraform.tfstate`, versioned, encrypted with the `alias/pejip` KMS key,
  public access blocked, S3 native locking.
- **Deploy identity:** GitHub Actions assumes `pejip-github-deploy` (trusts only
  `main` of `madduri-ops/PEJIP`) to deploy, and `pejip-github-plan` (pull requests,
  read only) for `terraform plan`. Both are scoped to `pejip` resource ARNs. Trust
  matches GitHub's OIDC `sub` claim with immutable IDs
  (`repo:madduri-ops@289717107/PEJIP@1404604379:...`), so a renamed or re-created
  repository cannot assume them. Role
  ARNs are GitHub Actions variables; no AWS keys exist in GitHub or the repo.
- **Images:** ECR repository `pejip` with immutable tags (commit SHA and release
  version), scan on push, last 10 images kept.
- **Hostname:** `job-search.zephyr-mcg.com`, with DNS at Babu's registrar.
- **Infra gates:** pull requests touching `infra/` run `terraform fmt`, `validate`,
  `tflint`, then checkov (any failed check blocks; a skip must be inline with a
  reason), then `terraform plan` with the plan role.
- **Changes to hosting** (account, region, a shared resource, a wider IAM scope) need
  a new ADR that supersedes ADR-0001.

## 6. Alerting

- Email alerts on CI failure.
- Email alerts on deploy success and on deploy failure.

## 7. Documentation and review

- **Architecture docs** live in `docs/architecture/`: a system overview, the component
  catalogue, data flow, and diagrams written in Mermaid so they render on GitHub and
  diff in review.
- **Design docs** live in `docs/design/`, one file per feature, covering its purpose,
  interfaces, data model, and the trade-offs taken.
- **Docs change with the code:** a pull request that changes architecture, a
  component's responsibilities, an interface or API, a data model or schema, an
  external integration, or infrastructure updates the affected architecture and
  design docs in the same PR. A new feature adds its design doc in the PR that
  introduces it. The PR template carries a docs checkbox, and stale or missing docs
  block the merge the same way a failing gate does.
- **The portal's Settings page stays true:** Settings tells Babu what PEJIP searches
  for, when it runs, how it ranks and what it keeps. A pull request that changes any
  of those (search words or locations, sources or alert set-up, the schedule, the
  ranker, scoring, retention, or what is shared) updates `settings_body` in
  `src/pejip/portal/render.py` and its tests in the same PR. The PR template
  carries a checkbox for it.
- Architecture decision records live in `docs/adr/`. A significant decision gets an
  ADR, and the architecture and design docs are updated to reflect it.
- Security posture and reporting live in `docs/SECURITY.md`.
- **README as the entry point:** `README.md` opens with the project's philosophy (what
  we are building, why, how, and how we measure success), followed by the standard
  sections (status, getting started, project structure, contributing, security,
  license). Those sections link to the canonical docs (this policy, `CONTRIBUTING.md`,
  `docs/SECURITY.md`, `docs/architecture/`, `docs/adr/`) rather than repeating them,
  and to the product specification in `docs/spec/`; each fact lives in one place. A
  pull request that changes the project's purpose, approach or success measures, or
  adds or moves a canonical doc, updates the README in the same PR. Changes to the
  philosophy sections need Babu's approval, since they are written in their voice.
- **Code review by Claude** is kept to the pull requests that need it, and kept
  token-frugal:
  - Only high-risk PRs are reviewed: IAM/Terraform security, sign-in/auth, handling of
    Babu's personal data, and ranking/scoring logic. Other PRs get no review.
  - For a high-risk PR, Claude recommends a review with a one-line reason and runs it
    only after Babu says yes.
  - The review covers the diff plus its surrounding code, never the whole repo.
  - Effort is low by default; high only for security and personal-data changes.
  - Keep PRs small.

## 8. Branching and merging

Trunk-based development, since every merge to `main` deploys:

- Work happens on short-lived feature branches cut from `main`, one branch per change.
- Changes reach `main` only through a pull request, and only when every gate is green.
- Pull requests are squash merged.
- No direct pushes to `main`.
- **Auto-merge when green:** once a pull request is ready, complies with this policy and
  passes every gate, Claude squash merges it without waiting to be asked. A PR with a
  failing gate, a merge conflict, an unresolved review thread or an open question is
  not merged. A PR that loosens a gate still waits for Babu's explicit approval, and a
  high-risk PR (section 7) waits for Babu's yes or no on the review recommendation.
- **Branch protection as code:** the `main` protection rules are checked in at
  `.github/rulesets/main.json` (required status checks, PR required, squash only,
  no force pushes or deletions) and applied to the repository from that file.
  Any change to the rules goes through a PR that edits it.

## 9. Dependencies and local checks

- **Dependabot:** `.github/dependabot.yml` opens weekly update PRs for every package
  ecosystem in the repo, GitHub Actions included. When a new ecosystem is added
  (npm, pip, Docker, Terraform), it is added to `dependabot.yml` in the same change.
  Dependabot PRs pass the same gates as any other PR.
- **Pre-commit hooks:** `.pre-commit-config.yaml` runs fast checks before each commit:
  secrets scanning, whitespace and file hygiene, and the lint and format tools for
  each language in the repo. CI runs the same hooks, so skipping them locally does
  not skip them.
- **Contributor guide:** `CONTRIBUTING.md` explains the local setup, how to run the
  hooks and tests, and the branch and PR flow. It is updated when any of those change.

## 10. Data privacy

PEJIP holds Babu's career data: profile, compensation, preferences, applications and
notes. It is treated as personal data.

- **Encryption:** personal data is encrypted at rest (cloud KMS-managed keys) and in
  transit (TLS 1.2 or later). No plaintext copies in buckets, caches, test fixtures or
  CI artifacts.
- **Access:** only the app's own service identity and Babu can read it, with
  least-privilege IAM defined in Terraform. No public buckets or endpoints that
  return personal data without authentication.
- **Retention:** personal data, job postings and derived rankings are each
  kept for **90 days**. Expired data is deleted by a scheduled
  job that has its own tests. Backups follow the same retention.
- **Deletion and export:** a tested command deletes or exports all personal data on
  request.
- **Third parties:** personal data is sent to an outside service (an AI provider,
  for example) only when that service is listed in `docs/SECURITY.md` with what is
  sent and why, and only with the minimum fields the task needs.
- **Test data:** tests and demos use synthetic data, never real personal data.

## 11. Job source rules

- **Allowed sources only:** a job source is used only when its terms of service or
  API terms permit automated access for this use. Each source is recorded in
  `docs/sources.md` with a link to its terms, the access method (official API, feed or
  page fetch), its rate limit and the date its terms were last reviewed. A source not
  listed there is not fetched.
- **Robots and terms:** page fetchers honour `robots.txt`. No login-walled scraping,
  CAPTCHA bypassing or rotating identities to evade limits.
- **Rate limits on every fetch:** every source client goes through a shared limiter
  with a per-source budget, backoff on 429 and 5xx responses, and a clear user agent.
  A fetch path that bypasses the limiter fails review, and the limiter has tests.
- **Terms change:** when a source's terms stop allowing our use, it is disabled in
  the same change that updates `docs/sources.md`.

## 12. AI quality

- **Versioned prompts:** prompts live in the repo as files with a version, never
  inline strings built at runtime. Every ranking and explanation records the prompt
  version and model that produced it.
- **Evaluation set:** a committed test set of job postings with expected rankings and
  reasons is the quality bar. A change to a prompt, model, ranking logic or scoring
  weights runs the evaluation in CI, and the PR fails if scores drop below the
  committed baseline. Like coverage, the baseline only goes up. CI gates every PR
  on the free replay of committed model output; the paid run against the live
  model runs only when a PR is labelled `live-eval`, by hand with Babu's OK, when a
  prompt or the model changes (Babu's approval, 2026-10-05, PR #42).
- **Explanations cite evidence:** every "why this role" explanation cites the
  specific facts it relies on (posting text, company data, profile fields), and each
  citation resolves to stored source data. An explanation with an unsupported claim
  fails its tests.
- **Failure handling:** model errors, timeouts and malformed output are handled and
  tested; a failed ranking is shown as unranked, never as a made-up result.

## 13. AI cost limits

- **Monthly cap:** total AI spend is capped at **$100 per month**.
  Calls go through one client that tracks spend and refuses new non-essential
  calls once the cap is reached.
- **Alerts:** email alerts at **50% of the cap and at every further 10%** (60%, 70%,
  80%, 90%, 100%), configured in Terraform alongside the other alarms.
- **Visibility:** spend is recorded per feature and per model so the cost of each
  feature is known.
- **Cost in review:** a PR that adds an AI call or changes a model states its
  expected monthly cost.
- **Ranking routine:** ranking done by the Claude Code routine on Babu's plan
  (ADR-0008) makes no API calls, so it costs nothing beyond the plan and the cap
  and alerts above don't see it. Its size is bounded by `ai.max_jobs_per_run`.

## 14. Observability

- **Structured logs:** logs are structured (JSON) with a request or job id that ties
  related entries together.
- **Metrics and traces:** each service emits metrics (request rate, errors, latency,
  fetch counts per source, AI calls and spend) and distributed traces across
  fetching, ranking and the API.
- **No personal data in logs:** logs, metrics, traces and error reports never contain
  personal data or secrets. Logging goes through a redaction layer, and a test
  asserts that known personal fields are redacted.
- **Alarms:** alarms on error rate, failed fetch runs and stalled pipelines are
  defined in Terraform and email Babu, in line with section 6.

## 15. Releases

- **Semantic versioning:** releases are tagged `vMAJOR.MINOR.PATCH`.
- **Changelog:** `CHANGELOG.md` is updated in each PR that changes user-visible
  behaviour, and each release lists its changes.
- **Tested rollback:** each deploy can be rolled back to the previous release with
  one documented command or workflow. Rollback is exercised in CI or a staging
  environment, and a failed post-deploy health gate rolls back automatically.
- **Data migrations:** schema migrations are backward compatible with the previous
  release so a rollback does not break on the new schema.

## 16. Confidentiality

PEJIP's repository is public, so everything committed here is published.

- **Only cleared material is published.** Nothing about Zephyr's other products,
  clients or plans goes in this repository, its issues, PRs or release notes
  unless Babu has cleared it.
- **Never published:** patent material, PRD or design details of other Zephyr
  products (CyberSecurity-KRI, ASIMP, the AI assessment), client names or client
  data, and Babu's private inputs (ADR-0009 keeps those outside the repository).
- Every PR carries a confidentiality checkbox in its template.
- Copyright: "© Zephyr Consultants LLC. All rights reserved." See `LICENSE`.

## Keeping this policy current

- This file is the source of truth in the repo. The same policy is also kept in the
  PEJIP project instructions; when the policy changes, update both in the same change.
- Policy changes go through a pull request that edits this file and bumps the
  "Last updated" date.
- Gates may be tightened at any time. Loosening a gate (lower threshold, non-blocking
  severity, skipped check) requires Babu's explicit approval in the PR.
