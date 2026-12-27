# Contributing

This repository practices what it preaches: maintainer review capacity is scarcer than tokens.

## What We Welcome
- **Bug fixes in prompts or slash commands:** broken placeholders, conflicting gates, missing safety checks, or harness-adapter drift (Claude Code, Codex, T3 Code, Antigravity, Cursor, OpenCode).
- **Verified false-positive patterns:** concrete additions to Prompt 5's False-Positive Check Table backed by real-world examples (with private/sensitive target details scrubbed).
- **Docs accuracy fixes:** broken links, outdated CLI flags, or clearer examples.

## What We Will Close
- Unsolicited prompt bloat that adds long generic checklists without strengthening verification or reducing false positives.
- Offensive exploitation instructions, live target probing recipes, or automated GitHub comment/PR posting scripts.
- AI-generated PRs that were not read and tested by a human contributor.

## Rules for Pull Requests
1. **One problem per PR:** Keep diffs small and focused.
2. **Preserve safety invariants:** Never weaken the read-only GitHub lock, prompt-injection firewall, secret redaction rules, or mandatory hard-stop gates.
3. **Keep `ALL-IN-ONE-PACK.md` and `prompts/*.md` aligned:** If you update a prompt file, keep the single-file pack consistent (or state clearly in the PR body).
4. **Be honest about AI assistance:** State which model(s) and harness helped author or review the PR, and what you personally verified.
5. **No spam:** Check open issues and PRs before opening a new one. Commenting on an existing issue or PR is preferred over opening a duplicate.
