# ADR-0012: Adopt the coding standards shared across Babu's repositories

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Babu

## Context

PEJIP already had strict typing, a coverage ratchet and blocking security gates
(ADR-0002). On 2026-12-08 Babu approved one set of coding practices for all his
repositories (zephyr-mcg, PEJIP, CyberSecurity-KRI and ASIMP), so code written with
AI help stays reviewable, its supply chain can be proven to buyers, and no gate is
loosened quietly. The repository is public.

## Decision

Adopt [docs/CODING_STANDARDS.md](../CODING_STANDARDS.md), with these choices for PEJIP:

- Complexity and size limits are enforced by a shrink-only ratchet
  (`ci/quality_ratchet.py`, `.complexity-baseline.json`) rather than Ruff's `C90`,
  so the existing breaches are recorded once instead of suppressed line by line.
- Signed build provenance through GitHub artifact attestations, which are free on a
  public repository, for the wheel, the SBOM and the deployed image.
- Mutation testing with mutmut on `pejip/scoring.py`, weekly and not per PR, held to
  a baseline that only rises.
- Visual regression compares the PR with its base branch in one CI job instead of
  committed screenshots, so the browser and fonts are identical on both sides and no
  binary baselines go stale.
- A confidentiality rule (policy section 16) because everything here is public.

## Consequences

- New CI jobs: `Licenses and SBOM` and `Visual regression` (required), plus a
  weekly `Mutation testing` workflow.
- Every PR's added lines are checked for silenced checks; a suppression needs
  `reason:`.
- Dev dependencies added: Hypothesis, mutmut, Playwright, Pillow, cyclonedx-bom
  and pip-licenses (all permissive; dev only, not shipped).
- `opentelemetry-api` is pinned to 1.45.3: 1.46 deprecates the module FastAPI
  imports, which fails the warnings-as-errors test run. Lift it when FastAPI moves.
