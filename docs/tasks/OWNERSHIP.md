# Open branches and the files they own

One row per open branch. The agent that starts a task adds its row; the agent that finishes it (or the coordinator after the merge) removes it. No two rows may list the same file. See `AGENTS.md` Section 10 rule 13 and `docs/agent_handoff.md` Section 8.

| Branch | Client | Task file | Files owned |
|---|---|---|---|
| `codex/k-scope-fix` | Codex (coordinator: Claude Code) | `docs/tasks/k-scope-fix.md` | `src/financial/resolution.py`, `src/financial/program/verifier.py`, `src/financial/program/planner.py`, `src/financial/program/grounding.py`, tests for these, `docs/tasks/k-scope.md`, `docs/tasks/k-scope-fix.md`, `data/manifests/question_coverage.csv`, `data/manifests/silver_v2_quality.json` |
