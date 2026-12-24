# Graph-derived status and handoff

Tracking: #20

PR12 adds bounded operational views derived from canonical graph state.

## Generated views

`.icm/generated/STATUS.md` contains:

- active/blocked/stale execution;
- pending and next-actionable work;
- unresolved state;
- unsatisfied acceptance;
- protected-resource and open-PR counts.

`.icm/generated/HANDOFF.md` contains:

- current execution;
- next actionable work;
- unresolved state;
- open pull requests;
- active decisions;
- protected resources;
- unsatisfied acceptance;
- live blockers.

Lists are bounded to avoid turning handoff into another repository dump.

## Commands

```bash
python3 scripts/icm.py status
python3 scripts/icm.py handoff
python3 scripts/icm.py handoff --write
```

The generated handoff does not replace root `HANDOFF.md`. Root handoff remains part of the existing repository operating contract; the graph handoff is a deterministic machine-derived companion and future migration target.
