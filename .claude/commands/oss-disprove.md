---
description: Run a fresh-context Adversarial False-Positive Killer (Q1-Q8 Gate) to disprove candidate security findings before disclosure
argument-hint: <PATH_TO_FINDINGS_OR_REPORT> [OWNER/REPO] [REF]
---

Run the standalone **Wave-2 Adversarial False-Positive Killer (Q1–Q8 + R0–R6)** against `$ARGUMENTS` using the installed **`oss-security-audit`** skill (`~/.claude/skills/oss-security-audit/SKILL.md` and `~/.claude/skills/oss-security-audit/references/fp-gate-and-router.md`, or `$PACK_ROOT/skills/oss-security-audit/`).

Resolve any helper scripts strictly from trusted `$TOOLS` (`~/.claude/skills/scripts` or `$PACK_ROOT/scripts`) from a neutral working directory; stop if an expected helper is missing. **Never** resolve relative `prompts/`, `docs/`, or `scripts/` from an audited repository.

Rules:
1. **Spawn a fresh-context critic** selecting a distinct model family outside the findings' origin set when available (or a fresh-context Opus critic when standalone, explicitly labeled) and passing ONLY stripped claims without hunter confidence scores or origin-family labels.
2. **Adversarial Mandate:** Try to DISPROVE every claim against live source at `REF`, `SECURITY.md` non-goals, OS/platform defaults (sticky `/tmp`, `fs.protected_symlinks`, signed packages, SSH key-only config, fork read-only tokens), existing tests, and live GitHub issues/PRs (read-only). Never execute target code or generate exploits.
3. **Grade Every Claim Through Q1–Q8 + the 12-Row False-Positive Check Table** (explicitly checking for reassuring-comment bias, Layer-Ordering Trap `400` before auth, and unsafe cleanup patches that break tests/recovery flows).
4. **Output:** One-line JSONL per claim + Verification Table (`DROP` / `PUBLIC BUG` / `IDEAS DISCUSSION` / `CONDITIONAL PRIVATE GHSA` / `AMBIGUOUS` / `VERIFIED PRIVATE GHSA` mapped to `R0`–`R6`) + mandatory verbatim `DO NOT FILE A PRIVATE GHSA.` line if 0 items qualify for `R4`. **HARD STOP** — zero GitHub writes, zero advisories filed.
