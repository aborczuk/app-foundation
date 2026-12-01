## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| C1 | Inconsistency | CRITICAL | `spec.md:62,73`, `plan.md:190–196`, `tasks.md:14–19` | The definition of done requires both Desktop and CLI. FR-002 conditions capture on stock plugin support, and T005 allows recording unsupported surfaces without assigning an alternate path. The [stock integration documentation](https://langfuse.com/integrations/developer-tools/codex) explains the Stop hook and CLI setup. Desktop export has no live evidence in the plan. | Add a blocking feasibility checkpoint before building the dashboard. With pinned versions and a private test project, trigger new and resumed turns on Desktop and CLI using synthetic input, shell and MCP. Record the destination, session IDs, trace IDs, model/tool observations and exact turn counts. If either client fails, verify a supported capture path for that client or keep the requirement open. |
| C2 | Coverage | CRITICAL | `tasks.md:18,29,39,44`, `.speckit/acceptance-tests/story-{1,2,3}.py`, `scripts/speckit_implement_gate.py:442–455` | All three story suites explicitly fail as placeholders. T004, T008 and T011 name integration test modules, while the final gate runs the feature-local story files. No task connects those files to the live checks. The gate can reject failures and skips, but cannot infer whether a passing assertion observes the required behavior. | Make T004, T008 and T011 own the assertions their respective story suites run. Require actual records tied to this run's IDs and successful live assertions for every hard outcome. Fail visibly on missing inputs, missing observations, zero results or an unverified target. Keep the Markdown evidence with the trace IDs as a record of the checks. |
| W1 | Underspecification | HIGH | `spec.md:42–44,65`, `plan.md:196,212`, `tasks.md:27–29` | Stock turn traces and 062 workflow evidence have no declared join key for an ordinary Speckit run. [Native dashboards](https://langfuse.com/docs/metrics/features/custom-dashboards) support JSON import and filters, but the plan has no verified operator route from the saved view to a particular slow or failed named step. | During feasibility testing, capture a run with a known slow or failed step. Record the shared identifier joining the run, step and trace, pick a native dashboard and trace navigation path, and prove the same ID, status and duration are visible after a service restart. Verify which OTel signals add coverage through this path and check totals with both enabled if they overlap. |
| S1 | Configuration and security | HIGH | `spec.md:61,68,76`, `plan.md:196,212`, `tasks.md:8–9,17–18,38–39` | Private routing is a requirement, but no task tests absent or conflicting destination settings or specifies the effective configuration matrix. The [plugin documentation](https://langfuse.com/integrations/developer-tools/codex) documents a Langfuse Cloud default and environment overrides. | Require an explicit private endpoint and verify the effective target for Desktop, CLI, the benchmark exporter and each enabled OTel exporter. Run negative checks for missing settings and conflicting overrides, proving ordinary work continues without external export. Verify that telemetry credentials stay outside captured artifacts while preserving available session content. |
| B1 | Coverage | HIGH | `spec.md:54–57,66,75`, `tasks.md:35–40` | T011 calls for a live pair, but test inputs and minimum comparison evidence are unspecified. A single run or an already persisted sample could satisfy a loose dashboard check. | Generate one real 062 control/variant pair in matched, preinstalled environments. Require two distinct current run/profile IDs, both local result bundles, profile-filtered durations from each matching bundle, and each trial's linked verifier result in the same private project. Recheck totals after a repeated export. |
| P1 | Persistence | MEDIUM | `spec.md:42,61,64`, `plan.md:212`, `tasks.md:8–9,29` | Restart is covered. Retention and who can read the captured history are unspecified, and the plan lists a backup procedure without a restore check. | State the intended retention and access policy and verify recovery of a known trace ID from backup. Reuse the same synthetic evidence used in the restart check. |

## Coverage Summary Table

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 Private and durable | Yes | T001, T002 | Negative destination checks and recovery criteria are missing. |
| FR-002 Ordinary Desktop and CLI | Yes | T003–T005 | Desktop remains a required, unproven surface. |
| FR-003 Available trace detail | Yes | T004, T005, T007 | Use a per-client source coverage matrix and verify the fields emitted by the test fixture. |
| FR-004 Saved historical dashboard | Yes | T006, T008, T009, T013 | Verify the saved view and matching real trace IDs before and after restart. |
| FR-005 Speckit correlation and OTel | Yes | T007–T009 | The correlation key and native trace navigation path are open. |
| FR-006 Harbor control and variant | Yes | T010–T013 | Require both newly generated runs and their linked scores. |
| FR-007 Resume deduplication | Yes | T004, T005, T013 | Compare exact turn IDs and counts before and after resume. |
| FR-008 Credentials, destination and fail-open | Yes | T002–T005, T010, T011, T013 | Verify positive and negative routing for every enabled exporter. |
| FR-009 Operator guidance and coverage | Yes | T002, T003, T005, T007, T009, T012, T013 | Record live coverage and label model latency and reasoning tokens separately from internal thinking time. |

## Constitution Alignment Issues

The tracked root `constitution.md` is empty. This analysis used `AGENTS.md` and the persistence, environment configuration, observability, testing, and security domain instructions. C2 covers live acceptance, W1 covers stable correlation, and S1 covers private routing and credentials. P1 covers persistence and access.

## Unmapped Tasks

None.

## Metrics

- Total Requirements: 9
- Total Tasks: 13
- Coverage %: 100% with at least one associated task
- Ambiguity Count: 4
- Duplication Count: 0
- Critical Issues Count: 2

## Next Actions

1. Refine FR-002 so both required clients remain explicit, and add a small plan feasibility checkpoint for Desktop, CLI and the saved dashboard using a private project and synthetic prompts. Record any proven limitations before relying on a collection path.
2. Update T004, T008, T011 and T013 to bind the final story suites to live acceptance evidence. Exercise the actual private dashboard after restart, a named Speckit step and the real 062 comparison. Carry the cited trace and run IDs through final acceptance.
3. Rerun `/speckit.analyze 067` after resolving the critical findings. The current analysis did not configure or run live exporters. A guarded smoke run stopped at the first deliberately failing story scaffold.
