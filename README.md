# Round 6, frozen: what git does not hold in the worktrees

Each `<tool>.tgz` is a copy of the files that git ignores, or that were not committed, in
`.worktrees/<tool>` at the end of round 6, without the folders that an install or a test run makes
again. `<tool>.txt` lists its paths. The code of each result is the tag `r6-<tool>`.

| Tool | In the copy |
|:--|:--|
| spex-lean, spex | `.beads/embeddeddolt/` and `.beads/backup/`: the Beads database with the tickets. For spex-lean also `CLAUDE.md` with the spex block, which round 6 never committed |
| speckit | `.specify/feature.json` |
| superpowers | `.superpowers/` |
| bmad | `_bmad/custom/*.user.toml`, `_bmad/render/`, `data/` |
| every tool | `.claude/settings.local.json` |

The tickets are not committed on the branch of the tool. Beads keeps its database out of git on
purpose (`.beads/.gitignore`), a tracked database changes with every `bd` call, and the branch
stays at the commit that Code Judge scored.

To take one worktree back to round 6 (it throws away what came after):

    git -C .worktrees/<tool> checkout whole/<tool>
    git -C .worktrees/<tool> reset --hard r6-<tool>
    rm -rf .worktrees/<tool>/.beads/embeddeddolt .worktrees/<tool>/.beads/backup    # spex and spex-lean only
    git show r6-state:<tool>.tgz | tar -xz -C .worktrees/<tool>
