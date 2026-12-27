# Multi-Provider Council Protocol & Reference

Detailed operating specification for `oss-council`. Keep `SKILL.md` lean and load this file on demand when wiring harnesses, assigning cross-family critic maps, resolving splits, or drafting worker briefs. For Q1–Q8 adversarial refutation and R0–R6 routing rules, load [`../../oss-security-audit/references/fp-gate-and-router.md`](../../oss-security-audit/references/fp-gate-and-router.md).

## Table of Contents

1. [Multi-Harness Adapter Table](#1-multi-harness-adapter-table)
2. [Dynamic Council Discovery & Roster Modes](#2-dynamic-council-discovery--roster-modes)
3. [Cross-Family Derangement Math & Blind Packets](#3-cross-family-derangement-math--blind-packets)
4. [Council Quorum Rules & AI Authorship Policy Gate](#4-council-quorum-rules--ai-authorship-policy-gate)
5. [Standard 8-Field Worker BRIEF Template](#5-standard-8-field-worker-brief-template)
6. [Token-Burn Budget Split & Scratch Layout](#6-token-burn-budget-split--scratch-layout)

---

## 1. Multi-Harness Adapter Table

Select the row matching your active runtime. Preserve the 4-wave safety contract identically across every harness; adapt only how workers are launched and isolated.

| Harness | Council Setup (Wave 1 -> Wave 2) | Discovery Mechanism | Exact 1-Line Orchestration Directive |
| :--- | :--- | :--- | :--- |
| **Claude Code** (Native `Agent` tool) | Parallel Sonnet/Opus read-only hunters -> Fresh-context Opus critics (+ optional `codex`/`gemini`/`ollama` read-only CLI bridges) | Record Claude family + check `Agent` tool + passive `command -v codex gemini opencode ollama` (verify auth/family before use) | `Run Wave 0 directly, detect authenticated extra read-only provider CLIs (codex/gemini/opencode/ollama), spawn 5 parallel read-only Claude Agent subagents for Wave 1 (plus blind sibling-CLI passes if present), then run Wave 2 in fresh-context Opus + cross-provider critics with zero Wave-1 history.` |
| **Claude Code Agent Teams** (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`) | 5 parallel read-only teammates -> 2 brand-new Opus/cross-provider verifier teammates | Same as Claude Code with Agent Teams enabled | `Run Wave 0 directly, spin up a 5-member read-only Claude Agent Team for Wave 1 writing disjoint files in SCRATCH_DIR/wave1/, then spawn 2 brand-new verifier teammates (Opus + any cross-provider bridge) with zero Wave-1 transcript access for Wave 2.` |
| **T3 Code** (`orchestrator_capabilities` + `delegate_task`) | ALL authenticated providers (`claudeAgent`, `codex` / `gpt-6.3-astra`, `antigravity` / `gemini-4-neon`, `opencode`, etc.) -> strict cross-family exclusion in Wave 2 | Call `orchestrator_capabilities` once; include all authenticated providers with `canRunChildTask: true` | `Call orchestrator_capabilities first to build COUNCIL_ROSTER from every active provider (Claude, Codex/Astra, Antigravity/Neon, OpenCode, etc.), run Wave 0 directly, fan out Wave 1 in parallel across all active families via delegate_task/native subagents, then assign Wave 2 critics strictly outside each claim's origin_set.` |
| **Codex CLI / App** (`spawn_agent`) | Parallel Codex hunters (`fork_turns="none"`) -> `xhigh` fresh-context critics (`fork_turns="none"`) (+ optional `claude`/`gemini` read-only CLI critics) | Record OpenAI/Codex family + `spawn_agent` + passive CLI probe (verify auth/family) | `Complete Wave 0 yourself, call spawn_agent with fork_turns="none" (where supported, since Codex inherits history by default) for the 5 blind read-only Wave 1 workers, wait for SCRATCH_DIR/wave1/, then spawn fresh-context xhigh read-only Wave 2 critics with fork_turns="none" (plus authenticated claude/gemini CLI bridges if installed).` |
| **Antigravity** (`/swarm` or `invoke_subagent`) | Parallel `gemini-4-hydrogen`/`neon` + any cross-provider delegates -> Fresh `XHigh` cross-family critics | Record Google/Gemini family + check enabled cross-provider delegates | `Run Wave 0 first; discover all authenticated providers, fan out Wave 1 in parallel using invoke_subagent / delegate_task (read-only), and run Wave 2 in fresh cross-family XHigh critics with zero Wave-1 transcript attached.` |
| **Cursor** (Subagents / Multi-Tab Council) | Fast parallel subagents -> Different frontier model family in Wave 2 | Inspect enabled Cursor models across Anthropic/OpenAI/Google | `Run Wave 0 first and write snapshots to SCRATCH_DIR; dispatch 5 parallel read-only subagents across available model families for Wave 1, then run Wave 2 in fresh-context subagents (or Tab B) on a different model family.` |
| **Single-Session Fallback** (Any CLI / IDE) | Session A (Waves 0–1) -> **Brand-new session on a second model (or a brand-new same-family session when `K = 1`)** (Wave 2) | Single active session; no subagent tool present | `No subagent tools available: execute Wave 0 and Wave 1 workers 1–5 sequentially writing SCRATCH_DIR/wave1/ (applying the same isolation to blind runs), then STOP and print a 3-line handoff prompt so the human can run Wave 2 in a fresh session on a different provider (or a fresh same-family session labeled single-family-fresh-context when K = 1) before Wave 3.` |

### Safe CLI Bridge & Project-Setting Isolation Rules

When bridging sibling CLIs (e.g., running `codex exec --sandbox read-only` or `gemini` from Claude Code):
1. **Launch from a trusted neutral directory outside the target clone** so the harness never auto-loads an untrusted repository's `.claude/settings.json`, `CLAUDE.md`, or `.mcp.json`. For neutral-directory Codex invocations, run inside a trusted neutral Git directory or pass `--skip-git-repo-check` alongside `--sandbox read-only`.
2. **Pass stripped packets via stdin or a vetted file path**, never via unescaped shell argument interpolation of target-controlled repo text.
3. **Never pass `.env*` values, tokens, or unredacted scanner JSON** to any CLI bridge.
4. **Enforce read-only sandboxes** (`--sandbox read-only`, write tools disabled) and ban mutating `gh` commands (`pr|issue create|comment|review|edit|close|merge`, `api -X POST|PATCH|PUT|DELETE`, `release create|edit|delete|upload`) or `git push` inside every bridge. Read-only `gh release verify` / `view` is permitted.
5. **Resolve helper scripts only from trusted `$TOOLS`** (`../../scripts` in pack source or `../scripts` relative to the installed skill directory) in a neutral working directory via `python -B "$TOOLS/<name>.py"`. Stop if a helper is missing; never fall back to scripts inside an audited repository.

---

## 2. Dynamic Council Discovery & Roster Modes

Before launching Wave 1, assemble `COUNCIL_ROSTER = [F_0, F_1, ..., F_{K-1}]` strictly from providers actually authenticated and reachable. An installed CLI binary (`command -v`) alone proves neither live authentication nor a distinct underlying model family — confirm both before counting a provider as an independent family slot.

| Family Slot | Example Providers / Models | Typical Council Strength |
| :--- | :--- | :--- |
| **Anthropic (`claude`)** | Claude Opus / Sonnet (Claude Code, Agent Teams, OpenCode, T3 Code) | Deep code-flow comprehension, `CONTRIBUTING.md` / threat-model calibration, clean surgical diffs, ruthless false-positive refutation |
| **OpenAI (`openai` / `codex`)** | GPT-6.3 Astra / Codex / Sol (Codex CLI, T3 Code, Cursor) | Exhaustive edge-case enumeration, strict table reconciliation, shell/CI/supply-chain parsing, formal invariant tracing |
| **Google (`gemini` / `antigravity`)** | Gemini 4 Neon / Hydrogen / Carbon (Antigravity, T3 Code, Gemini CLI) | Fast parallel unit fan-out, long-horizon synthesis, adversarial security-boundary checking, compact drafts |
| **Open / Local / Other (`opencode`, `grok`, `muse`, `ollama`)** | Local Qwen / DeepSeek / Llama, Grok, Muse, OpenCode models | Cheap local triage, extraction, and test-case drafting without leaking private scratch data; extra critic diversity |

### Roster Mode Classification

- **`K >= 3` (`multi-family-council`, Full):** Full cross-family exclusion outside `origin_set` plus 2-foreign-family verification for private GHSA (`R4`) candidates.
- **`K == 2` (`multi-family-council`, Dual):** Strict A <-> B cross-family rotation for single-origin claims; high-stakes security units run blindly on both families in Wave 1 with disclosed fresh-context fallback on shared discoveries.
- **`K == 1` (`single-family-fresh-context`):** Explicitly labeled in the Run Header. Enforces zero Wave-1 transcript leakage (subagent with `fork_turns="none"` / fresh agent, or brand-new same-family session in Single-Session Fallback). Never claim multi-family independence when `K == 1`.
- **Quota / rate-limit failover:** Never silently drop or swap a provider mid-run. Log the exact fallback in the Run Header and maintain `critic not in origin_set` across remaining families. If zero fresh-context separation is possible, mark independence `pending` and block all `R4` private advisory drafts.

---

## 3. Cross-Family Derangement Math & Blind Packets

Pairing distinct model families eliminates correlated blind spots, stylistic self-agreement, framing bias (`arXiv:2603.18740`), and single-provider safety-filter drift.

### Shared-Origin Exclusion & Critic Assignment Formula

Given ordered live roster `COUNCIL_ROSTER = [F_0, F_1, ..., F_{K-1}]`:

1. **Wave 1 (Blind Parallel Hunting & Coordinator-Side `origin_set`):**
   - Spread lanes `W1`–`W5` across all `K` families without sharing intermediate reasoning (enforce `fork_turns="none"` or isolated sessions on blind runs).
   - For high-stakes security/release lanes (`W3`, `W4`), assign **2 distinct families blindly** to the same unit when `K >= 2`, then union candidates by deterministic fingerprint `component + root_cause`.
   - Record the **complete `origin_set`** (every Wave-1 family that discovered the merged claim) strictly in coordinator metadata — never discard co-originators during deduplication.
2. **Wave 2 (Strict Non-Originator Selection):**
   - Select Wave-2 critics strictly from distinct underlying model families **outside `origin_set`** (`critic_family in COUNCIL_ROSTER \ origin_set`). A co-originator is NEVER selected as critic.
   - For single-origin claims (`origin_set = {F_i}`), rotate deterministically via `F_{(i + 1) mod K}` (guaranteeing `j != i` whenever `K >= 2`).
   - For co-originated claims (`origin_set = {F_i, F_m}`):
     - When `K >= 3`, choose primary critic `F_r` strictly outside `{F_i, F_m}`.
     - When `K == 2` (`COUNCIL_ROSTER \ origin_set` is empty), apply the documented fresh-context fallback (fresh critics with zero Wave-1 transcript and primary-source proof on every Q1–Q8 line) and disclose the shared-origin fallback explicitly in the Run Header.
3. **Wave 2 (`R4` Private GHSA Dual-Critic Bar):**
   - Whenever `K >= 3`, any claim targeting `R4` (unsent Private Security Advisory draft) must independently clear Q1–Q8 ([`../../oss-security-audit/references/fp-gate-and-router.md`](../../oss-security-audit/references/fp-gate-and-router.md)) on **two distinct foreign families outside `origin_set`**.
   - **Shared-origin guard:** If `|COUNCIL_ROSTER \ origin_set| < 2` at `K >= 3` (for example, `F_0` and `F_1` co-originated a claim when `K = 3`, leaving only `F_2` foreign), do NOT fall back to co-originator `F_0` or `F_1` — **hold `R4` in `R2`** (Conditional / Evidence Hold) until a second foreign family reviews it or a human resolves it.
   - When `K < 3`, apply and explicitly disclose the smaller-roster fresh-context fallback (and hold `R4` in `R2` whenever fresh-context separation is unavailable).

### Concrete Critic Lookup Table

| Roster Size `K` | Wave-1 `origin_set` | Wave-2 Primary Critic | Wave-2 Second Critic (`R4` GHSA) |
| :--- | :--- | :--- | :--- |
| `K = 1` (`[F_0]`) | `{F_0}` | Fresh-context `F_0` (zero history, `fork_turns="none"` / new session) | Disclosed `single-family-fresh-context` check (hold `R4` in `R2` if fresh context unavailable) |
| `K = 2` (`[F_0, F_1]`) | `{F_0}` or `{F_1}` | Strict swap `F_{(i+1) mod 2}` | Disclosed dual-roster fresh-context check on foreign family |
| `K = 2` (`[F_0, F_1]`) | `{F_0, F_1}` (shared) | Disclosed fresh-context fallback (zero Wave-1 history) | Hold `R4` in `R2` or require disclosed fresh-context primary-source check |
| `K = 3` (`[F_0, F_1, F_2]`) | `{F_i}` (single) | `F_{(i+1) mod 3}` | `F_{(i+2) mod 3}` (2 distinct families outside `origin_set`) |
| `K = 3` (`[F_0, F_1, F_2]`) | `{F_0, F_1}` (shared) | `F_2` (sole foreign family) | **Unavailable (`< 2` foreign families) -> Hold `R4` in `R2`** (never assign `F_0` or `F_1`) |
| `K >= 4` (`[F_0..F_{K-1}]`) | `{F_i, F_m}` (shared) | First `F_r not in origin_set` | Second distinct `F_s not in origin_set` (`s != r`) |

### Blind Verification Packet Schema (Wave 1 -> Wave 2)

Strip hunter prose, adjectives, severity guesses, confidence scores, **and `origin_family` / `origin_set`** before handing any claim to Wave 2. Keep `origin_set` strictly in coordinator state; pass ONLY this critic-visible payload:

```yaml
claim_id: C-001
target_ref: <HEAD_SHA>
location: path/to/file.ext:120-145
claimed_boundary: "Brief neutral statement of the invariant or trust boundary"
primary_evidence:
  - "path/to/file.ext:120-145"
  - "SCRATCH_DIR/snapshots/prs.json (item #195)"
```

---

## 4. Council Quorum Rules & AI Authorship Policy Gate

### Quorum Rules (Evidence Beats Voting)

Never resolve verification by raw vote count: two models repeating an unchecked assumption lose to one model citing a disproving `file:line`.

| Wave-2 Outcome | Required Verdict | Next Step |
| :--- | :--- | :--- |
| **Unanimous / Multi-Family Confirmed** (`0` cited refutations, all citations re-opened on `HEAD_SHA`) | `[VERIFIED by <critic_family>]` | Promote to Wave-3 Action Plan (Buckets 1–4 or `R4` unsent private draft when critic bar is met). |
| **Single Cited Primary-Source Refutation** (disproved by `HEAD_SHA` line, `SECURITY.md` non-goal, existing test, or live comment URL) | `[DROPPED: <reason + citation>]` | Record in Dropped / Protected Ledger so later runs do not rediscover it. |
| **Unresolved Cross-Family Split** (neither family produces a decisive disproof on primary source) | `[AMBIGUOUS: <split reason>]` (`R2 Hold`) | Never silently drop a High/Critical split and never file it raw. Emit the ONE missing fact or non-destructive local verification check + pass/fail rule. |
| **Insufficient Foreign Critics or No Fresh-Context Separation** | `independence = pending` (`R2 Hold`) | Withhold all `R4` private advisory drafts; emit handoff prompt for a fresh session or second foreign family. |

### Mandatory AI Authorship Policy Gate (Review vs. Code Authorship)

1. **Waves 0–2 (Read-Only Audit & Review):** Use every family in `COUNCIL_ROSTER` unless `CONTRACT.md` cites an explicit repo ban on AI-assisted reviews or comments (in which case halt GitHub drafting immediately).
2. **Wave 3 Bucket 4 & Surgical PR Authoring:** Before editing any repository file, check `SCRATCH_DIR/wave0/CONTRACT.md`:
   - Select an authoring model explicitly marked `PERMITTED_AUTHOR` by `CONTRIBUTING.md`.
   - Keep `REVIEW_ONLY` or `BANNED` families strictly out of code edits (or hand the verified bug spec to a human to write the patch).
   - Disclose the exact authoring model, harness, and reviewing council models accurately in the PR description.

---

## 5. Standard 8-Field Worker BRIEF Template

Issue every Wave-1 hunter and Wave-2 critic an explicit 8-field brief with disjoint output paths and a hard stop rule (passing check OR max 1 retry):

```text
BRIEF FOR: <worker-id, e.g., W2-pr-reviewer or V1-security-adversary>
ROLE: <2-5 word specialist role + assigned family slot>
GOAL: <Single bounded objective for this wave>
CONTEXT:
  - Target repo: <OWNER/REPO> at <HEAD_SHA> (read-only static snapshot: <TREE_DIR>)
  - Contract: <SCRATCH_DIR>/wave0/CONTRACT.md
  - Tree vetting: <SCRATCH_DIR>/wave0/TREE_VETTING.md
  - Inputs: <exact unit file list <= 12 files / <= 96 KB OR SCRATCH_DIR/snapshots/... OR blind packet>
  - Helper scripts: <absolute paths resolved under trusted $TOOLS (../../scripts in source or ../scripts installed), invoked from neutral cwd via python -B "$TOOLS/<name>.py"; never target-repo scripts>
DONE WHEN:
  - Every claim cites 1-based repo-relative path:line, HEAD_SHA, or live snapshot URL
  - Disjoint output written to <SCRATCH_DIR>/<wave>/<file>.md (or returned verbatim if sandboxed)
  - Unchecked items explicitly marked "not verified" / "not run" (max 1 retry if blocked)
DO NOT:
  - Do not run mutating gh commands, git push, target build/test/install scripts, or edit target files
  - Do not read other Wave-1 workers' outputs (blind hunt) or Wave-1 transcripts (Wave-2 critics)
  - Do not open .env*, print raw secrets, or include private local paths in drafts
THINKING LEVEL: <MEDIUM for bounded extraction | HIGH for hunting/synthesis | XHIGH for Wave-2 adversarial verification>
RETURN: <Exact compact summary format + output file path + candidate/verified/dropped counts>
```

---

## 6. Token-Burn Budget Split & Scratch Layout

### Recommended Budget Split (`2M–10M` Private Tokens)

```text
10% | Wave 0: Council Discovery, Hostile-Tree Vetting, CONTRACT.md, Canary Preflight & Single-Pass Snapshots
45% | Wave 1: Blind Multi-Family Parallel Hunting (<=12-file Units + Live Backlog/PR/Release Inventories)
35% | Wave 2: Cross-Family Blind Adversarial Verification (Non-Originator Q1-Q8 + Live Comment/Line Ground-Truth)
10% | Wave 3: Maintainer-Ready 4-Bucket Action Plan Synthesis + Hard Human-Approval Stop
```

### Safe Clone & Helper Command Reference (Wave 0–2)

```sh
# Resolve TOOLS from trusted pack root (../../scripts in source) or installed sibling (../scripts), run from a neutral cwd:
git -c core.hooksPath=/dev/null -c core.fsmonitor=false clone --no-checkout -- "$SOURCE" "$CLONE"
git -C "$CLONE" -c core.hooksPath=/dev/null ls-tree -r --full-tree "$HEAD_SHA" --
# Inspect modes/links and .git/hooks separately, materialize static link-free $TREE (excluding prohibited files), then vet:
python -B "$TOOLS/vet_tree.py" "$TREE" --markdown > "$SCRATCH_DIR/wave0/TREE_VETTING.md"
python -B "$TOOLS/canary_preflight.py" --preflight-only --json
python -B "$TOOLS/canary_preflight.py" --scan "$TREE" --out "$SCRATCH_DIR/canary-scan" --json
python -B "$TOOLS/snapshot_github.py" --repo "$SLUG" --out "$SCRATCH_DIR" --include-discussions --include-releases
python -B "$TOOLS/dedup_comments.py" --drafts "$DRAFTS" --snapshot "$SCRATCH_DIR/snapshots" --json
# Three separate verify_release.py modes (collect measured digests & signer/predicate metadata separately):
python -B "$TOOLS/verify_release.py" --checksums FILE --dir ASSETS --json
python -B "$TOOLS/verify_release.py" --tarball FILE.tar.gz --repo LOCAL_GIT --ref SHA [--strip-prefix P] [--allow-extra GLOB] --json
python -B "$TOOLS/verify_release.py" --gh-verify --gh-repo OWNER/REPO --tag TAG --json
```

### Disjoint Scratch Directory Layout (Strictly Outside Target Clone, Mode `0700`)

```text
SCRATCH_DIR/
├── canary-scan/
│   └── findings.jsonl          # Redacted output of python -B "$TOOLS/canary_preflight.py" --scan "$TREE" --out "$FRESH" --json (ephemeral canary auto-cleaned)
├── wave0/
│   ├── COUNCIL_ROSTER.md       # Live authenticated families, council_mode, coordinator origin_set/critic map
│   ├── TREE_VETTING.md         # Stdout of python -B "$TOOLS/vet_tree.py" "$TREE" --markdown (skips reading .env*; exit 0/2/1)
│   └── CONTRACT.md             # Policy supremacy rules, AI review/author matrix, non-goals, GO/NO-GO
├── snapshots/                  # Output of python -B "$TOOLS/snapshot_github.py" --repo "$SLUG" --out "$SCRATCH" --include-discussions --include-releases (manifest.json, issues.json, prs.json, closed_unmerged_prs.json, discussions.json, releases.json)
├── wave1/
│   ├── 01-backlog-tidy.md      # W1 output
│   ├── 02-pr-review.md         # W2 output
│   ├── 03-supply-chain-ci.md   # W3 output
│   ├── 04-code-security.md     # W4 output
│   └── 05-docs-ci-maintenance.md # W5 output
├── wave2/
│   ├── 01-security-verdict.md  # V1 cross-family adversarial verdict (Q1-Q8)
│   └── 02-ground-truth-verdict.md # V2 live file:line + dedup_comments.py + commit-comment/semantic check
└── ACTION-PLAN.md              # Wave-3 4-bucket maintainer plan + Dropped Ledger + HARD STOP
```
