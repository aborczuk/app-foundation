## Specification Analysis Report

| ID | Finding from first pass | Reanalysis |
|----|-------------------------|------------|
| C1 | Both clients required, Desktop capture conditional | FR-002 now requires live capture from both clients. T003 must prove a supported path for each on a private project with versioned evidence before dashboard work. Runtime feasibility is pending. |
| C2 | Story suites absent from task ownership | T004, T008 and T011 explicitly replace the three feature-local suites consumed by the gate. T013 requires all three live passes and preserves current evidence for closeout to verify. The existing files remain failing placeholders until implementation replaces them. |
| W1 | Speckit step to trace correlation underspecified | FR-005 and T006 require proving a run identifier linking the named step and trace before provisioning the saved dashboard. T007 compares the same workflow's OTel signals. T008 proves real UI navigation and checks the same saved dashboard and trace after restart. |
| S1 | Private routing precedence untested | FR-008 and T004, T007 and T010 require effective private routing and negative tests for absent or conflicting settings. T004 checks the unavailable destination and continuity of Codex work. |
| B1 | Benchmark evidence underspecified | T011 requires a fresh 062 comparison with two distinct profile traces under one comparison run, both local bundles, measured timings and linked verifier results. It checks filters and count stability after re-export. |
| P1 | Retention, access and restore unspecified | T002 requires documenting retention and access and proving a synthetic trace survives restart and restore. |

## Coverage Summary Table

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 Private and durable | Yes | T001, T002 | Verify restart and restore in the private project. |
| FR-002 Ordinary Desktop and CLI | Yes | T003–T005 | Both clients are required before dashboard work. |
| FR-003 Available trace detail | Yes | T004, T005, T007 | Assert available fields against the per-client source matrix. |
| FR-004 Saved historical dashboard | Yes | T006, T008, T009, T013 | Verify the saved view and matching live trace IDs before and after restart. |
| FR-005 Speckit correlation and OTel | Yes | T006–T009 | Prove correlation and navigation, compare distinct signals and counts. |
| FR-006 Harbor control and variant | Yes | T010–T013 | Require a fresh comparison and both linked profile scores. |
| FR-007 Resume deduplication | Yes | T003–T005, T013 | Compare exact turn IDs and counts before and after resume. |
| FR-008 Credentials, destination and fail-open | Yes | T002–T005, T007, T010, T013 | Verify positive and negative routing for every enabled exporter. |
| FR-009 Operator guidance and coverage | Yes | T002, T003, T005, T007, T009, T012, T013 | Document live coverage, trace navigation and timing boundaries. |

## Constitution Alignment Issues

The tracked root `constitution.md` is empty. The applicable instructions in `AGENTS.md` and the persistence, environment configuration, observability, testing, and security domains informed this review.

## Unmapped Tasks

None.

## Metrics

- Total Requirements: 9
- Total Tasks: 13
- Coverage %: 100% with at least one associated task
- Ambiguity Count: 0
- Duplication Count: 0
- Critical Issues Count: 0

## Next Actions

1. 067 can proceed to the private setup and capture readiness checkpoint. No private Langfuse container was running locally during this review. Desktop and CLI capture, Speckit step correlation and dashboard navigation still require live verification.
2. Run the checkpoint before dashboard work. If either client misses the required observations and no supported path is verified, return to planning.
3. Complete acceptance only when the three feature-local suites pass against current private project data. Keep T013 and final closeout blocked while any story lacks live evidence.
