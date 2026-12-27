# OSS Contributor Council

**Burn millions of tokens privately across a council of every AI provider you have so open-source maintainers only read 10–25 lines of verified signal.**

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

Most AI-assisted open-source contributions invert the economics of attention: a contributor spends 20k tokens in a hasty chat and dumps 45 minutes of review debt, duplicate PRs, or speculative security alerts onto a maintainer.

**OSS Contributor Council** flips that ratio. These self-contained, read-only prompts orchestrate a **multi-provider council** of whatever model families you have configured (**Claude**, **OpenAI / Codex**, **Gemini / Antigravity**, **OpenCode**, **Cursor**, **Grok**, or **local models**) — hunting in parallel across small sharded units, then rotating findings across **different model families** whose sole job is to *disprove* every claim before a maintainer ever sees a word.

---

## Battle-Tested Receipts (`pingdotgg/t3os`, `v0.0.6`–`v0.0.8`)

Built and proven on live open-source runs against `pingdotgg/t3os`:
- **2** focused bug/doc PRs merged (`#158`, `#159`) + **1** focused bug-fix PR open (`#212`)
- **3** flagged PRs closed (`#115`, `#118`, `#148`) + **1** strictly net-new review catch (`#195`)
- **1** non-bug supply-chain hardening bundle routed cleanly to Ideas Discussions (`#156`) instead of PR spam
- **9** initial security leads adversarially filtered down to **0** false-positive private GHSAs

---

## Core Design Principles

