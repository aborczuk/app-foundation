# Estimates: Benchmark Execution and Analytics

Fibonacci estimates count coherent implementation seams, not elapsed time. Each row includes its integration surface; estimates are provisional until T001 verifies external capabilities. The initially combined workflow-instrumentation concerns were separated into T011, T015, and T016 before this settled pass.

| Task | Points | Seam boundary | Integration surface |
|---|---:|---|---|
| T001 | 5 | Capability inventory and dependency pin | Installed Harbor, Codex, dataset, telemetry |
| T002 | 3 | Identity and bundle models | Profiles, runner, collector |
| T003 | 3 | Profile validation | Models, Harbor adapter |
| T004 | 5 | Harbor adapter | Profiles, pinned Harbor |
| T005 | 5 | Runner and task isolation | Harbor adapter, result collector |
| T006 | 3 | Outcome and local bundle persistence | Harbor results, filesystem |
| T007 | 3 | Operator invocation and example profiles | Runner, profile loader |
| T008 | 5 | Live Docker and Harbor verification | Actual Harbor, Docker and dataset |
| T009 | 5 | OTel root and process propagation | Runner and child processes |
| T010 | 3 | Pipeline phase events | Driver, telemetry API |
| T011 | 3 | Edit workflow command events | Edit runner, telemetry API |
| T012 | 5 | Tool event adapter | Supported tool interfaces, telemetry API |
| T013 | 5 | Usage parsing and attribution | Codex source, result contract |
| T014 | 3 | Bundle summary join | Usage, events, local results |
| T015 | 3 | Edit hook events | Hook, telemetry API |
| T016 | 3 | Behavioral QA events | QA runner, telemetry API |
| T017 | 5 | Live trace verification | Docker, Harbor and telemetry |
| T018 | 5 | Langfuse export and outcome link | OTel and deployed Langfuse |
| T019 | 3 | Export failure isolation | Runner, local results, exporter |
| T020 | 5 | Live Langfuse verification | Actual Langfuse, traces and scores |
| T021 | 3 | Operator documentation | Verified runtime and service behavior |

**Phase totals**: foundation 11; execution 21; instrumentation 35; Langfuse and guide 16. **Total Points**: 83.

No current task scores 8 or 13. Warnings: external APIs, third-party telemetry access, pricing availability, and live service credentials are unverified; task estimates and feasibility must be revisited if T001 exposes additional independent seams.
