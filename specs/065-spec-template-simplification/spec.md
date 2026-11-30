# Feature Specification: [FEATURE NAME]

**Feature Branch**: `[###-feature-name]`
**Created**: [DATE]
**Status**: Draft
**Input**: User description: "# Spec: Template Simplification and Gate Consolidation\n\n## Objective\n\nReduce agent context consumption, artifact duplication and workflow complexity by consolidating templates and removing obsolete validation logic without weakening substantive quality requirements.\n\n## Functional Requirements\n\n### FR-001 \u2014 Spec simplification\n\nReduce spec-template.md to:\n\n- Purpose and Context\n- Functional Requirements\n- Acceptance Criteria\n- Constraints and Dependencies\n- Definition of Done\n- Open Questions (conditional)\n\nIncorporate inputs, outputs, preconditions and edge cases into relevant functional requirements. Make flowcharts conditional on complexity. Reference requirement IDs rather than restating requirements.\n\n### FR-002 \u2014 Plan simplification\n\n- Consolidate internal discovery and internal research.\n- Consolidate architecture strategy and expanded design notes.\n- Retain conditional external research and architecture diagrams.\n- Preserve triage, strategy selection, constitution domain selection, risk assessment and actionable design slices.\n- Eliminate summaries that repeat existing plan content.\n\n### FR-003 \u2014 Task and estimation simplification\n\n- Retain task IDs, actions, file paths, dependencies, ownership and acceptance criteria.\n- Reference upstream requirements and design slices instead of reproducing them.\n- Limit estimation artifacts to estimates, seam boundaries and breakdown decisions.\n- Preserve the existing estimate/breakdown stabilization loop.\n\n### FR-004 \u2014 Analysis simplification\n\n- Report findings, severity, affected requirement IDs and required remediation.\n- Eliminate summaries of existing artifacts.\n- Preserve cross-artifact consistency and constitution validation.\n\n### FR-005 \u2014 Gate consolidation\n\n- Inventory all active validators and their callers.\n- Remove obsolete gates, including speckit_plan_gate.py if confirmed unused.\n- Consolidate overlapping validation logic.\n- Align remaining gates with the simplified templates.\n- Preserve substantive validation and human approval requirements.\n\n### FR-006 \u2014 Single source of truth\n\nEach information category must have one authoritative location:\n\n- Spec: required behavior.\n- Plan: technical approach.\n- Tasks: execution units.\n- Estimates: effort.\n- Analysis: findings.\n- Command manifest: workflow rules.\n\nUpdate command instructions, downstream parsers, manifest references, governance documentation and tests accordingly.\n\n### FR-007 \u2014 Benchmark compatibility\n\nEnsure template changes can be evaluated through spec 062 for artifact size, token consumption, execution duration and final task correctness.\n\n## Acceptance Criteria\n\n- No mandatory section requires restating information already captured in another section or upstream artifact.\n- No active gate references removed template sections.\n- No obsolete validators or references remain.\n- All active workflow phases execute successfully using the simplified templates.\n- Existing substantive quality checks remain operational.\n- Small and complex features receive proportionate documentation.\n- Artifact size and token consumption can be compared against the previous configuration.\n\n## Constraints\n\n- Do not introduce new templates, frameworks or intermediate artifacts.\n- Do not weaken technical validation, QA, security or acceptance requirements.\n- Maintain compatibility with existing feature artifacts where required.\n- Complete this work before migrating workflow state to ClickUp."

## One-Line Purpose *(mandatory)*

<!--
  REQUIRED: Exactly one sentence. Subject = actor. Verb = behavior. Object = outcome.
  No implementation language. If it requires a second sentence, it is not done yet.
-->

[Single sentence: who does what to achieve what outcome]

## Consumer & Context *(mandatory)*

<!--
  REQUIRED: Exactly one sentence identifying who or what receives the output and in what
  environment (browser session, API client, batch job, pipeline stage, etc.).
  This drives architecture decisions without prescribing them.
-->

[Single sentence: who/what consumes this and in what context]

## User Scenarios & Testing *(mandatory)*

<!--
  IMPORTANT: User stories should be PRIORITIZED as user journeys ordered by importance.
  Each user story/journey must be INDEPENDENTLY TESTABLE - meaning if you implement just ONE of them,
  you should still have a viable MVP (Minimum Viable Product) that delivers value.
  
  Assign priorities (P1, P2, P3, etc.) to each story, where P1 is the most critical.
  Think of each story as a standalone slice of functionality that can be:
  - Developed independently
  - Tested independently
  - Deployed independently
  - Demonstrated to users independently
-->

### User Story 1 - [Brief Title] (Priority: P1)

[Describe this user journey in plain language]

**Why this priority**: [Explain the value and why it has this priority level]

**Independent Test**: [Describe how this can be tested independently - e.g., "Can be fully tested by [specific action] and delivers [specific value]"]

**Acceptance Scenarios**:

1. **Given** [initial state], **When** [action], **Then** [expected outcome]

---

### User Story 2 - [Brief Title] (Priority: P2)

[Describe this user journey in plain language]

**Why this priority**: [Explain the value and why it has this priority level]

**Independent Test**: [Describe how this can be tested independently]

**Acceptance Scenarios**:

1. **Given** [initial state], **When** [action], **Then** [expected outcome]

