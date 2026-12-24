# ICM Graph Compiler v1 Red-Team Matrix

Tracking: #25
Branch: `test/icm-red-team-hardening`
Scope: compiler/template repository only
External repositories: read-only certification evidence only

## Purpose

This gate attempts to break the v1 compiler before release. A failure is considered useful evidence, not something to hide with a weaker assertion.

## Problems found during certification

| Finding | Risk | Repair |
| --- | --- | --- |
| Generated handoff omitted actor nodes | Human/approval ownership could disappear from bounded context | Include all actor nodes under `Responsible actors` in graph handoff |
| Audit proposal could outlive changed repository inputs | `icm init` could promote stale interpreted state | Add versioned audit-input manifest/fingerprint and reject stale/legacy proposals |
| Partial `.icm/graph/` store could load as an incomplete graph | Interrupted writes could be mistaken for valid empty state | Reject stores where only a subset of nodes/edges/version files exists |
| Auditor only scanned root `decisions/` | Repositories using `docs/decisions/` would lose ADR context | Discover both root and docs decision directories |
| Workflow paths could escape the repository during audit | Malicious/malformed workflow state could expose external file metadata/content | Resolve and enforce repository-relative paths; unsafe paths become blocking unresolved state |
| PCAS canon disagreed about P3 entry state | Compiler could silently choose a convenient source | Preserve contradiction as a blocking unresolved node; do not modify PCAS |

## Adversarial / failure matrix

| Failure class | Expected v1 behavior | Regression coverage |
| --- | --- | --- |
| malformed JSONL | FAIL with file/line diagnostic | `test_icm_graph_store.py::test_malformed_jsonl_fails_with_line_number` |
| merge-conflict marker in graph store | FAIL as invalid JSON | `test_icm_graph_store.py::test_merge_conflict_marker_in_store_fails_closed` |
| partial graph store | FAIL as incomplete store | `test_icm_graph_store.py::test_partial_store_fails_closed` |
| unsupported/downgraded graph schema | FAIL closed | `test_icm_graph_store.py::test_unsupported_schema_version_fails_closed` |
| duplicate node ID | FAIL closed | `test_icm_graph_store.py::test_duplicate_node_ids_fail_closed` |
| duplicate edge ID | FAIL closed | `test_icm_graph_store.py::test_duplicate_edge_ids_fail_closed` |
| dangling edge | FAIL structural validation | `test_icm_graph_validate.py::test_dangling_edge_fails` |
| illegal edge endpoint pair | FAIL structural validation | `test_icm_graph_validate.py::test_illegal_endpoint_pair_fails` |
| execution cycle | FAIL structural validation | `test_icm_graph_validate.py::test_execution_cycle_fails` |
| containment cycle | FAIL structural validation | `test_icm_graph_validate.py::test_contains_cycle_fails` |
| orphan execution node | FAIL structural validation | `test_icm_graph_validate.py::test_orphan_execution_fails_but_project_root_may_stand_alone` |
| invalid lifecycle status | FAIL lifecycle validation | `test_icm_lifecycle.py::test_invalid_execution_status_fails` |
| active work before prerequisite completion | FAIL lifecycle validation | `test_icm_lifecycle.py::test_active_task_requires_terminal_prerequisite` |
| terminal parent with open child | FAIL lifecycle validation | `test_icm_lifecycle.py::test_terminal_workflow_cannot_contain_active_stage` |
| claimed completion without required evidence | FAIL lifecycle validation | `test_icm_lifecycle.py::test_terminal_task_requires_evidence_for_required_acceptance` |
| blocking unresolved canon | remains explicit; repository validation fails promotion | PCAS certification + `_unresolved_diagnostics` |
| generated projection tampering | FAIL projection drift | `test_icm_validate.py::test_projection_drift_fails` |
| invalid graph projection | refuse to render | `test_icm_graph_render.py::test_invalid_graph_refuses_projection` |
| repeated init | no-op | `test_icm_init.py::test_second_identical_init_is_noop` |
| different existing canonical graph | FAIL conflict; no overwrite | `test_icm_init.py::test_existing_different_graph_fails_closed` |
| stale audit proposal after source change | FAIL; require re-audit | `test_icm_init.py::test_stale_written_audit_proposal_is_rejected` |
| legacy proposal without audit contract | FAIL; require re-audit | `test_icm_init.py::test_proposal_without_current_audit_contract_is_rejected` |
| protected deny path changed | FAIL | `test_icm_protected.py::test_deny_exact_path_fails` |
| protected prefix escape/lookalike | do not false-match sibling prefix | `test_icm_protected.py::test_prefix_match_respects_path_boundary` |
| approval-required protected change | FAIL without exact resource approval | `test_icm_protected.py::test_approval_required_fails_without_explicit_node_approval` |
| path traversal in changed path | FAIL before matching | `test_icm_protected.py::test_path_traversal_is_rejected` |
| unknown protection policy | FAIL closed | `test_icm_protected.py::test_unknown_policy_fails_closed` |
| responsibility omitted from handoff | actor must appear | `test_icm_cert_pcas.py::test_status_and_handoff_surface_unresolved_canon_conflict` |
| source ADRs under docs/decisions | discover and graph them | `test_icm_audit.py::test_nested_docs_decisions_are_discovered` |
| changed audit control input | fingerprint must change | `test_icm_audit.py::test_audit_fingerprint_changes_when_control_input_changes` |
| workflow path escape | do not read outside repository; record blocking unresolved state | `test_icm_audit.py::test_unsafe_context_path_becomes_blocking_unresolved_without_escape_read` |

## Certification shapes

The same generic compiler code is exercised against:

1. KPDC school rebuild: isolated app + protected production siblings + approval-gated shared packages.
2. Authority Engine: greenfield staged architecture + intentionally blocked future stages + immutable methodology provenance.
3. PCAS: production deterministic-agent system + evidence-backed phase completion + human gate + contradictory current canon.

No production code path contains repository-name conditionals for any of these projects.

## Release blockers

PR18 must not promote the integration branch if any of the following remain:

- a named failure above lacks a deterministic regression;
- any certification fixture requires project-specific compiler branching;
- canonical graph corruption can be interpreted as empty/default state;
- stale audit state can be promoted;
- a deny protected resource can be bypassed through approval;
- a terminal execution claim can bypass required evidence;
- generated structural projections can drift without validation failure;
- the final integration-to-main PR self-test is not green.

## Known v1 boundaries, not release defects

- v1 uses Git-backed JSON/JSONL, not a graph database.
- `icm audit` is conservative and does not attempt full AST/code-intelligence extraction.
- external tools such as Graphify may later feed optional observed/derived graph facts but are not authority.
- root authored `HANDOFF.md` remains separate from generated `.icm/generated/HANDOFF.md` in v1.
- cross-repository global graph queries are deferred.
