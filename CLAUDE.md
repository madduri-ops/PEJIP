# CLAUDE.md

Guidance for Claude and other contributors working in this repository.

## Project

PEJIP (Personal Executive Job Intelligence Platform): a personal analyst that keeps
finding executive and senior-leadership roles, ranks which deserve attention, and
explains why. It is not a generic job board. The Phase 1 (FIND) product and
architecture reference is [docs/spec/FIND-build-specification.md](docs/spec/FIND-build-specification.md).

## Build policy

All work must follow [docs/BUILD_POLICY.md](docs/BUILD_POLICY.md). Read it before
adding code, tests, CI workflows or infrastructure. In short:

- 100% line coverage, 95% branch coverage, lint passing, coverage ratchet that never goes down.
- Security gates fail the build: secrets (any finding), SAST/DAST/dependency audit (high and critical).
- Every bug fix ships with tests that cover it.
- Never add `|| true`, `continue-on-error` or similar to make a gate pass.
- Trunk-based branching: one short-lived branch off `main` per change, merged only by PR with all gates green, squash merges, no direct pushes to `main`; branch protection lives in `.github/rulesets/main.json`.
- Once a PR is ready, follows this policy and passes every gate, squash merge it without waiting to be asked (except a PR that loosens a gate, which needs Babu's approval, and a high-risk PR, which waits for Babu's yes or no on the review recommendation).
- Code review by Claude is for high-risk PRs only (IAM/Terraform security, sign-in/auth, Babu's personal data, ranking/scoring logic): Claude recommends a review with a one-line reason and runs it only after Babu says yes, covering the diff plus surrounding code (never the whole repo), at low effort by default and high only for security and personal-data changes. Keep PRs small.
- Architecture docs (`docs/architecture/`) and per-feature design docs (`docs/design/`) are updated in the same PR as any change to architecture, interfaces, data models, integrations or infrastructure; significant decisions also get an ADR in `docs/adr/`.
- The portal's Settings page (`settings_body` in `src/pejip/portal/render.py`) is updated in the same PR as any change to what it describes: search words and locations, sources and alert set-up, schedule, ranker, scoring, retention or sharing.
- `README.md` leads with the philosophy (what, why, how, how we measure success), then standard sections that link to the canonical docs instead of duplicating them; update it in any PR that changes those, and get Babu's approval for philosophy changes.
- AWS hosting (policy section 5.1, ADR-0001): PEJIP runs in account `275704950192`, `us-west-2`, fully isolated from the KRI dashboard: own state bucket, VPC, ALB, ECR repo, ECS service, KMS key and IAM roles, all named `pejip-*` and tagged `Project = PEJIP`; GitHub deploys via the `pejip-github-deploy` OIDC role (main only). Never reference or modify KRI resources. The one long-lived secret is the ranking routine's key (ADR-0008, approved by Babu): it opens only `/api/ranking/*`, AWS holds just its hash, and it is rotated every 90 days.
- Dependabot covers every package ecosystem, pre-commit hooks run locally and in CI, and `CONTRIBUTING.md` stays current.

## Coding standards

[docs/CODING_STANDARDS.md](docs/CODING_STANDARDS.md) is binding, the same in all of
Babu's repositories: `mypy --strict`; complexity 10, 60-line functions, 500-line
files, 5 parameters and nesting 4, with existing breaches in the shrink-only
`.complexity-baseline.json`; SBOM, checksums and signed provenance; only allowlisted
dependency licenses (exceptions in `.license-exceptions.json`, with Babu's OK); a bug
fix starts with a failing test; a new dependency states its reason; API names are
checked against the docs; nothing silences a check (`noqa`, `type: ignore`,
`|| true` ...) without `reason:` on the same line; typed errors and redacted logs;
weekly mutation testing of scoring (`.mutation-baseline.json` only goes up);
Hypothesis properties for scoring; portal visual regression (label `visual-change`
for an intended change).

## Confidentiality

The repository is public. Never commit patent, PRD or design details of other Zephyr
products, client names or data, or Babu's private inputs (policy section 16). The
legal name is **Zephyr Consultants LLC**.

## Product policies

Sections 10 to 15 of the build policy, in short:

- **Data privacy:** career data is encrypted at rest and in transit, personal data, job postings and rankings kept for 90 days, never in logs or test fixtures, and shared with an outside service only when listed in `docs/SECURITY.md`.
- **Job sources:** fetch only sources listed in `docs/sources.md` whose terms allow it, honour `robots.txt`, and route every fetch through the shared rate limiter.
- **AI quality:** prompts are versioned files, ranking changes must pass the committed evaluation set, and every explanation cites its evidence.
- **AI cost:** all AI API calls go through one client that enforces the $100 monthly cap and alerts at 50% and every 10% after; a PR adding an AI call states its expected cost. Ranking by the Claude Code routine on Babu's plan (ADR-0008) makes no API calls and sits outside the cap.
- **Observability:** structured logs, metrics and traces, with personal data redacted and a test that proves it.
- **Releases:** semantic version tags, `CHANGELOG.md`, backward-compatible migrations and a tested rollback.

## Keeping the policy current

When the build policy changes (a new rule, a changed threshold, a gate added or
removed), update `docs/BUILD_POLICY.md` in the same change and bump its
"Last updated" date. The policy is mirrored in the PEJIP project instructions, so
those must be updated too. Do not let the code, CI config and policy drift apart:
if a change would violate the policy, either change the code or propose a policy
update explicitly.
