# Songthrush

In this repo, commit your work when a part is done. Do not push.


<!-- BEGIN BEADS INTEGRATION v:1 profile:minimal hash:1105d646 -->
## Beads Issue Tracker

This project uses **bd (beads)** for issue tracking. Run `bd prime` to see full workflow context and commands.

### Quick Reference

```bash
bd ready              # Find available work
bd show <id>          # View issue details
bd update <id> --claim  # Claim work
bd close <id>         # Complete work
```

### Rules

- Use `bd` for ALL task tracking — do NOT use TodoWrite, TaskCreate, or markdown TODO lists
- Run `bd prime` for detailed command reference and session close protocol
- Use `bd remember` for persistent knowledge — do NOT use MEMORY.md files

**Architecture in one line:** issues live in a local Dolt DB; sync uses `refs/dolt/data` on your git remote; `.beads/issues.jsonl` is a passive export. See https://github.com/gastownhall/beads/blob/main/docs/core-concepts/sync-concepts.md for details and anti-patterns.

## Agent Context Profiles

The managed Beads block is task-tracking guidance, not permission to override repository, user, or orchestrator instructions.

- **Conservative (default)**: Use `bd` for task tracking. Do not run git commits, git pushes, or Dolt remote sync unless explicitly asked. At handoff, report changed files, validation, and suggested next commands.
- **Minimal**: Keep tool instruction files as pointers to `bd prime`; use the same conservative git policy unless active instructions say otherwise.
- **Team-maintainer**: Only when the repository explicitly opts in, agents may close beads, run quality gates, commit, and push as part of session close. A current "do not commit" or "do not push" instruction still wins.

## Session Completion

This protocol applies when ending a Beads implementation workflow. It is subordinate to explicit user, repository, and orchestrator instructions.

1. **File issues for remaining work** - Create beads for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **Handle git/sync by active profile**:
   ```bash
   # Conservative/minimal/default: report status and proposed commands; wait for approval.
   git status

   # Team-maintainer opt-in only, unless current instructions forbid it:
   git pull --rebase
   git push
   git status
   ```
5. **Hand off** - Summarize changes, validation, issue status, and any blocked sync/commit/push step

**Critical rules:**
- Explicit user or orchestrator instructions override this Beads block.
- Do not commit or push without clear authority from the active profile or the current user request.
- If a required sync or push is blocked, stop and report the exact command and error.
<!-- END BEADS INTEGRATION -->

<!-- BEGIN SPEX -->
## spex

This repo uses spex on top of Beads.

- A spec is a file `specs/NNN-name.md`. Each spec is one Beads epic. Every ticket of the
  spec has `spec_id` set to the file path: `bd list --spec specs/NNN` lists them.
- The spec file says what must be true, and why. The tickets say what is left to do.
- To change what a spec says: change the spec file first (What, Acceptance, and a dated
  line under Changes), then the tickets.
- The person's own words stay word for word, under "Your words". Never edit them.
- Build tickets only through `/spex:build`, which the person types. It commits once for
  each ticket: typing it is the request to commit, also where the Beads block above says
  "do not commit unless asked". It pushes only after the person's ok.
- While a build is not finished, `specs/CHANGES.md` lists what it made differently from
  the plan, one line each. Read it before you build or plan. When nothing is left to
  build, `/spex:build` moves the lines into the specs and deletes the file.
- Work found outside a spec's Acceptance gets the label `later` and is deferred. It waits
  for the person: `bd list --status deferred -l later`.
- Tests and runs never use real keys or real accounts of outside services.
- The board: `b9s`, or `b9s web`.
<!-- END SPEX -->
