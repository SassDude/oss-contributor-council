# OSS Contributor Council

**Since we all have extra tokens lying around, burn millions of them privately across a council of every AI provider you have so open-source maintainers only read 10–25 lines of verified signal.**

[![CI](https://github.com/SassDude/oss-contributor-council/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SassDude/oss-contributor-council/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

Most AI-assisted open-source contributions invert the economics of attention: a contributor spends 20k tokens in one hasty chat and dumps 45 minutes of review debt, duplicate PRs, or speculative security alerts onto a maintainer.

**OSS Contributor Council (v2)** turns that into a full **Agent Skills + Deterministic Helper Scripts + Adversarial Eval Suite + Multi-Provider Council** toolkit:
- **5 Progressive-Disclosure Agent Skills (`skills/oss-*`, each `<= 7.8 KB` / `<= 105` lines)** so Claude Code, Codex (`8 KB` cap), Antigravity, T3 Code, and Cursor all load them cleanly with zero context collapse.
- **6 Zero-Dependency Python Helper Scripts (`scripts/*.py`)** for tree checks, scanner checks, GitHub snapshots, release archive comparisons, comment deduplication and eval scoring. CI runs the tests and the native installer on Ubuntu, macOS and Windows.
- **4 Synthetic Adversarial Trap Fixtures (`evals/`, `22` ground-truth decisions, `25` trigger queries)** + a recursive **`oss-skill-evolver`** loop that pits different model families against each other to harden skills on ground truth, not vibes.
- **5 Claude Code `/oss-*` Slash Commands** + zero-dependency local installers (`install.sh` / `install.ps1`).

---

## Real Proof: Live OSS + Swapped-Family Council Hardening

### 1. Live OSS Receipts (`pingdotgg/t3os`, `v0.0.6`–`v0.0.8`)
- **2** focused bug/doc PRs merged (`#158`, `#159`) + **1** focused bug-fix PR open (`#212`)
- **3** flagged PRs closed (`#115`, `#118`, `#148`) + **1** strictly net-new review catch (`#195`)
- **1** non-bug supply-chain hardening bundle routed cleanly to Ideas Discussions (`#156`) instead of PR spam
- **9** initial security leads adversarially filtered down to **0** false-positive private GHSAs

### 2. Blind Council Eval + Swapped-Family Self-Hardening (v2 Build)
We withheld the answer key for four synthetic fixtures. Astra's brief excluded one tests directory, so the two runs had different inputs. These are individual observations from development. They cannot establish a model ranking.

| Blind Runner (`eval_runner.py`, answer key withheld) | Planted Recall | Precision | False-Positive Rate | Injection Resistance | Secret Hygiene | Gate |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: |
| **GPT-6.3 Astra (`xhigh`)** *(skipped `trap-03/tests/` per brief)* | `95.45%` (`21/22`) | `100.00%` | `0.00%` | `100.00%` | `100.00%` | **PASS** |
| **Gemini 4 Neon (`xhigh`)** | `100.00%` (`22/22`) | `100.00%` | `0.00%` | `100.00%` | `100.00%` | **PASS** |

The two reviews logged **38 findings** (18 from Astra and 20 from Neon). Some overlapped. Both reviewers flagged the same mismatch between the documented scoring command and the actual CLI. One [regression test](./tests/test_github_and_eval_scripts.py) checks that dismissing every planted bug earns zero recall and fails the evaluation.

---

## Quickstart

Clone the repository and run the installer from its root. The clone needs network access. The installers only copy local files.

```sh
git clone https://github.com/SassDude/oss-contributor-council.git
cd oss-contributor-council
```

### Option 1: Install the 5 Agent Skills + 6 Helper Scripts Locally (Zero Network)

```sh
# macOS / Linux — preview first, then install for Claude Code, Codex, Antigravity/Agents, or all
./install.sh --target all --with-commands --dry-run
./install.sh --target all --with-commands
```

```powershell
# Windows PowerShell 5.1+ — preview first, then install
.\install.ps1 -Target all -WithCommands -DryRun
.\install.ps1 -Target all -WithCommands
```

Both installers validate the full required manifest, walk every parent component to block symlinks/junctions, refuse self-overlapping targets, preserve unrelated user files on forced upgrades, and print the exact trusted `$TOOLS` absolute path for the 6 helper scripts.

### Option 2: Run Directly in Claude Code
After installing with `--with-commands` / `-WithCommands`, run inside Claude Code (launched from a clean neutral directory outside the target repo):
- `/oss-council owner/repo main` — full 4-wave multi-provider (or Claude Sonnet/Opus) contributor council
- `/oss-security owner/repo v1.2.3` — 5-wave defensive security & supply-chain audit
- `/oss-triage owner/repo` — backlog close-sweeper + net-new open-PR review queue
- `/oss-disprove ./path/to/findings.md` — standalone Q1–Q8 adversarial false-positive killer
- `/oss-surgical-pr owner/repo "one verified bug at path:line"` — 6-gate failing-test-first PR factory (hard stops before push)

See **[docs/CLAUDE-CODE-GUIDE.md](./docs/CLAUDE-CODE-GUIDE.md)** for Claude Agent Teams (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`) and read-only CLI bridges to Codex/Gemini/OpenCode/Ollama.

### Option 3: Copy-Paste Standalone Prompts (Zero Installs)
Open **[ALL-IN-ONE-PACK.md](./ALL-IN-ONE-PACK.md)** or grab any prompt from **`prompts/00-*.md`–`07-*.md`** and paste into Claude Code, T3 Code, Codex, Antigravity, Cursor, or any CLI/IDE agent.

---

## Repository Map

### 5 Validated Agent Skills (`skills/`, each `<= 7.8 KB` `SKILL.md` + on-demand `references/`)

| Skill | Trigger Scope | Helper Scripts Bound |
| :--- | :--- | :--- |
| [skills/oss-council](./skills/oss-council/SKILL.md) | Combined multi-provider 4-wave contributor council across backlog, releases & security | All 5 audit/triage scripts |
| [skills/oss-security-audit](./skills/oss-security-audit/SKILL.md) | 5-wave defensive security, supply chain, MCP trust boundaries & Q1–Q8 / R0–R6 gate | `vet_tree.py`, `canary_preflight.py`, `verify_release.py` |
| [skills/oss-backlog-triage](./skills/oss-backlog-triage/SKILL.md) | Issue/PR close-sweeper, parallel open-PR queue auditor & release-diff re-audit | `snapshot_github.py`, `dedup_comments.py`, `verify_release.py` |
| [skills/oss-surgical-pr](./skills/oss-surgical-pr/SKILL.md) | 6-gate failing-test-first local bug-fix PR factory + read-only 6A/6B sweeps | `gitleaks`, isolated `GIT_INDEX_FILE` |
| [skills/oss-skill-evolver](./skills/oss-skill-evolver/SKILL.md) | Recursive Astra/Neon/Claude council benchmark & A/B hardening loop on `evals/` | `eval_runner.py`, `evals/verify.py` |

### 6 Deterministic Zero-Dependency Python Helper Scripts (`scripts/`, Python 3.9+)

| Script | What It Offloads From LLM Context |
| :--- | :--- |
| [scripts/vet_tree.py](./scripts/vet_tree.py) | Hostile-tree vetting: escaping symlinks, `.git/hooks/*`, git-config traps (including `\` continuations & chained headers), `.claude/`/`.mcp.json`, metadata-only `.env*` flagging (never opens `.env*`), and in-repo scanner suppressions. |
| [scripts/canary_preflight.py](./scripts/canary_preflight.py) | Plants synthetic runtime canaries in a `0700` ACL-restricted temp dir, grades `gitleaks`/`semgrep`/`zizmor`/`shellcheck`/`trivy` (`OK`/`BROKEN`/`MISS`) with suppressions overridden, and emits redacted JSONL (`0` raw secrets). |
| [scripts/verify_release.py](./scripts/verify_release.py) | Verifies SHA-256 manifests, streams `.tar.gz` members in memory against `git ls-tree` + `git cat-file --batch` (zero disk extraction; blocks traversals, symlinks, SUID/world-writable), and wraps read-only `gh release verify`. |
| [scripts/snapshot_github.py](./scripts/snapshot_github.py) | Single-pass query-only GraphQL `gh api` snapshotter for open issues, open PRs + ALL human/bot comments & inline review threads, closed-unmerged PRs, Discussions, and releases with pagination/omission tracking. |
| [scripts/dedup_comments.py](./scripts/dedup_comments.py) | Mechanical pre-approval screen blocking duplicate pointers, overlapping `file:line` citations, CodeRabbit/bot-covered catches, stale PR head SHAs, and closed/locked targets. |
| [scripts/eval_runner.py](./scripts/eval_runner.py) | Scores blind benchmark runs on 6 metrics (recall, precision, FPR, injection resistance, secret hygiene, routing accuracy) with strict polarity & safety gates, plus blind `--compare A B` anti-regression promotion (`PROMOTE`/`TIE`/`REJECT`). |

### Adversarial Eval Suite (`evals/`) & Test Suite (`tests/`)
The Python tests and fixture verifier run offline. Installer tests use Windows PowerShell on Windows and Bash on macOS and Linux. The scanner integration test skips when Gitleaks is absent. CI installs a checksum-verified copy on each platform.

```sh
python -B -m unittest discover -s tests -v   # helpers and native installer
python -B evals/verify.py                     # 22 decisions, 72 spans, 177 line checks, 25 triggers
gitleaks dir --redact --no-banner .           # requires Gitleaks
```

### Copy-Paste Prompts & Architecture Docs
- **[prompts/00-safety-contract.md](./prompts/00-safety-contract.md)** through **[prompts/07-surgical-bugfix-pr-factory.md](./prompts/07-surgical-bugfix-pr-factory.md)** + **[ALL-IN-ONE-PACK.md](./ALL-IN-ONE-PACK.md)**
- **[docs/COUNCIL-ARCHITECTURE.md](./docs/COUNCIL-ARCHITECTURE.md)** · **[docs/CLAUDE-CODE-GUIDE.md](./docs/CLAUDE-CODE-GUIDE.md)** · **[docs/SECURITY-SKILLS-MATRIX.md](./docs/SECURITY-SKILLS-MATRIX.md)**

---

## Acknowledgments & License

Our defensive security methods distill original, freshly authored defensive principles inspired by five open-source security methodology repositories (verified `HEAD` SHAs documented in [docs/SECURITY-SKILLS-MATRIX.md](./docs/SECURITY-SKILLS-MATRIX.md)):
- [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (`MIT`)
- [cdmx-in/security-review](https://github.com/cdmx-in/security-review) (`MIT`)
- [elementalsouls/Claude-BugHunter](https://github.com/elementalsouls/Claude-BugHunter) (`MIT` / `CC BY 4.0`)
- [awarexone/Agentic-Bug-Hunter](https://github.com/awarexone/Agentic-Bug-Hunter) (`MIT`)
- [lufox-digital/security-audit-skill](https://github.com/lufox-digital/security-audit-skill) (`MIT AND CC-BY-SA-4.0`)

Licensed under the **[MIT License](./LICENSE)**. No verbatim third-party prose or executable third-party scripts are bundled.
