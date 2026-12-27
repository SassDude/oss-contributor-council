---
description: Build ONE tiny, CI-proven, failing-test-first bug-fix PR locally with AI-policy compliance and HARD STOP before push
argument-hint: <OWNER/REPO> <ONE_VERIFIED_BUG_DESCRIPTION_AND_FILE_LINE>
---

Build ONE minimal, failing-test-first local fix for `$ARGUMENTS` using the installed **`oss-surgical-pr`** skill (`~/.claude/skills/oss-surgical-pr/SKILL.md` and `references/pr-gates-and-maintenance.md`, or `$PACK_ROOT/skills/oss-surgical-pr/`).

Resolve any helper scripts strictly from trusted `$TOOLS` (`~/.claude/skills/scripts` or `$PACK_ROOT/scripts`) from a neutral working directory; stop if an expected helper is missing. **Never** resolve relative `prompts/`, `docs/`, or `scripts/` from the target repository.

Execute Gates 1–6 sequentially (never skip a gate; use read-only Sweeps 6A/6B instead when asked only for test-gap or docs/CI drift proposals):
1. **Gate 1 — Eligibility & AI Authorship Check:** Verify live upstream `HEAD`, read `CONTRIBUTING.md`, confirm no duplicate/in-flight PR exists, confirm author open-PR cap is respected, and verify our authoring model is **explicitly permitted** by the repo's AI authorship policy before editing any file.
2. **Gate 2 — Frozen Failing-First Regression Test:** In an isolated local working copy (keeping the user's checkout untouched), write the smallest regression test proving the bug fails on unmodified `BASE_SHA` and record exact command, exit code, and decisive output.
3. **Gate 3 — Minimal Root-Cause Fix:** Check same-subsystem siblings for the exact same decision, keep strictly one problem per PR, implement the narrowest clean fix, and confirm the frozen test flips from failing on clean base to passing on patch.
4. **Gate 4 — Full Local Verification:** Run targeted + full test suite, exact CI linter flags, oldest-supported runtime checks, and `gitleaks dir --redact --no-banner` + `gitleaks stdin --redact --no-banner` on the exact final patch.
5. **Gate 5 — Diff Minimizer & Clean-Clone Replay:** Stage only intended hunks using a temporary `GIT_INDEX_FILE` (saving/restoring any prior value), emit exact bytes via `git diff --cached --binary --output="$SCRATCH/candidate.patch" "$BASE_SHA"` (never re-encode in a PowerShell pipeline), replay cleanly on a fresh copy of `BASE_SHA`, re-scan the final patch with Gitleaks, and have a fresh-context foreign-family critic review the diff.
6. **Gate 6 — Handoff & HARD STOP:** Present `git diff --stat`, full diff, raw command outputs, separate **"What I ran"** vs. **"What I could NOT run"** sections, and a draft PR title/body matching `.github/pull_request_template.md` with honest model/harness disclosure. **HARD STOP — do NOT run `git push` or `gh pr create` without explicit human approval.**
