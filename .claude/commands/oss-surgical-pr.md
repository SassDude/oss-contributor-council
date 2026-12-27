---
description: Build ONE tiny, CI-proven, failing-test-first bug-fix PR locally with AI-policy compliance and HARD STOP before push
argument-hint: <OWNER/REPO> <ONE_VERIFIED_BUG_DESCRIPTION_AND_FILE_LINE>
---

Run **Prompt 7 (Zero-Debt Surgical Bug-Fix PR Factory)** from `prompts/07-surgical-bugfix-pr-factory.md` for `$ARGUMENTS`.

Execute all 6 strict gates sequentially (never skip a gate):
1. **Gate 1 — Eligibility & AI Authorship Check:** Verify live upstream `HEAD`, check `CONTRIBUTING.md`, confirm no duplicate/in-flight PR exists, confirm author open-PR cap is respected, and verify our authoring model is **explicitly permitted** by the repo's AI authorship policy before editing any file.
2. **Gate 2 — Frozen Failing-First Regression Test:** In a fresh isolated local copy (keeping the user's checkout untouched), write the smallest regression test proving the bug fails on unmodified `main` and record exact command, exit code, and decisive output.
3. **Gate 3 — Minimal Root-Cause Fix:** Check same-subsystem siblings for the exact same decision, keep strictly one problem per PR, implement the narrowest clean fix, and confirm the frozen test flips from failing on clean base to passing on patch.
4. **Gate 4 — Full Local Verification:** Run targeted + full test suite, exact CI linter flags, oldest-supported runtime syntax/test checks, and `gitleaks dir --redact --no-banner` + `gitleaks stdin --redact --no-banner` on the full diff.
5. **Gate 5 — Diff Minimizer & Clean-Clone Replay:** Remove every stray hunk/whitespace change using a temporary `GIT_INDEX_FILE`, replay the final patch on a fresh disposable copy of `BASE_SHA`, and have a fresh-context council critic (different model family when available) review the final diff for unintended side effects.
6. **Gate 6 — Handoff & HARD STOP:** Present `git diff --stat`, full diff, raw command outputs, separate **"What I ran"** vs. **"What I could NOT run"** sections, and a draft PR title/body matching `.github/pull_request_template.md` with honest model/harness disclosure. **HARD STOP — do NOT run `git push` or `gh pr create` without explicit human approval.**
