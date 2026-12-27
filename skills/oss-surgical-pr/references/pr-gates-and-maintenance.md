# Surgical PR Gates (1–6) & Maintenance Sweep Rubrics (6A / 6B)

## Contents

1. [Full Gate 1–6 Verification Checklist](#1-full-gate-16-verification-checklist)
2. [Safe Isolation, `GIT_INDEX_FILE` & `gitleaks` Recipes](#2-safe-isolation-git_index_file--gitleaks-recipes)
3. [Gate 6 Handoff & PR Draft Template](#3-gate-6-handoff--pr-draft-template)
4. [Invariant Harvester (6A) Grading Matrix & Scoring](#4-invariant-harvester-6a-grading-matrix--scoring)
5. [Docs/CI/Platform Drift Sweeper (6B) Scoring & Ledgers](#5-docsciplatform-drift-sweeper-6b-scoring--ledgers)

---

## 1. Full Gate 1–6 Verification Checklist

Every check in Gates 1–5 must record one explicit status: `PASS`, `FAIL`, `BLOCKED`, `NOT RUN`, or `NOT APPLICABLE`. Never report green for skipped, filtered, or unavailable checks.

### Gate 1 — Live Eligibility & Governance

- [ ] Upstream repository resolved separately from any fork; UTC timestamp recorded.
- [ ] Target branch, live upstream `BASE_SHA`, local `HEAD`, worktree status, and newest supported release `R` + SHA recorded separately (`main` vs. `R`).
- [ ] Governance files read at `BASE_SHA` with `path:line` or URL citations: `CONTRIBUTING.md`, `SECURITY.md`, `AGENTS.md`, `CLAUDE.md`, issue/PR templates, linked org/AI policies, PR-cap and CI workflows.
- [ ] Live read-only search paged across ALL open issues, open PRs (including drafts), recent merges, and closed/superseded PRs by symptom, error text, renamed paths, and root cause. Confirmed not already fixed on `BASE_SHA` and no active competing PR exists.
- [ ] Intended author's open PR count against upstream (including drafts) counted with PR numbers/URLs vs. repo cap (plus exemption proof if applicable).
- [ ] AI authorship policy checked verbatim against every contributor/model touching patch code (even if CI enforcement is disabled). Restricted models confined to read-only review (if permitted) or work halted for human authorship.
- [ ] Non-security check passed (private vulnerabilities route exclusively to redacted `SECURITY.md` hold).

### Gate 2 — Frozen Failing-First Regression Test

- [ ] One-sentence contract recorded: broken behavior, minimal input, expected result, and invariant.
- [ ] Existing focused tests executed on unmodified `BASE_SHA`; pre-existing failures logged separately.
- [ ] Smallest deterministic regression test added in disposable copy (preferring a row in an existing parameterized test, exercising the real entry point, mocking external I/O only, with a nearby valid control case).
- [ ] Production files proven identical to `BASE_SHA`.
- [ ] Narrowest exact selector run twice from fresh state: recorded exact command, test ID, nonzero exit code, and decisive expected-vs-actual failure output (no skips, import errors, broken fixtures, empty selections, or timeouts).
- [ ] Test frozen before touching any production code.

### Gate 3 — Sibling Audit & Minimal Repair

Use this decision table across callers, sibling parsers, alternate paths, and platform branches in the same subsystem:

```markdown
| Location (`path:line`) | Trigger | Expected Result | Actual Result | Shared Root Cause? | Scope Decision (Include / Exclude + Reason) |
| :--- | :--- | :--- | :--- | :--- | :--- |
```

- [ ] Sibling variants included **only** when the same contract fails through the same root cause (and added to the failing-first baseline).
- [ ] Narrowest repair implemented: stable signatures/defaults/diagnostics, docs touched only if required by the same fix, zero opportunistic renames, formatting churn, new dependencies, broad exception swallowing, or weakened assertions.
- [ ] Frozen test replayed with identical command, environment, and test digest: fails on clean `BASE_SHA` copy, passes on candidate patch (alongside valid control).

### Gate 4 — Exact CI Parity, Oldest Runtime & Secret Scan

```markdown
| Check | Exact Command | Tool Version | Exit Code | Counts (Pass/Fail/Skip) | Status | Decisive Output Tail |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
```

- [ ] Regression test, sibling cases, subsystem suite, and full project test suite executed.
- [ ] Exact CI linters, type checks, format checks (without auto-fix), and schema/hygiene checks executed with exact CI selectors, exclusions, severity, and flags.
- [ ] Changed files checked on the **oldest supported runtime** per language/tool role (minimum Python `py_compile`/AST + focused tests, minimum Node `--check`, declared shell mode, minimum Git flags).
- [ ] Mandated integration/VM/layer checks run only in an authorized environment; any unavailable check marked `NOT RUN` or `BLOCKED` with explicit impact.
- [ ] `gitleaks dir --redact --no-banner` run on the isolated candidate tree AND `gitleaks stdin --redact --no-banner` run on the complete proposed diff, verifying both producer and scanner exit codes.

### Gate 5 — Diff Minimizer, Clean Replay & Cross-Family Review

- [ ] Fresh private temporary `GIT_INDEX_FILE` used outside the repo tree (saving/restoring any prior `GIT_INDEX_FILE`) to inspect `git diff --cached --check`, `--stat`, `--numstat`, and export exact patch bytes via `git diff --cached --binary --output="$SCRATCH/candidate.patch" "$BASE_SHA"` (never re-encoding in a shell pipeline). User's checkout and index verified untouched.
- [ ] Every diff hunk justified as strictly necessary for the one repair, its proof, or required docs; zero stray whitespace, mode flips, debug prints, or temporary helpers. Re-scan the exact final patch artifact with `gitleaks` after any Gate 5 edits before showing it.
- [ ] Complete patch cleanly applied (`git apply --check` + `git apply`) to a second fresh disposable copy of `$BASE_SHA` and regression test verified green with no untracked helpers.
- [ ] Fresh-context council critic from a **different model family** (or fresh isolated context if single-family, disclosed explicitly) reviewed the final diff against `CONTRIBUTING.md` and `BASE_SHA`.
- [ ] Live upstream `BASE_SHA`, duplicate search, author open-PR cap, and policy rechecked immediately before handoff (rebuild or mark `STALE` if base moved).

### Gate 6 — Final Status

- [ ] Status is `READY FOR HUMAN REVIEW` only when every required Gate 1–5 check is verified; otherwise `HOLD` with exact reason.
- [ ] Separate **"What I ran"** and **"What I could NOT run"** sections populated truthfully.
- [ ] Draft PR title and body match `.github/pull_request_template.md` with honest AI model + harness disclosure.
- [ ] **HARD STOP** honored — zero `git push`, `gh pr create`, or remote mutations executed.

---

## 2. Safe Isolation, `GIT_INDEX_FILE` & `gitleaks` Recipes

Keep all disposable clones, temp indexes, patches, and scan logs in a private scratch directory outside the repository working tree. Substitute actual quoted variables (`$LOCAL_CHECKOUT`, `$SCRATCH`, `$BASE_SHA`, reviewed paths) before running any recipe in either shell.

### Isolated Disposable Copy (Hooks Disabled)

```sh
# POSIX shell (inspect git ls-tree before checkout; adapt variables for PowerShell)
git -c core.hooksPath=/dev/null -c core.fsmonitor=false clone --no-checkout -- "$LOCAL_CHECKOUT" "$SCRATCH/work"
git -C "$SCRATCH/work" -c core.hooksPath=/dev/null ls-tree -r --full-tree "$BASE_SHA" --
git -C "$SCRATCH/work" -c core.hooksPath=/dev/null checkout --detach "$BASE_SHA"
```

### Private Temporary `GIT_INDEX_FILE` Diff Minimizer

Never stage into the user's `.git/index` and never pipe Git's diff bytes through a text-re-encoding shell cmdlet:

```sh
# POSIX shell (subshell keeps caller GIT_INDEX_FILE untouched; pass each reviewed path quoted)
(
  set -eu
  export GIT_INDEX_FILE="$SCRATCH/tmp-pr.index"
  rm -f "$GIT_INDEX_FILE"
  git -C "$SCRATCH/work" read-tree "$BASE_SHA"
  git -C "$SCRATCH/work" add -- "$REVIEWED_PATH_1" "$REVIEWED_PATH_2"
  git -C "$SCRATCH/work" diff --cached --check "$BASE_SHA"
  git -C "$SCRATCH/work" diff --cached --stat --numstat "$BASE_SHA"
  git -C "$SCRATCH/work" diff --cached --binary --output="$SCRATCH/candidate.patch" "$BASE_SHA"
)
```

```powershell
# PowerShell 5.1+ (save/restore GIT_INDEX_FILE in finally, check $LASTEXITCODE, never re-encode patch bytes)
$prevIndex = $env:GIT_INDEX_FILE
$tmpIndex = Join-Path $Scratch "tmp-pr.index"
$patchPath = Join-Path $Scratch "candidate.patch"
try {
  Remove-Item -Force -ErrorAction SilentlyContinue $tmpIndex
  $env:GIT_INDEX_FILE = $tmpIndex
  git -C "$Scratch\work" read-tree "$BaseSha"; if ($LASTEXITCODE -ne 0) { throw "git read-tree failed" }
  git -C "$Scratch\work" add -- @ReviewedPaths; if ($LASTEXITCODE -ne 0) { throw "git add failed" }
  git -C "$Scratch\work" diff --cached --check "$BaseSha"; if ($LASTEXITCODE -ne 0) { throw "git diff --check failed" }
  git -C "$Scratch\work" diff --cached --stat --numstat "$BaseSha"; if ($LASTEXITCODE -ne 0) { throw "git diff --stat failed" }
  git -C "$Scratch\work" diff --cached --binary --output="$patchPath" "$BaseSha"; if ($LASTEXITCODE -ne 0) { throw "git diff --output failed" }
} finally {
  if ($null -ne $prevIndex) { $env:GIT_INDEX_FILE = $prevIndex } else { Remove-Item Env:GIT_INDEX_FILE -ErrorAction SilentlyContinue }
}
```

### Dual `gitleaks` Scan (Tree + Final Patch)

```sh
gitleaks dir --redact --no-banner "$SCRATCH/work"
gitleaks stdin --redact --no-banner < "$SCRATCH/candidate.patch"
```

Always check the exit code of both the patch producer and `gitleaks`. On Windows PowerShell, pass raw bytes without re-encoding (for example, `cmd /c "gitleaks stdin --redact --no-banner < \"$patchPath\""` and check `$LASTEXITCODE`). **Re-scan the exact final patch artifact again after any Gate 5 edits, before showing or handing it off.** Never print an unscanned patch or suppress a genuine secret finding.

---

## 3. Gate 6 Handoff & PR Draft Template

````markdown
## Gate 6 Handoff — <READY FOR HUMAN REVIEW | HOLD>

- **Upstream / Branch / Base SHA:** `<OWNER/REPO>` `<branch>` @ `<BASE_SHA>` (UTC: `<ISO-8601>`)
- **Latest Supported Release Comparison:** `<TAG>@<RELEASE_SHA>` (`affected` / `not affected` / `unverified`)
- **Duplicate & Cap Check:** `0` active duplicates (`<searched queries>`); author open PRs: `<N>/<CAP>` (`<URLs or none>`)
- **Policy & Authorship Compliance:** `<CONTRIBUTING.md:line citations>`; author model `<MODEL>` permitted; critic model `<CRITIC_MODEL>`
- **Local Patch Path & SHA-256:** `<SCRATCH/candidate.patch>` (`<sha256>`)

### Diagnosis & Sibling Scope
- **One-sentence bug contract:** <broken behavior, input, expected result, invariant>
- **Excluded siblings:** <list or "none">

### Failing-Before / Passing-After Proof
- **Clean base (`<BASE_SHA>`):** `<exact command>` -> exit `<code>`
  ```text
  <raw decisive failing output tail>
  ```
- **Candidate patch (fresh-clone replay):** `<exact command>` -> exit `<code>`
  ```text
  <raw decisive passing output tail>
  ```

### Diff Summary
```text
<git diff --stat output>
```

### What I ran
- `<PASS>` `<check name>` — `<exact command>` (tool `<version>`, exit `0`, `<counts>`)

### What I could NOT run
- `<NOT RUN | BLOCKED>` `<check / VM / OS / hardware>` — `<reason>` | **Impact:** `<what remains unverified>`

### Draft PR (matches `.github/pull_request_template.md`)
- **Title:** `<concise conventional or repo-style title>`
- **Body:** Problem, how found (honest, never invented personal experience), minimal change, observed verification, explicit limitations, linked issue (if permitted), and truthful AI model + harness disclosure in the template's required section.

HARD STOP — Awaiting explicit human approval before `git push` or `gh pr create`.
````

---

## 4. Invariant Harvester (6A) Grading Matrix & Scoring

Run strictly read-only at a pinned `<SHA>` (using `git show <SHA>:<path>` so local edits cannot taint the sample).

### Two Independent Inventories

1. **Documented Promises:** Extract every default, guarantee, prohibition, error outcome, compatibility claim, and conditional promise from `README.md`, `SECURITY.md`, `docs/**`, `CONTRIBUTING.md`, `AGENTS.md`, and CI/release workflows. Split conjunctions into atomic rows:
   > `Given [state and platform], when [action], expect [observable result], unless [documented exception].`
2. **25 Recent Bug/Security Fixes:** Walk `git log --topo-order --format='%H %P %s' <SHA>` skipping unrelated commits until 25 distinct bug or security fixes are collected (or history ends). Cite actual landed lines — never trust PR descriptions alone.

### Weakened-Test Detection Checklist

For every apparent test match, ask: **"If the original mistake returned, which assertion would fail and what would it observe?"** Flag any test exhibiting:
- Removed or commented-out assertions relative to the fixing commit.
- Widened exception catches (`except Exception`, `catch {}`) swallowing failure modes.
- Mocks bypassing the real decision logic (mocking external I/O preserves the decision; mocking the decision proves nothing).
- Assertions checking values constructed by the test fixture itself rather than production output.
- Empty loops, conditional early returns, `xfail`, platform guards, or CI selector exclusions skipping the case.

### Four-Grade Coverage Matrix

Keep **coverage grade** strictly separate from **execution evidence** (`local`, `same-SHA CI`, `static only`, `unavailable` with job URL and pass/fail/skip counts).

| Grade | Exact Criteria |
| :--- | :--- |
| `Covered` | Reachable assertion on the real observable outcome, credible failure signal on regression, and selected by normal CI on all applicable platforms. |
| `Partial` | Protects only a subset of the contract, omits required platforms/branches, or asserts a weaker invariant than promised (state the missing condition). |
| `Missing` | No effective assertion remains after documented search (a fully mocked decision or unconditional skip earns zero credit). |
| `Runtime-Only` | Inherently requires a live kernel, real service, VM, or physical device (split out any fast, unit-testable config/parsing sub-promise first). |

Keep inaccessible evidence in a separate **`Unassessed`** register outside the four grades.

Reconciliation invariant: `active IDs = Covered + Partial + Missing + Runtime-Only + Unassessed`.

### Top `<= 5` Test Proposal Scoring Formula

Consider only `Missing` rows and uncovered portions of `Partial` rows (check open test PRs first to prevent duplicates). Prefer deterministic cases in existing suites with zero network calls, sleeps, or new dependencies.

```text
Score = (Impact * Evidence_of_Recurrence * Ability_to_Distinguish_Failure) / Cost
```

Rate each factor `1` to `3` and show explicit arithmetic:
- **Impact:** `3` security/data-loss/broken core contract, `2` functional regression or platform break, `1` minor edge-case diagnostic.
- **Evidence of recurrence:** `3` repeated historical regressions or weakened prior test, `2` single prior bug fix or fragile multi-branch contract, `1` documented invariant without prior failure history.
- **Ability to distinguish failure:** `3` deterministic direct assertion on real entry point, `2` indirect observable signal, `1` noisy or partial oracle.
- **Cost:** `1` tiny row in existing fast suite, `2` small new unit test/fixture, `3` multi-file harness or slow test.

### 6A Delivery Table

```markdown
| ID | Atomic Promise & Scope | Source Lines / Fix SHA | Implementation (`path:line`) | Test & Assertion Lines | CI Job / Guards | Execution Evidence | Grade | Residual Gap |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
```

For each top `<= 5` finalist specify: row ID, target test file, case name, smallest fixture, exact observable expectation, healthy control, expected failing assertion on old behavior, exact focused command, CI job, score arithmetic, and the **best reason to reject it**. **HARD STOP — do not edit files.**

---

## 5. Docs/CI/Platform Drift Sweeper (6B) Scoring & Ledgers

Run strictly read-only at a pinned `<SHA>`. Exclude style preferences, optional modernization, and speculative portability work.

### Dual Ledger & Environment Grid

1. **Live Duplicate Snapshot First:** Page all open issues and open PRs (including drafts) before inspecting docs.
2. **Occurrence Ledger:** Inventory every executable, subcommand, CLI flag, env var, file path, script, anchor/link, permission, OS, shell, and minimum runtime version mentioned in docs, templates, scripts, and workflows.
3. **Implementation Ledger:** Independently derive real behavior from argument parsers, help generators, package scripts, shebangs, executable bits, env readers, config precedence, exact-case tracked paths, and expanded CI commands.
4. **Environment Separation:** Compare effective behavior across **contributor host**, **build host**, and **target system** for every promised OS (Linux, macOS, Windows) and oldest promised runtime (checking exact file/test selectors, GNU vs. BSD flags, pipeline error propagation, and template field IDs). Never claim a macOS reproduction from a Linux simulation.

### Occurrence Dispositions

Assign exactly one disposition per checked occurrence:
- `Match` — Documented behavior matches implementation and CI on all stated platforms.
- `Intentional difference` — Cited divergence documented or explicitly chosen by maintainers.
- `Verified drift` — Reproducible or statically proven mismatch surviving disproof checks.
- `Unverified` — Required OS/runtime/tool unavailable to test safely.
- `N/A` — Out-of-scope or excluded non-behavioral prose.

### Top `<= 5` Drift Scoring Formula

Suppress every survivor already covered by an open issue, open PR, recent merge, or rejected proposal (log permalink in the suppression log). Refresh live `HEAD` right before scoring.

```text
Score = (Impact * Reach) / max(1, estimated_additions + estimated_deletions)
```

Exact `1–3` factor definitions:
- **Impact:**
  - `3` — Blocked contributor setup or false assurance from a required check (e.g., documented local check misses files CI actually enforces).
  - `2` — Failed documented step with an available workaround.
  - `1` — Concrete unnecessary contributor work or confusion.
- **Reach:**
  - `3` — Default contributor or user path.
  - `2` — Supported subset (e.g., macOS/Windows contributors or specific subsystem).
  - `1` — Optional or advanced path.

### 6B Occurrence Ledger

```markdown
| ID | Source (`file:line`) | Literal / Prereqs | Platform | Authoritative (`file:line` / URL) | Actual Outcome | Disposition | Duplicate / Evidence ID |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
```

Return pinned context, support grid, occurrence ledger, suppression log, and top `<= 5` ranked fixes (both citations, who gets stuck, safe repro or static proof, minimal edit, estimated diff, score arithmetic, live search UTC, policy fit, and verification commands). Return zero if nothing qualifies. **HARD STOP — zero edits or GitHub writes.**
