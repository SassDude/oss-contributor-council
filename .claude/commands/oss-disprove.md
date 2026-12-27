---
description: Run a fresh-context Adversarial False-Positive Killer (Q1-Q8 Gate) to disprove candidate security findings before disclosure
argument-hint: <PATH_TO_FINDINGS_OR_REPORT> [OWNER/REPO] [REF]
---

Run **Prompt 5 (Standalone Independent Adversarial False-Positive Killer)** from `prompts/05-adversarial-fp-killer.md` against `$ARGUMENTS`.

Rules:
1. **Spawn a fresh-context critic** (preferring a different model family from whoever produced the findings — e.g., Opus challenging Codex/Gemini, or Codex/Gemini CLI read-only bridge challenging Claude — and passing ONLY stripped claims without hunter confidence scores).
2. **Adversarial Mandate:** Try to DISPROVE every single finding against live source at `REF`, `SECURITY.md` non-goals, OS/platform defaults (sticky `/tmp`, `fs.protected_symlinks`, signed packages, SSH key-only config, fork read-only tokens), existing tests, and live GitHub issues/PRs.
3. **Grade Every Claim Through Q1–Q8 + the 12-Row False-Positive Check Table** (explicitly checking for reassuring-comment bias, Layer-Ordering Trap `400` before auth, and unsafe cleanup patches that break tests/recovery flows).
4. **Output:** One-line JSONL per claim + Verification Table (`DROP` / `PUBLIC BUG` / `IDEAS DISCUSSION` / `CONDITIONAL PRIVATE GHSA` / `AMBIGUOUS` / `VERIFIED PRIVATE GHSA`) + mandatory `DO NOT FILE A PRIVATE GHSA.` line if 0 items qualify. **HARD STOP** — zero GitHub writes, zero advisories filed.
