# Multi-Provider Council & Token-Burn Architecture

This document defines how **OSS Contributor Council** orchestrates **every distinct AI provider and model family** a contributor has available — turning private compute into verified, ultra-compact maintainer relief.

---

## 1. The Token-Burn Asymmetry Principle

Most AI open-source contributions invert the economics of attention: a contributor burns 20k tokens in one hasty chat and dumps a 400-line PR or speculative vulnerability writeup onto a maintainer who spends 30+ minutes closing noise.

**The Token-Burn Asymmetry Principle flips that ratio:**
- Burn **2M to 10M tokens privately** across sharded read-only hunters, deterministic scanners, backlog cross-graphs, and cross-family adversarial critics.
- Deliver **10 to 25 lines of verified signal** to the maintainer (`>= 200,000` private tokens burned per line of maintainer reading time).

### Where burning tokens pays off vs. where it backfires

| Token spend pattern | Effect on quality | Why |
| :--- | :--- | :--- |
| **Bad burn:** Paste whole repo into one 120k-token chat | Worse than a small scan | Recall collapses as context swells (`8/100` at 27k tokens → `1/100` at 100k tokens, `cdmx-in/WRITEUP.md`). |
| **Bad burn:** Ask the same session to verify its own findings | Confirms false positives | Models defend their own reasoning and inherit framing bias (`arXiv:2603.18740`). |
| **Good burn:** Shard into small read-only units (`<= 12` files / `<= 96 KB`) | High attention density | Every branch, error path, and wrapper script gets read line by line. |
| **Good burn:** Hunt blindly across **all available model families** | ~2x+ true recall | Decorrelated blind spots; Cloudflare benchmarks show one pass catches ~50% of defects. |
| **Good burn:** Run full backlog dedup, `n*(n-1)/2` PR conflict maps, and history-lens sweeps | High maintainer relief | Closes duplicates, flags already-fixed issues, and prevents duplicate bot/human comments. |
| **Good burn:** Reserve **30%–35%** of budget for **cross-family blind adversarial refutation** | Near-zero false positives | Kills specious GHSAs, catches test-breaking fixes, and suppresses already-covered notes. |

---

## 2. Dynamic Council Discovery (Use Every Provider You Have)

Before launching Wave 1, the Coordinator runs **Step 0 — Provider Discovery** to assemble `COUNCIL_ROSTER` from every distinct model family configured in the contributor's environment:

| Family Slot | Example Providers / Models | Typical Strength in OSS Council |
| :--- | :--- | :--- |
| **Anthropic (`claude`)** | Claude Opus / Sonnet (Claude Code, Agent Teams, OpenCode, T3 Code) | Deep code-flow comprehension, nuanced `CONTRIBUTING.md` / threat-model calibration, clean surgical diffs, ruthless false-positive refutation |
| **OpenAI (`openai` / `codex`)** | GPT-6.3 Astra / Codex / Sol (Codex CLI, T3 Code, Cursor) | Exhaustive edge-case enumeration, strict table reconciliation, shell/CI/supply-chain parsing, formal invariant tracing |
| **Google (`gemini` / `antigravity`)** | Gemini 4 Neon / Hydrogen / Carbon (Antigravity, T3 Code, Gemini CLI) | Fast parallel unit fan-out, long-horizon synthesis, adversarial security-boundary checking, clear concise drafts |
| **Open / Local / Other (`opencode`, `grok`, `muse`, `ollama`)** | Local Qwen / DeepSeek / Llama, Grok, Muse, OpenCode models | Cheap local triage/extraction/test-case drafting without leaking private scratch data; extra independent critic diversity |

### Discovery Rules
1. **Inspect what is actually authenticated and enabled** (e.g., T3 Code `orchestrator_capabilities`, Claude Code environment + optional read-only CLI checks for `codex --version` / `gemini --version` / `opencode --version` / `ollama list`, or explicit user-provided `COUNCIL_PROVIDERS`).
2. **Never invent or fabricate unavailable providers.** Record the exact live roster in the Run Header:
   - `K >= 3` families (e.g., `Claude + Codex/Astra + Gemini/Neon`): **Full Multi-Family Council**
   - `K == 2` families (e.g., `Astra + Neon`, or `Claude + Codex`): **Dual-Family Council**
   - `K == 1` family (e.g., `Claude Code standalone`, `Sonnet` hunters + `Opus` fresh-context critics): **Single-Family Fresh-Context Council** *(explicitly labeled; still enforces zero shared Wave-1 chat history)*
