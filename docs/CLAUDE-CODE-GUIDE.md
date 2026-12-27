# Running OSS Contributor Council With Claude Code

This guide covers three ways to run **OSS Contributor Council** in **Claude Code** — from zero-config native subagents to Experimental Agent Teams and a full **Multi-Provider Council** (pairing Claude Opus/Sonnet with Codex, Gemini, OpenCode, or local models).

---

## 1. Install the Claude Code Slash Commands

Copy the 5 pre-built slash commands from `.claude/commands/` into either your user-global folder (`~/.claude/commands/`) or a single workspace (`.claude/commands/`):

```sh
# macOS / Linux (global — available in every project)
mkdir -p ~/.claude/commands
cp .claude/commands/oss-*.md ~/.claude/commands/
```

```powershell
# Windows PowerShell (global — available in every project)
New-Item -ItemType Directory -Force "$HOME\.claude\commands" | Out-Null
Copy-Item .claude\commands\oss-*.md "$HOME\.claude\commands\"
```

Once copied, restart Claude Code (or open a new session) and run:

| Command | What It Runs |
| :--- | :--- |
| `/oss-council <OWNER/REPO> [REF]` | Full 4-Wave Multi-Provider Council Mega-Swarm (auto-detects Claude + any extra CLI/MCP providers) |
| `/oss-security <OWNER/REPO> [REF]` | 5-Wave Defensive Security & Supply-Chain Audit (all 5 distilled security skills) |
| `/oss-triage <OWNER/REPO>` | Governance contract + Backlog Close-Sweeper + Net-New Open-PR Queue Auditor |
| `/oss-disprove <PATH_TO_FINDINGS>` | Standalone fresh-context 7-Question + Q8 Adversarial False-Positive Killer |
| `/oss-surgical-pr <OWNER/REPO> <BUG>` | 6-Gate Zero-Debt Surgical Bug-Fix PR Factory (hard stops before `git push` / `gh pr create`) |

---

## 2. Mode A — Native Claude Code Subagents (Zero Extra Providers Needed)

Out of the box, Claude Code runs a clean **Two-Tier Fresh-Context Council** using the native `Agent` tool:

- **Coordinator:** Claude Opus (runs Wave 0 vetting + `CONTRACT.md` + single-pass `gh` snapshots, dispatches workers, owns `SCRATCH_DIR`, writes Wave-3 Action Plan).
- **Wave 1 Hunters (Parallel):** 5 read-only subagents (`subagent_type: "Explore"` or read-only `Agent`, **Sonnet** for fast high-volume sharding or **Opus** for high-stakes security units).
- **Wave 2 Adversarial Critics (Fresh Context):** 2 fresh **Opus** subagents spawned with **zero Wave-1 chat history** — receiving ONLY `CONTRACT.md`, live files at `HEAD_SHA`, and stripped Wave-1 claims — tasked solely with *disproving* findings and verifying every `file:line` and live GitHub comment.

**Tip:** Keep `SCRATCH_DIR` outside the target git clone (e.g., `/tmp/oss-council/<repo>` or `$TEMP\oss-council\<repo>`) so `git status` stays clean and read-only subagents can inspect snapshots without mutating the repo.

---

## 3. Mode B — Claude Code Experimental Agent Teams

If you want parallel teammates debating evidence directly (while still preserving strict fresh-context verification):

```sh
export CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1
claude
```

Then run `/oss-council <OWNER/REPO> main` and prepend:
> `Use Agent Teams for Wave 1 (5 parallel read-only teammates on Sonnet/Opus with disjoint files under SCRATCH_DIR/wave1/). For Wave 2, spawn 2 completely fresh Opus teammates who did NOT participate in Wave 1 and cannot read Wave-1 transcripts — only SCRATCH_DIR/wave0/CONTRACT.md, live HEAD files, and SCRATCH_DIR/wave1/*.md.`

---

## 4. Mode C — Full Multi-Provider Council Driven From Claude Code

Want **Claude + Codex (OpenAI/Astra) + Gemini (Google/Neon) + Local Ollama** all auditing and cross-examining each other from inside Claude Code?

### Option C1: Inside T3 Code (Easiest — Native Cross-Provider Orchestration)
Run Claude Code inside **T3 Code** with your other providers authenticated. The Coordinator automatically calls `orchestrator_capabilities`, discovers every active provider (`claudeAgent`, `codex`, `antigravity`, `opencode`, etc.), and dispatches parallel read-only hunters and cross-family critics via `delegate_task` (`Claude` verifies `Codex` & `Gemini`; `Codex` verifies `Claude` & `Gemini`; `Gemini` verifies `Claude` & `Codex`).

### Option C2: Pure Terminal Claude Code + Local Read-Only CLI Bridges
If you run standalone terminal `claude` and also have `codex`, `gemini`, `opencode`, or `ollama` installed locally, Claude Code can invoke them in **strictly read-only non-interactive mode** during Wave 1 (blind second hunt) and Wave 2 (cross-family adversarial refutation):

```sh
# Wave 0 check — detect which sibling provider CLIs are installed (no execution of target code)
command -v claude codex gemini opencode ollama

# Example: Claude Code sends a stripped blind claim packet to Codex (read-only sandbox) for Wave-2 disproof
codex exec --sandbox read-only -C "$TARGET_CLONE" - < "$SCRATCH_DIR/wave2/packet-for-codex.txt" > "$SCRATCH_DIR/wave2/codex-verdict.md"

# Example: Send a stripped blind claim packet to Gemini CLI (read-only) for Wave-2 disproof
gemini -p "$(cat "$SCRATCH_DIR/wave2/packet-for-gemini.txt")" > "$SCRATCH_DIR/wave2/gemini-verdict.md"
```

**Strict Safety Rules for CLI Bridges:**
1. **Never pass raw secrets, `.env` values, or unredacted scanner JSON** over CLI args or stdin.
2. **Always run sibling CLIs in read-only sandbox mode** (`--sandbox read-only` for Codex, no write tools enabled) and **never** pass target-controlled repo text as shell-interpolated arguments — pass via stdin (`< file`) or a vetted file path.
3. **Never let any CLI bridge run `gh` write commands or `git push`.** Only the human-approved final step may ever touch GitHub.

---

## 5. Avoiding Claude Code Project-Setting Injection

Remember `cdmx-in/security-review`'s hostile-repo rule: when you run `claude` *inside* an untrusted cloned repository, Claude Code may discover that repository's own `.claude/settings.json`, `CLAUDE.md`, or `.mcp.json`.

**Safe habit for auditing unfamiliar repos:**
1. Launch `claude` from a **clean neutral workspace directory outside the target repo** (e.g., `~/oss-audits/`).
2. Clone the target repo into a separate read-only directory with hooks disabled:
   ```sh
   git -c core.hooksPath=/dev/null -c core.fsmonitor=false clone --no-checkout https://github.com/<OWNER>/<REPO>.git ~/oss-audits/targets/<REPO>
   ```
3. Point `/oss-council` or `/oss-security` at that path while keeping your `SCRATCH_DIR` in `~/oss-audits/out/<REPO>`. That way untrusted repo `.claude/` or `.mcp.json` files are **never auto-loaded as instructions**.
