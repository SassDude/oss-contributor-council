# Triage, PR Queue & Release Re-Audit Schemas

## Contents

1. [Typed Backlog Graph Edges](#1-typed-backlog-graph-edges)
2. [Five Separate PR Policy Gates & Verdicts](#2-five-separate-pr-policy-gates--verdicts)
3. [Cross-PR `n*(n-1)/2` Conflict-Pair Schema](#3-cross-pr-nn-12-conflict-pair-schema)
4. [Release-to-Release Verification & Checklist Schemas](#4-release-to-release-verification--checklist-schemas)
5. [Maintainer Brief & Evidence Appendix Templates](#5-maintainer-brief--evidence-appendix-templates)

---

## 1. Typed Backlog Graph Edges

Every edge in the backlog cross-graph requires **two stable endpoints**, **primary-source proof** (immutable commit/blob/comment URLs), and a **concrete falsifier** (what evidence would break the link). Keep partial overlaps distinct from duplicates — partial overlaps do not compose transitively into `DUPLICATE_OF`. Break cycles and point every confirmed duplicate directly to the surviving canonical item.

| Edge Type | Direction (`From -> To`) | Required Proof | Concrete Falsifier |
| :--- | :--- | :--- | :--- |
| `DUPLICATE_OF` | Duplicate item -> Canonical survivor | Identical trigger, violated contract, and affected path/version across both items; zero unresolved unique subproblems on `From`. | Different platform, separate root cause, or an unaddressed subproblem unique to `From`. |
| `PARTIAL_OVERLAP` | Open item -> Related item/PR | Shared component or symptom with documented non-overlapping edge cases or acceptance criteria on either side. | Full behavioral equivalence (upgrade to `DUPLICATE_OF`) or disjoint execution paths (drop edge). |
| `FIXED_BY` | Open issue -> Landed commit / merged PR | Before/after trace on live `HEAD` (`H`) with fixing commit SHA, `H` `path:line`, ancestry check, and zero subsequent revert. | Issue still reproduces on `H`, fix only covers a subset of reported variants, or commit was reverted. |
| `REPLACED_BY` | Open/dead PR -> Active or merged replacement PR | Explicit replacement reference or verified diff comparison proving `To` covers the entire valid change of `From`. | `From` carries unique test coverage, edge-case handling, or platform support absent from `To`. |
| `SUPERSEDED` | Stale/dead PR or issue -> Newer canonical PR/commit/decision | Newer merged commit, accepted PR, or architectural change renders `From`'s target path or premise obsolete on `H`. | Underlying bug still exists on refactored path or `From` addresses a still-live regression. |
| `REVERTED_BY` | Merged PR/commit -> Revert commit | Commit ancestry and tree diff proving the earlier change was backed out on `H`. | Revert was itself re-applied or only reverted an unrelated hunk. |
| `TRACKED_IN` | Issue/PR -> Canonical tracking issue or Discussion | Maintainer/project rule routing the topic to a canonical tracker or Ideas Discussion. | Item reports an actionable bug outside the tracking scope. |
| `BLOCKED_BY` | Open item -> Prerequisite PR, upstream bug, or owner decision | Concrete code dependency, unmerged base PR, or cited unanswered owner decision preventing merge. | Dependency landed on `H` or workaround removes the blocker. |
| `DECIDED_IN` | Open item -> Discussion / closed PR / ADR with owner ruling | Direct permalink to maintainer ruling plus verification that scope matches the open item verbatim. | Maintainer invited a revised approach or scope materially changed since the ruling. |

### Release-Proof Statuses (Separate `HEAD` vs. Latest Supported Release `R`)

A PR merge link never proves an issue is fixed for users on a released version. Always evaluate `H` and `R` independently:

- `VERIFIED ON R` — Fixing commit is an ancestor of `R`'s peeled commit, behavior holds on `R`, and matching test or reporter proof exists (if policy requires release retest, verify it exists).
- `HEAD ONLY` — Fix is proven on `H` with no revert, AND release `R` is verified not to contain the commit (hold closure if repo waits for release).
- `HEAD ONLY / R UNKNOWN` — Fix is proven on `H` with no revert, while latest supported release `R` is absent from the snapshot or its commit ancestry could not be verified (do not assert absence from `R` without checking `R`).
- `PARTIAL` — One reported symptom or platform is fixed, while another reported variant still fails.
- `STILL FAILS` — Claimed fix does not resolve the reported input on `H`.
- `UNKNOWN` — Missing commit visibility, inaccessible logs, or unverified runtime/hardware behavior on `H`.

### Competing-PR Decision Rule

Compare competing PRs against the same target behavior (scope, diff, missed cases, regressions, test sensitivity, exact-SHA proof, CI, policy fit, unique value). Prefer the **smallest complete, supported fix**; use chronology only as a tie-breaker. Emit `WINNER`, `KEEP BOTH` (distinct unique value), or `UNDECIDED`, always stating the exact **reversal condition**.

---

## 2. Five Separate PR Policy Gates & Verdicts

Evaluate operational and policy gates **separately from technical correctness**. Record each gate as `PASS`, `GAP`, `OWNER CALL`, `UNKNOWN`, or `N/A` with a `file:line` or URL citation from the governing base `B` (and compare `H` when `B != H`). A PR modifying a rule cannot grant itself an exemption.

| Gate | What to Verify | Common Pitfalls to Avoid |
| :--- | :--- | :--- |
| **Scope** | Bug fix vs. behavior change, single-problem discipline, required linked issue, maintainer invitation/exemption, competing approaches, ownership of system-wide decisions. | Treating unrequested feature refactors as bugs, or ignoring an explicit maintainer invitation in Discussions. |
| **Cap** | Open PR count per stable author across the whole repo (including drafts if covered), team status, current vouched list, at-limit vs. over-limit, opening-time count reconstruction for opening-only rules, workflow trigger types (`opened` vs. `synchronize`). | Counting drafts inconsistently, confusing "at cap" with "over cap", or treating an unreadable repo variable as proof. |
| **AI** | Apply linked AI policy verbatim to explicitly named code authors and model versions; separate reviewer-only use, permitted exceptions, named harness with undisclosed model, and missing required disclosure. | Inferring model identity from prose style, or demanding disclosure when repo policy does not require it. |
| **Proof** | Who ran what on which exact SHA, OS, container, generic VM, full install, or physical hardware; what changed and what was observed; whether later pushes invalidated earlier proof. | Counting skipped tests as passing, accepting pre-push proof after new commits, or treating `"could not run"` as verified instead of honest unverified disclosure. |
| **CI** | Match check suites, required jobs, attempts, and workflow events to exact PR head `P` (or verified merge of `B` + `P`). State the exact human blocker if waiting. (`snapshot_github.py` does not collect CI checks; fetch them separately.) | Treating green bot checks or `MERGEABLE` as required CI pass; mislabeling an opened-only cap workflow as missing CI; calling any `ACTION_REQUIRED` fork approval without checking the run reason. |

### Exact CI Check States

Use only these explicit states: `SUCCESS`, `FAILURE`, `PENDING`, `SKIPPED`, `CANCELLED`, `STALE`, `MISSING`, `UNKNOWN`, `ACTION_REQUIRED`.

### Open-PR Queue Verdicts

Assign exactly one primary verdict per live PR (keep operational gates visible even on `CANDIDATE`):

- `CANDIDATE` — Full source/comment review complete, technically sound, no unresolved blocker (still list any outstanding operational gate like fork CI approval or owner sign-off).
- `NEEDS CHANGES` — Verified technical defect, broken/weak test, or missing required change on `P`.
- `HOLD` — Blocked by policy gate, owner decision, unresolved dependency, missing proof, or active cross-family dispute (`AMBIGUOUS`).
- `SUPERSEDED` — Cleanly replaced by another open/merged PR or already fixed on `B`/`H`.
- `PENDING` — Newly opened or force-pushed during refresh; full audit not yet complete.
- `INCOMPLETE` — Pagination gap, truncated unreadable blob, omitted per-PR diff/source (even when inventory pagination `manifest.json` `complete: true` succeeded), or inaccessible thread prevented full verification (suppresses drafting and marks affected cross-PR pairs `unknown`).

---

## 3. Cross-PR `n*(n-1)/2` Conflict-Pair Schema

Account for **every unordered pair** of live open PRs (`n*(n-1)/2` pairs total; explicitly record `0 pairs` when `n <= 1`). Same file alone proves no conflict, and disjoint files can still conflict semantically when they mutate a shared config key, CLI flag, schema, fixture, or invariant.

Evaluate every meaningful pair in **both landing orders** (`PR_A -> PR_B` and `PR_B -> PR_A`) against their target bases.

### Pair Relation Taxonomy

- `textual conflict` — Overlapping hunks or adjacent context edits that fail clean merge in one or both orders.
- `semantic conflict` — Compiles/merges cleanly, but combined behavior breaks an invariant, config precedence, contract, or test assertion.
- `duplicate` — Both PRs fix the exact same root cause with no unique coverage delta.
- `partial overlap` — Shared symptom, file, or helper where each PR carries distinct behavior or edge-case coverage.
- `dependency` — One PR relies on types, helpers, or behavior introduced by the other (record required order).
- `independent edits` — Verified disjoint contracts and merge-clean in both orders (including same-file disjoint hunks).
- `unknown` — Missing/omitted diff visibility, binary/generated delta, or unreadable target prevented order analysis.

### Pair Matrix Table

```markdown
| Pair (A vs B) | Bases (B_A / B_B) | Relation | Failing / Interaction Scenario | Order (A->B vs B->A) & Least Risky Choice | Proof Links |
| :--- | :--- | :--- | :--- | :--- | :--- |
```

Reconciliation invariant: `count(detailed meaningful pairs) + count(verified independent pairs) + count(unknown pairs) = n * (n - 1) / 2`.

---

## 4. Release-to-Release Verification & Checklist Schemas

### Helper Invocations (`$TOOLS/verify_release.py`)

Resolve `TOOLS` from the trusted pack (`../../scripts` in source or `../scripts` installed sibling) and run from a neutral cwd in **three separate modes** (never combine modes):

```sh
python -B "$TOOLS/verify_release.py" --checksums FILE --dir ASSETS --json
python -B "$TOOLS/verify_release.py" --tarball FILE.tar.gz --repo LOCAL_GIT --ref SHA [--strip-prefix PREFIX] [--allow-extra GLOB] --json
python -B "$TOOLS/verify_release.py" --gh-verify --gh-repo OWNER/REPO --tag TAG --json
```

Exit `0` passes that specific check only; `1` means incomplete, invalid usage, or verifier unavailable; `2` means mismatch or unsafe/unverified input. Because `--checksums` does not print measured digests and `--gh-verify` discards `gh` output without binding a local asset or SLSA predicate, **collect measured digests and signer/subject/workflow/predicate metadata separately or mark `UNVERIFIED`**.

### Asset Integrity, Identity & Provenance Table

Record `VERIFIED`, `MISMATCH`, `ABSENT`, `UNVERIFIED`, or `N/A` **separately** for integrity, identity, and provenance. A matching colocated checksum proves integrity against that file only — never provenance. Keep access failures distinct from confirmed absence.

```markdown
| Asset | Asset ID | Bytes | Measured SHA-256 | Expected + Source | Integrity | Identity | Provenance |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
```

### Attestation Table

```markdown
| Subject Digest | Predicate Type | Verifier + Policy | Signer / Issuer | Workflow | Source Ref / Commit | Result |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
```

### Tarball-vs-Git Parity Table

Stream archive members without extracting to disk; stop on path traversal, collisions, unexpected symlinks, or special files.

```markdown
| Archive | Expected / Actual Member Count | Member Path | Delta (Missing / Extra / Altered / Mode) | Recipe / Export Proof | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
```

### Regression & Prior-Checklist Reconciliation

- **Regression categories:** `NEW REGRESSION`, `PRE-EXISTING`, `INTENTIONAL`, `TRANSIENT`, `FIXED AFTER N`, `INCONCLUSIVE`, `REJECTED`. Keep the `N` verdict even if `H` later fixed it.
- **Checklist statuses:** `FIXED` (every sub-condition holds on that exact revision), `PARTIAL`, `OPEN`, `REOPENED`, `SUPERSEDED`, `REJECTED`, `UNKNOWN`. Keep newly discovered defects in a separate cohort from the prior checklist.

```markdown
| Checklist ID | Atomic Condition | O | N | H | R | Proof Links | Remaining Verification |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
```

```markdown
| Transition (Old -> New) | Count | Checklist IDs |
| :--- | :--- | :--- |
```

---

## 5. Maintainer Brief & Evidence Appendix Templates

### Maintainer Brief (`<= 10` Short Lines)

Lead with the decisions a maintainer can execute immediately. Never count proposed closures as already closed, never imply approval, keep Maintainer Brief closure readiness distinct from public comment action (e.g., an already-confirmed `FIXED_BY` issue can be closure-ready with `NO COMMENT NEEDED` publicly), and exclude sensitive security details.

```markdown
Snapshot: <OWNER/REPO> | UTC: <ISO-8601> | H: <SHA> | R: <TAG>@<SHA> | Council: <ROSTER>
Coverage: <reviewed>/<live> open PRs, <issues_read>/<issues_live> open issues, <gaps or "0 gaps">
1. Safe closures ready: <count> (<#IDs + 1-clause reason + canonical/proof link>)
2. Highest-priority PR decisions: <#ID> (<verdict + exact blocker/owner call>)
3. Cross-PR conflicts: <count> meaningful pairs (<#A vs #B + recommended landing order>)
4. Highest-impact net-new catch / regression: <#ID or "None verified"> (<1-line summary + proof>)
5. Pending owner calls / CI approvals: <count> (<#IDs>)
Draft queue: <count surviving drafts, or "NO COMMENT NEEDED"> — HARD STOP (0 GitHub writes)
```

### Backlog Sweep Evidence Tables

```markdown
| Snapshot UTC | H | R@SHA | Inventory | Expected | Read | Pending IDs / Cursor |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
```

```markdown
| Rule | Applies To | Exception | Required Evidence | Observed Automation | Source (`path:line` / URL) |
| :--- | :--- | :--- | :--- | :--- | :--- |
```

```markdown
| From | Relation | To | Matched Behavior | Proof Links | Contrary Evidence / Falsifier |
| :--- | :--- | :--- | :--- | :--- | :--- |
```

```markdown
| Open ID | Primary Disposition | Fixing Commit + H Lines | R Proof Status | Challenger Objection | Owner Decision |
| :--- | :--- | :--- | :--- | :--- | :--- |
```

### Open-PR Queue Triage Matrix & Claim Ledger

```markdown
| PR@P | B / M | Author Count/Cap | Scope | AI | Proof@SHA | CI | Owner | Verdict | Next Step | Draft ID |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
```

```markdown
| Claim ID | B vs P Lines | Trigger | Observable Effect | Existing Thread URL (if any) | Independent Verifier | Keep / Drop Reason |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
```

### Draft & Deduplication Ledger (Strict Hard Stop)

Run `python -B "$TOOLS/dedup_comments.py" --drafts "$DRAFTS" --snapshot "$SCRATCH/snapshots" --json` (optional `--live-check` for authorized live refresh; optional `--overlap-threshold` default `0.8`). Supply `target_type`, `number`, `draft_text`, and PR `expected_head_sha`.

- **`POST` is an unsent candidate only:** Inspect standalone commit comments (not collected by `snapshot_github.py` or `--live-check`) and semantic overlap separately before retaining any draft; suppress on gaps.
- **Backlog closure pointer:** `1–2` short lines max (canonical/replacement link + exact shared behavior, or verified release + proof link). Max one pointer per canonical group and one per open target.
- **Net-new PR catch:** `<= 4` short lines max (`P`-pinned path/line link, trigger, traced consequence, narrow regression check). Max one highest-value note per eligible PR.
- **No preamble, praise, @mentions, closure demands, or templates.**
- **Default to `NO COMMENT NEEDED`** on prior coverage (human or bot), unresolved duplicate, moved head SHA, missing pagination/threads, omitted per-PR diffs, locked/closed target, or policy restriction.

```markdown
| Target ID | Checked SHA + UTC | Missing Fact | Draft (`1-2` or `<= 4` lines) or `NO COMMENT NEEDED` | Suppression Reason / Existing Permalink |
| :--- | :--- | :--- | :--- | :--- |
```
