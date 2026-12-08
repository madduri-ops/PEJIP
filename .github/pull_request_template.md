## Summary

What this change does and why.

## Verification

What was checked and how, and what was not checked.

## Checklist

- [ ] Follows `docs/BUILD_POLICY.md` and `docs/CODING_STANDARDS.md`; no gate loosened (or Babu has approved it in this PR)
- [ ] Tests added or updated; a bug fix starts with a test that fails on the old code
- [ ] Each new dependency has a reason here and an allowed license, or there are none
- [ ] New API names, flags and options were checked against the docs for the pinned version
- [ ] `CHANGELOG.md` has a line under `## Unreleased`, or this change is not user-visible
- [ ] Architecture and design docs updated in this PR (`docs/architecture/`, `docs/design/`, and an ADR in `docs/adr/` for a significant decision), or this change does not touch architecture, interfaces, data models, integrations or infrastructure
- [ ] The portal's Settings page still describes what PEJIP does (search, sources, schedule, ranking, retention, sharing), or this change does not touch any of those
- [ ] Confidentiality: nothing here that Babu has not cleared for a public repository; no patent, PRD, client or private details
