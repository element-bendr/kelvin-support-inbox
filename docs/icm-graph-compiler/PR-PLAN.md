# ICM Graph Compiler PR Train

Status: ACTIVE PLAN
Integration branch: `feat/icm-graph-compiler`
Promotion target: `main`

Each numbered item is tracked as a GitHub issue and should normally map to one bounded PR. PRs merge into the integration branch. Main receives only the certified integration result.

## Gate A — architecture and graph foundation

- [x] #9 PR01 — freeze graph-native compiler architecture
- [x] #10 PR02 — define graph schema and invariants
- [x] #11 PR03 — implement Git-backed graph store
- [x] #12 PR04 — implement graph structural validator

Gate A exit: graph authority, schema, storage, and structural validation are deterministic and documented.

## Gate B — compiler surface

- [x] #13 PR05 — add human-readable projections
- [x] #14 PR06 — build CLI foundation
- [x] #15 PR07 — implement `icm audit`
- [x] #16 PR08 — implement `icm init`
- [x] #17 PR09 — implement `icm validate`

Gate B exit: `audit -> init -> validate` works end-to-end against controlled fixtures.

## Gate C — production enforcement

- [x] #18 PR10 — enforce protected state
- [x] #19 PR11 — add execution DAG and lifecycle
- [x] #20 PR12 — add graph-derived handoff and status
- [x] #21 PR13 — integrate reusable CI enforcement

Gate C exit: protected state, lifecycle, handoff, and CI work as one fail-closed system.

## Gate D — real repository certification

- [x] #22 PR14 — certify against KPDC school fixture
- [x] #23 PR15 — certify against Authority Engine fixture
- [x] #24 PR16 — certify against PCAS fixture
- [x] #25 PR17 — red-team and harden v1
- [ ] #26 PR18 — release ICM graph compiler v1

Gate D exit: three materially different project shapes pass without project-specific compiler hacks, named failure modes have regressions, and release evidence is complete.

## PR shape

Every implementation PR records:

1. objective;
2. scope;
3. non-goals;
4. files changed / ownership;
5. protected areas;
6. implementation summary;
7. tests;
8. evidence;
9. risks;
10. rollback;
11. acceptance criteria;
12. handoff.

## Parallel work

Parallel work is allowed only after shared contracts land and write ownership does not overlap.

Safe planned concurrency:

```text
PR01
  |
PR02
  |
+--> PR03
+--> PR04 (after required PR03 interfaces exist)
      |
      +--> PR05
      +--> PR06
             |
          PR07 -> PR08 -> PR09
                        /   |   \
                     PR10 PR11 PR12
                        \   |   /
                          PR13
                       /   |   \
                    PR14 PR15 PR16
                       \   |   /
                         PR17
                           |
                         PR18
```

## Promotion rule

No partial compiler feature is promoted directly to `main`. The integration branch is promoted only after Gate D evidence is complete.
