# Security Policy

## Scope
This repository contains Markdown prompts, documentation, and Claude Code slash-command templates. It ships no runtime binaries, package dependencies, or automated GitHub posting scripts.

## Defensive-Only Guarantee
All prompts in this repository are strictly **read-only and defensive**:
- They forbid executing untrusted repository code, git hooks, or lifecycle scripts during audits.
- They forbid live target probing, active DAST, credential verification, and weaponized exploit payloads.
- They require a mandatory human approval stop before any GitHub write, push, or security disclosure.

## Reporting a Security or Safety Issue
If you find a prompt-injection bypass, unsafe command pattern, accidental secret leak, or safety-gate loophole in these prompts:
- **Do not** open a public issue with a working exploit against contributor harnesses.
- Report it privately via GitHub Security Advisories (`Security` -> `Report a vulnerability`) on this repository.
- Include the exact file and line range, the unsafe behavior, and the smallest defensive wording fix.