3. **Never silently downgrade or swap providers without recording it.** If a provider hits quota/rate limits mid-run, log the exact fallback in the Run Header and preserve cross-family rotation on remaining families.

---

## 3. Cross-Family Rotation Protocol ("Nobody Grades Their Own Homework")

Running a second pass on the *same* model family helps with sampling variance, but fails on correlated blind spots and stylistic self-agreement. Pairing **all available distinct model families** fixes four failure modes simultaneously:

1. **Decorrelated blind spots:** Different training recipes catch different defect classes (shell word-splitting, symlink/TOCTOU races, CI expression injection, state-machine ordering, parser divergence, cross-file contract drift).
2. **Zero stylistic self-agreement:** Stripping hunter prose down to `{claim_id, file:line, boundary, raw evidence}` and handing it to a *different* model family removes conversational anchoring and shared persuasion bias.
3. **Eliminating framing bias:** Models degrade when primed with severity labels or hunter confidence (`arXiv:2603.18740`). Blind packets contain primary evidence only.
4. **Resilience against safety-filter drift:** When one provider's classifier balks at a sensitive auth/privilege file during a defensive audit, another family covers the unit cleanly.

### Derangement Assignment Formula (Wave 1 → Wave 2)

Given `COUNCIL_ROSTER = [F_0, F_1, ..., F_{K-1}]`:
- **Wave 1 (Blind Parallel Hunting):**
  - Distribute domain lanes across all `K` families (for high-stakes security units, assign **2 distinct families blindly** to the same unit without sharing outputs, then union candidates by deterministic fingerprint `component + root_cause`).
- **Wave 2 (Adversarial Derangement Rotation):**
  - Every candidate authored by `F_i` is sent to a fresh-context critic from `F_{(i + 1) mod K}` (strictly `j != i` whenever `K >= 2`).
  - For **Private Security Advisory (`R4`) candidates**, require **2 distinct foreign families** (`F_{(i+1) mod K}` and `F_{(i+2) mod K}` when `K >= 3`) to independently clear Q1–Q8!
- **Council Quorum Rules (Evidence Beats Voting):**
  - **No majority bullying:** Two models repeating an unverified guess lose to one model citing a disproving `file:line`.
  - **Unanimous / Multi-Family Confirmed (`0` cited refutations):** Promoted to Wave-3 Action Plan.
  - **Single Cited Refutation (verified on primary source):** Claim is `DROPPED` and logged in the Dropped Ledger so later runs skip it.
  - **Unresolved Split Between Families:** Marked `AMBIGUOUS` (`R2 Hold`). Never silently drop a High/Critical split and never file it raw; output the ONE missing fact or non-destructive local verification check needed to settle it.

---

## 4. Mandatory AI Authorship Policy Gate (Review vs. Code Authorship)

Many open-source repositories treat **AI review** and **AI code authorship** differently (for example, `pingdotgg/t3os` and `pingdotgg/t3code` allow any model as a reviewer while restricting which models may author PR code).

Therefore, the Council separates **Read-Only Audit/Verification** from **PR Code Authorship**:
1. **Waves 0–2 (Read-Only Audit, Triage & Verification):** Use the full `COUNCIL_ROSTER` (respecting any repo rule that bans AI comments/reviews completely).
2. **Stage 3 / Prompt 7 (Surgical PR Code Authoring):** Check `SCRATCH_DIR/wave0/CONTRACT.md` **before editing any file**.
   - Select an authoring model explicitly permitted by the repository's `CONTRIBUTING.md`.
   - Keep restricted models strictly out of code edits (or hand the verified spec to a human to write the patch).
   - Disclose the exact authoring model, harness, and any reviewing council models truthfully in the PR body.

---

## 5. Recommended Budget Split (`2M–10M` Private Tokens)

```text
10% | Wave 0: Hostile-Tree Vetting, Repo Rules Contract, Dynamic Council Discovery & Canary Scanners
45% | Wave 1: Blind Multi-Family Parallel Hunting (Small Units + Live Backlog/PR/Release Inventories)
35% | Wave 2: Cross-Family Blind Adversarial Refutation (Q1-Q8 + All-Comment Live Deduplication)
10% | Wave 3: Maintainer-Ready 4-Bucket Compression / Surgical PR Factory + Hard Human-Approval Stop
```