---

### User Story 3 - [Brief Title] (Priority: P3)

[Describe this user journey in plain language]

**Why this priority**: [Explain the value and why it has this priority level]

**Independent Test**: [Describe how this can be tested independently]

**Acceptance Scenarios**:

1. **Given** [initial state], **When** [action], **Then** [expected outcome]

---

[Add more user stories as needed, each with an assigned priority]

### Edge Cases

<!--
  ACTION REQUIRED: The content in this section represents placeholders.
  Fill them out with the right edge cases.
-->

- What happens when [boundary condition]?
- How does system handle [error scenario]?

## Flowchart *(mandatory)*

<!--
  REQUIRED: Generate a Mermaid flowchart covering the happy path and every decision branch.
  Rules:
  - Every branch must correspond to at least one acceptance scenario above
  - Every acceptance scenario must appear as at least one branch
  - No orphaned branches (branches with no corresponding acceptance scenario)
  - Use flowchart TD (top-down) direction
-->

```mermaid
flowchart TD
    [START] --> [first step]
    [first step] --> [decision or outcome]
```

## Data & State Preconditions *(mandatory)*

<!--
  REQUIRED: What data must exist and in what state before this feature can execute.
  Cover: required upstream records, session/auth state, consistency constraints.
  Do NOT describe how data is stored or retrieved — only what must be true.
-->

- [Required upstream record or auth state]
- [Consistency constraint that must hold]

## Inputs & Outputs *(mandatory)*

<!--
  REQUIRED: Two-row table only. Set Format to "Caller-defined" — do not specify
  field names, types, or transport layer. That is for the technical plan.
-->

| Direction | Description | Format |
| :-- | :-- | :-- |
| Input | [what goes in] | Caller-defined |
| Output | [what comes out] | Caller-defined |

## Constraints & Non-Goals *(mandatory)*

<!--
  REQUIRED: Up to three sub-sections.
  Must NOT = hard behavioral limits the implementation cannot violate.
  Adopted dependencies = external tools/packages that deliver part of the feature's capability.
    These are IN SCOPE — they require integration work (install, configure, verify, test, document).
    Do NOT list adopted dependencies under "Out of scope" — that erases them from tasks and testing.
  Out of scope = things this feature genuinely does NOT do, even via external tools.
-->

**Must NOT**:
- [Hard limit, e.g., "Must NOT expose raw error stack traces to the consumer"]
- [Hard limit, e.g., "Must NOT block the calling thread during processing"]

**Adopted dependencies** *(include if feature uses external tools/packages to deliver capability)*:
- [External tool, e.g., "CodeGraphContext — provides graph-based code intelligence (search, callers, hierarchy). Requires: install, index build, MCP registration, verification."]

**Out of scope** *(things this feature genuinely does not do, even via external tools)*:
- [True exclusion, e.g., "Multi-repository support"]
- [True exclusion, e.g., "Cloud-hosted deployment"]

## Requirements *(mandatory)*

<!--
  ACTION REQUIRED: The content in this section represents placeholders.
  Fill them out with the right functional requirements.
-->

### Functional Requirements

- **FR-001**: System MUST [specific capability, e.g., "allow users to create accounts"]
- **FR-002**: System MUST [specific capability, e.g., "validate email addresses"]
- **FR-003**: Users MUST be able to [key interaction, e.g., "reset their password"]
- **FR-004**: System MUST [data requirement, e.g., "persist user preferences"]
- **FR-005**: System MUST [behavior, e.g., "log all security events"]

*Example of marking unclear requirements:*

- **FR-006**: System MUST authenticate users via [NEEDS CLARIFICATION: auth method not specified - email/password, SSO, OAuth?]
- **FR-007**: System MUST retain user data for [NEEDS CLARIFICATION: retention period not specified]

### Key Entities *(include if feature involves data)*

- **[Entity 1]**: [What it represents, key attributes without implementation]
- **[Entity 2]**: [What it represents, relationships to other entities]

## Success Criteria *(mandatory)*

<!--
  ACTION REQUIRED: Define measurable success criteria.
  These must be technology-agnostic and measurable.
-->

### Measurable Outcomes

- **SC-001**: [Measurable metric, e.g., "Users can complete account creation in under 2 minutes"]
- **SC-002**: [Measurable metric, e.g., "System handles 1000 concurrent users without degradation"]
- **SC-003**: [User satisfaction metric, e.g., "90% of users successfully complete primary task on first attempt"]
- **SC-004**: [Business metric, e.g., "Reduce support tickets related to [X] by 50%"]

## Definition of Done *(mandatory)*

<!--
  REQUIRED: Exactly one sentence. Describes the observable product-level state
  that means this is shipped in production — not just "ACs pass."
  Must reference production environment. Must reference any latency or quality
  threshold stated in the acceptance scenarios if one exists.
-->


[Single sentence: observable state in production that means this feature is shipped]

## Open Questions *(include if any unresolved decisions exist)*

<!--
  List unresolved decisions that would materially change the ACs if assumed wrong.
  Format: OQ-N: [Question] Stakes: [what goes wrong if assumed incorrectly]
  Do NOT answer OQs here — surface only.
-->

- **OQ-1**: [Question] Stakes: [consequence of wrong assumption]
