# Open branches and the files they own

One row per open branch. The agent that starts a task adds its row; the agent that finishes it (or the coordinator after the merge) removes it. No two rows may list the same file. See `AGENTS.md` Section 10 rule 13 and `docs/agent_handoff.md` Section 8.

| Branch | Client | Task file | Files owned |
|---|---|---|---|
| `p5-tools` | Claude Code | `docs/tasks/p5-tools.md` | `scripts/compute_holdout_answers.py`, `scripts/evaluate_holdout.py`, `tests/holdout_fakes.py`, `tests/test_compute_holdout_answers.py`, `tests/test_evaluate_holdout.py`, `docs/holdout_v1_labels.md`, `docs/holdout_v1_seal.md` |