1. **Read-Only Until Explicit Human Approval:** Every prompt enforces a hard stop before `gh pr create`, `gh pr comment`, `gh issue create`, `git push`, or private security advisory submission.
2. **Repo Rules Override Agent Defaults:** Wave 0 extracts `CONTRIBUTING.md`, `SECURITY.md`, `AGENTS.md`, templates, and `.github/workflows/*` into a binding contract before any audit or draft begins.
3. **Help Maintainers Close Things First:** Finding exact duplicate PRs, open issues already fixed on `HEAD`, and superseded PRs reduces review load faster than opening another PR.
4. **Multi-Provider Council ("Nobody Grades Their Own Homework"):** Automatically discovers every model provider you have available and rotates Wave-2 adversarial verification across *different* model families (e.g., Claude challenges Codex & Gemini; Codex challenges Claude & Gemini; Gemini challenges Claude & Codex). Works cleanly with **Claude Code standalone** too via fresh-context `Sonnet -> Opus` subagents or Agent Teams.
5. **5 Security Audit Skills Distilled Inside:** Incorporates the highest-signal defensive methods from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill), [cdmx-in/security-review](https://github.com/cdmx-in/security-review), [elementalsouls/Claude-BugHunter](https://github.com/elementalsouls/Claude-BugHunter), [awarexone/Agentic-Bug-Hunter](https://github.com/awarexone/Agentic-Bug-Hunter), and [lufox-digital/security-audit-skill](https://github.com/lufox-digital/security-audit-skill) — while cutting offensive bug-bounty noise, live DAST, and unpinned plugin/hook supply-chain risks.

---

## Quickstart

### Option 1: Copy-Paste Anywhere (Zero Installs)
Open **[ALL-IN-ONE-PACK.md](./ALL-IN-ONE-PACK.md)** or pick a single prompt from **`prompts/`**, fill in `<OWNER/REPO>` and `<REF>`, and paste it into:
- **Claude Code** (native `Agent` subagents, Agent Teams, or CLI cross-provider council)
- **T3 Code** (native cross-provider `orchestrator_capabilities` + `delegate_task` council across Claude, Codex/Astra, Gemini/Neon, OpenCode, etc.)
- **Codex CLI / App** (`spawn_agent`)
- **Antigravity** (`/swarm` or `invoke_subagent`)
- **Cursor** (parallel subagents or multi-tab cross-model verification)
- **Any single-session CLI/IDE** (sequential Wave 1 + fresh-window Wave 2)

### Option 2: First-Class Claude Code Slash Commands
Copy `.claude/commands/` into your global `~/.claude/commands/` (or any workspace `.claude/commands/`):

```sh
# Linux / macOS
mkdir -p ~/.claude/commands && cp .claude/commands/oss-*.md ~/.claude/commands/

# Windows PowerShell
New-Item -ItemType Directory -Force "$HOME\.claude\commands" | Out-Null
Copy-Item .claude\commands\oss-*.md "$HOME\.claude\commands\"
```

Then run directly inside Claude Code:
- `/oss-council owner/repo main` — full 4-wave multi-provider (or Claude Sonnet/Opus) contributor council
- `/oss-security owner/repo v1.2.3` — 5-wave defensive security & supply-chain audit
- `/oss-triage owner/repo` — backlog close-sweeper + net-new open-PR review queue
- `/oss-disprove ./path/to/findings.md` — standalone 7-question adversarial false-positive killer
- `/oss-surgical-pr owner/repo "one verified bug at path:line"` — failing-first minimal PR factory (stops before push)

See **[docs/CLAUDE-CODE-GUIDE.md](./docs/CLAUDE-CODE-GUIDE.md)** for Claude Agent Teams (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`) and bridging Claude Code to Codex/Gemini/OpenCode/Ollama for a full multi-family council.

---

## Prompt Index

| File | Purpose | Best Used When |
| :--- | :--- | :--- |
| [prompts/00-safety-contract.md](./prompts/00-safety-contract.md) | Universal Read-Only Safety, Anti-Ban & Council Discovery Preamble | Prepending to any ad-hoc OSS session |
| [prompts/00-master-council-swarm.md](./prompts/00-master-council-swarm.md) | **One-Shot 4-Wave Multi-Provider Council Mega-Swarm** + Harness Adapters | Running a full end-to-end sweep on a new repo |
| [prompts/01-governance-backlog-sweeper.md](./prompts/01-governance-backlog-sweeper.md) | **Prompt 1:** Governance Contract + Backlog Cross-Graph Sweeper | Helping maintainers close duplicates, fixed issues & dead PRs |
| [prompts/02-open-pr-queue-auditor.md](./prompts/02-open-pr-queue-auditor.md) | **Prompt 2:** Deep Parallel Open-PR Queue Auditor | Reviewing a busy PR backlog for strictly net-new catches |
| [prompts/03-release-diff-reaudit.md](./prompts/03-release-diff-reaudit.md) | **Prompt 3:** Release-to-Release Diff, Supply-Chain & Regression Re-Audit | Auditing everything shipped between `vX` and `vY` |
| [prompts/04-mega-security-audit.md](./prompts/04-mega-security-audit.md) | **Prompt 4:** 5-Wave Defensive Security & Supply-Chain Audit (5 Skills) | Deep defensive security, CI/CD, MCP & provenance review |
| [prompts/05-adversarial-fp-killer.md](./prompts/05-adversarial-fp-killer.md) | **Prompt 5:** Cross-Family Adversarial False-Positive Killer (Q1–Q8) | Mandatory second pass before ever opening a GHSA |
| [prompts/06-maintenance-invariants-and-drift.md](./prompts/06-maintenance-invariants-and-drift.md) | **Prompt 6:** Invariant Test Harvester (`6A`) & Docs/CI/OS Drift Sweeper (`6B`) | Finding high-value missing tests and broken contributor docs |
| [prompts/07-surgical-bugfix-pr-factory.md](./prompts/07-surgical-bugfix-pr-factory.md) | **Prompt 7:** Zero-Debt Surgical Bug-Fix PR Factory | Turning ONE verified bug into a tiny, CI-proven PR draft |

---

## Deep-Dive Docs

- **[docs/COUNCIL-ARCHITECTURE.md](./docs/COUNCIL-ARCHITECTURE.md)** — Dynamic multi-provider discovery, blind dual/multi-family hunting, derangement rotation, `AMBIGUOUS` tie-breaking, AI authorship policy gates, and the `10% / 45% / 35% / 10%` token-burn split.
- **[docs/CLAUDE-CODE-GUIDE.md](./docs/CLAUDE-CODE-GUIDE.md)** — Native Claude Code subagents, Agent Teams, `.claude/commands/`, and cross-provider CLI/T3 council bridges.
- **[docs/SECURITY-SKILLS-MATRIX.md](./docs/SECURITY-SKILLS-MATRIX.md)** — Why hybrid self-contained prompts beat raw 5-plugin installs, exact techniques distilled vs. cut from all 5 verified security repos, safe read-only attachment protocol, and 7 verifier calibration tests.
- **[ALL-IN-ONE-PACK.md](./ALL-IN-ONE-PACK.md)** — Complete single-file edition combining the architecture, adapters, and all prompts.

---

## Acknowledgments & Security Method Inspirations

Our defensive security prompts distill original, rewritten defensive principles inspired by five open-source security methodology repositories (verified `HEAD` SHAs documented in [docs/SECURITY-SKILLS-MATRIX.md](./docs/SECURITY-SKILLS-MATRIX.md)):
- [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (`MIT`)
- [cdmx-in/security-review](https://github.com/cdmx-in/security-review) (`MIT`)
- [elementalsouls/Claude-BugHunter](https://github.com/elementalsouls/Claude-BugHunter) (`MIT` / `CC BY 4.0`)
- [awarexone/Agentic-Bug-Hunter](https://github.com/awarexone/Agentic-Bug-Hunter) (`MIT`)
- [lufox-digital/security-audit-skill](https://github.com/lufox-digital/security-audit-skill) (`MIT AND CC-BY-SA-4.0`)

All prose in this repository is freshly authored under the **[MIT License](./LICENSE)**; no verbatim third-party prose or executable third-party scripts are bundled.
