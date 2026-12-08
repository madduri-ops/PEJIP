# Coding Standards

_Owner: Babu (@madduri-ops). Last updated: 2026-12-08._

These coding practices were approved by Babu on 2026-12-08 for all Zephyr
repositories (zephyr-mcg, PEJIP, CyberSecurity-KRI and ASIMP), and are kept
the same across them. They add to [BUILD_POLICY.md](BUILD_POLICY.md) and are
binding in the same way: a gate that enforces one of them may be tightened at
any time, and loosened only with Babu's explicit approval in the PR.

Sections 9, 10, 12 and 13 of the approved list were not adopted, so the
numbering skips them to stay the same in every repository.

## 1. Strict typing everywhere

- Python is checked with `mypy --strict` over application code, CI scripts and
  tests. JavaScript is checked by TypeScript with `strict` (through `checkJs`
  until a file is converted to TypeScript).
- Where a code base starts with type errors, the errors are counted per file in a
  committed baseline that may only shrink (the same ratchet as section 2). New
  files start at zero.
- A suppression (`# type: ignore`, `@ts-ignore`, `@ts-expect-error`) needs a
  `reason:` on the same line (section 5).

## 2. Complexity and size limits

So that code written with AI help stays small enough to review:

| Limit | Value |
|---|---|
| Cyclomatic complexity per function | 10 |
| Lines per function | 60 |
| Lines per file | 500 |
| Parameters per function | 5 |
| Nesting depth | 4 |

Code that already breaks a limit is listed in `.complexity-baseline.json`. The
gate fails when a new breach appears or a listed one gets worse, and also when a
listed one improves until the baseline is lowered (`--update`), so the baseline
only shrinks. It cannot be raised by the tool; raising it by hand is loosening a
gate.

## 3. Supply chain

- **SBOM:** every CI run and every release produces a CycloneDX SBOM of what
  ships, with SHA-256 checksums, uploaded as artifacts and attached to releases.
- **Provenance:** signed build provenance (`actions/attest-build-provenance`)
  for release artifacts and images where the plan allows it. Private
  repositories on the current GitHub plan cannot store attestations, so they
  ship SBOM plus checksums now and add provenance when the plan changes
  (Babu's choice, 2026-12-08).
- **Signed commits and tags:** `main` requires signed commits (a ruleset rule
  Babu sets in the GitHub UI), and release tags are signed.
- **Pinned inputs:** GitHub Actions are pinned to commit SHAs; dependencies are
  pinned exactly or by lockfile, and Dependabot keeps them current.

## 4. Dependency licenses

Every dependency that ships must carry an allowed license:

`MIT`, `MIT-0`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`, `ISC`, `0BSD`,
`PSF-2.0`, `Python-2.0`, `Unlicense`, `CC0-1.0`, `BlueOak-1.0.0`, `MPL-2.0`
(used unmodified).

Anything else fails the build, including GPL, AGPL, LGPL, SSPL and an unknown
or missing license. A package can be let through only by an entry in
`.license-exceptions.json` that names its exact license and the reason, for
example a build-only tool that is never distributed:

```json
{ "some-package": { "license": "LGPL-3.0-only", "reason": "build tool only, not shipped" } }
```

An exception is a gate change and needs Babu's approval in the PR.

## 5. Guardrails for AI-written code

- **New dependencies need a reason.** The PR says why each new dependency is
  needed, why the standard library or an existing dependency will not do, and
  its license.
- **Fixes start with a failing test.** A bug fix first adds a test that fails on
  the old code (in its own commit, or shown in the PR), then the fix.
- **Names are checked against the docs.** A new API, flag, option or config key
  is confirmed against the library's documentation for the pinned version, and
  the PR links it. No invented names.
- **No gate is loosened quietly.** CI scans the lines each PR adds and fails on
  anything that silences a check (`|| true`, `continue-on-error: true`,
  `--exit-code 0`, `noqa`, `type: ignore`, `eslint-disable`, `@ts-ignore`,
  `@ts-nocheck`, `@ts-expect-error`, `pragma: no cover`, `nosec`, `nosemgrep`)
  unless the same line carries `reason: <why>`. A loosened threshold or a
  skipped gate also needs Babu's approval in the PR.

## 6. Errors and logging

- **Typed errors:** each module raises its own error types (subclasses of a
  small project hierarchy), never bare `Exception`/`Error` with a string, so
  callers can handle them precisely.
- **Nothing swallowed:** no empty `except`/`catch`, no catch-all that hides the
  cause. An error is handled, wrapped with context and re-raised, or logged and
  surfaced. Lint enforces this where the language allows.
- **Structured, redacted logs:** logs are JSON with a level, a message, an event
  name and a request or job id. Secrets, tokens and personal or client data
  never reach logs; logging goes through one redaction layer with a test that
  proves it.
- **User-facing errors** say what failed and what to do, without stack traces or
  internal details.

## 7. Mutation testing

Core logic (scoring, ranking, risk formulas) is mutation tested, because 100%
coverage does not prove the tests catch bugs. It runs weekly and on demand, not
as a required PR check, since it is slow. The mutation score has a committed
baseline that only goes up; a drop opens a failing run that is fixed like a red
build.

## 8. Property-based tests

Scoring formulas and other pure functions with numeric inputs get
property-based tests (Hypothesis for Python, fast-check for JavaScript) for
their invariants: bounds, monotonicity, symmetry and determinism.

## 11. Visual regression

Every product UI has Playwright screenshot tests of its key pages at fixed
viewports. Each PR's screenshots are compared with a reference: committed
baselines, or the base branch rendered in the same CI job. An intended change
is approved in the PR (an updated baseline, or the `visual-change` label), so
the reviewer sees the before, after and diff.

## How PEJIP applies them

| Practice | In PEJIP |
|---|---|
| 1. Strict typing | `mypy --strict` over `pejip`, `ci` and `tests` (Lint job), since ADR-0002. No baseline needed. |
| 2. Complexity limits | `python -m ci.quality_ratchet python src ci tests` (Lint job), with the existing breaches in `.complexity-baseline.json`. Ruff's Pylint rules (`PL`) still apply on top. |
| 3. Supply chain | `Licenses and SBOM` job: CycloneDX SBOM of the installed wheel and SHA-256 checksums; on `main`, signed build provenance for the wheel and SBOM. The deploy workflow adds an image SBOM (Syft, OS packages included) and provenance for the image that deploys. Releases attach the wheel, SBOM, checksums and provenance. PEJIP is public, so attestations are free. |
| 4. Licenses | `python -m ci.license_gate` over the runtime dependencies of the wheel (`Licenses and SBOM` job). |
| 5. Guardrails | `python -m ci.guardrails` over the PR diff (Lint job), plus the PR template. |
| 6. Errors and logging | Ruff's `BLE`, `TRY` and `S110` rules, typed errors per module, JSON logs through the redaction layer in `pejip.logs` with its test (policy section 14). |
| 7. Mutation testing | mutmut on `pejip/scoring.py` weekly (`.github/workflows/mutation.yml`), held to `.mutation-baseline.json` (86.12% on 2026-12-08) by `ci/mutation_gate.py`. |
| 8. Property-based tests | Hypothesis in `tests/unit/test_scoring_properties.py`: bounded, order-independent weighted strength; freshness never rises with age; bands never drop as the score rises. |
| 11. Visual regression | `Visual regression` job: six portal pages at desktop and mobile from the sample data, main versus the PR in the same job (`tests/visual/snapshots.py`). |
