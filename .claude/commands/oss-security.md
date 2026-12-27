---
description: Run the 5-wave Defensive Security & Supply-Chain Audit (5 distilled skills, multi-provider council) on <OWNER/REPO> [REF]
argument-hint: <OWNER/REPO> [REF]
---

Run **Prompt 4 (Mega Defensive Security & Supply-Chain Audit)** from `prompts/04-mega-security-audit.md` on `$ARGUMENTS` (parse first token as `TARGET_REPO`, optional second token as `TARGET_REF`).

Enforce these mandatory invariants:
1. **Strictly Read-Only, Zero Target Execution, Zero Exploit Payloads:** Never run target code, builds, installers, git hooks, or live network probes. Use `git -c core.hooksPath=/dev/null -c core.fsmonitor=false` and offline ecosystem flags (`GOTOOLCHAIN=local GOPROXY=off npm_config_offline=true CARGO_NET_OFFLINE=true PIP_NO_INDEX=1`). Never open `.env*`; pass `--redact` to `gitleaks`; write outputs to an external `SCRATCH_DIR` (`0700`).
2. **Wave 0:** Vet the hostile tree, extract `SECURITY.md` + `CONTRIBUTING.md` (explicitly logging documented non-goals), neutralize untrusted in-repo suppressions (`.gitleaksignore`, `.semgrepignore`, `nosemgrep`, `#nosec`), run canary-first preflight on installed static scanners (`OK`/`BROKEN`/`MISS`), shard into `<= 12` file / `<= 96 KB` units, and discover `COUNCIL_ROSTER` (Claude + any available Codex/Gemini/OpenCode/Ollama read-only providers).
3. **Wave 1 (7 Parallel Defensive Lanes):** Fan out across `COUNCIL_ROSTER` covering: (A) Threat Model & MCP 3-Boundary, (B) Sharded Code & Privilege Wrappers (CWE-88, `/tmp`, parsers, updaters), (C) Dependencies & Release SHA-256/Attestation/Streaming Tarball Parity, (D) CI/CD & GHA `${{ }}` / `pull_request_target` / OIDC, (E) State Lifecycle & Redacted Secret Hygiene, (F) Entry-Point Sibling Parity, (G) Security-Fix History Lens & Test Coverage.
4. **Wave 2 (Blind Fresh-Context Adversarial 7-Question + Q8 Gate):** Strip hunter prose and rotate claims across different model families (or fresh-context Opus critics if standalone Claude) to DISPROVE every candidate against `SECURITY.md`, OS defaults, and live tests.
5. **Wave 3 (A -> B Control Comparison & Evidence Continuity Chain)** + **Wave 4 (Strict R0–R6 Policy-Aware Disclosure Router + Final Editorial Check).** Print `DO NOT FILE A PRIVATE GHSA.` if 0 items qualify for `R4`, and **HARD STOP** with zero external writes.
