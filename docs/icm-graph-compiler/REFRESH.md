# Safe graph refresh

Tracking: #71
Parent: #63

`icm refresh` updates an already initialized compiler-owned graph after repository source canon changes.

## Safety contract

Refresh is dry-run by default:

```bash
python3 scripts/icm.py refresh
```

Mutation requires:

```bash
python3 scripts/icm.py refresh --write
```

Refresh requires an existing `.icm/state/source.json` receipt and an initialized canonical graph.

It will write only when:

1. the current graph matches the graph fingerprint recorded by the compiler; or
2. the current graph already matches the fresh audit candidate, which is treated as recovery from an interrupted prior refresh.

Any other graph mismatch is an untracked mutation and refresh refuses to overwrite it.

## Write sequence

1. perform a fresh repository audit;
2. validate/render the candidate graph;
3. recheck canonical graph state for races;
4. stage a complete replacement graph;
5. swap the canonical graph with rollback protection;
6. regenerate projections;
7. update the source freshness receipt.

If interruption happens after graph promotion but before projections/receipt finish, the next refresh can enter recovery mode only if the promoted graph exactly matches a fresh audit.

## Boundaries

- `icm init` remains creation/receipt-repair, not graph evolution.
- manual graph edits are never silently discarded.
- graph replacement does not bypass structural/lifecycle validation.
- unresolved source canon remains explicit and may cause subsequent repository validation to fail closed.
