# Feature Specification: Speckit Story Closeout

**Feature Branch**: `066-speckit-story-closeout`
**Created**: 2026-11-30
**Status**: Draft

## One-Line Purpose

Feature owners run Speckit through implementation with story-level review and verified acceptance.

## Consumer & Context

Repository maintainers receive resumable implementation progress and acceptance evidence through Speckit.

## User Scenarios & Testing

### User Story 1 - Start and resume implementation (Priority: P1)

**Independent Test**: Dispatch from tasking, complete artifact analysis, and verify that the driver hands implementation to the current command agent.

1. Given tasking is complete, when the pipeline advances, then it requests analysis before implementation.
2. Given analysis finds critical issues, when the operator advances the pipeline, then implementation waits for a passing analysis.
3. Given analysis passes, when `speckit.run` advances, then the current agent receives `/speckit.implement` and uses the registered task queue to start or resume work.

### User Story 2 - Review and sync a complete story (Priority: P1)

**Independent Test**: Implement two dependent tasks in one story and count independent QA and sync calls.

1. Given multiple tasks in a story, when all changes are ready, then QA reviews the combined changes and the approved story syncs once.
2. Given a failed review or failed sync, when the operator retries, then successful closeouts are preserved.
3. Given tasks in different stories, when a task depends on earlier work, then that dependency must be closed before coding begins.

### User Story 3 - Enforce final acceptance (Priority: P1)

**Independent Test**: Close all tasks with a failing acceptance check for the last story, then correct it and retry.

1. Given all tasks are closed, when any required story check fails or is missing, then implementation stays open and reports evidence.
2. Given all required checks pass, when final closeout runs, then Speckit records implementation completion once.
3. Given the task queue is already closed, when the operator corrects acceptance and retries, then Speckit runs closeout without starting a coding session.

## Flowchart

```mermaid
flowchart TD
    Tasks[Tasking complete] --> Analysis{Analysis passes}
    Analysis -->|No| Findings[Resolve findings]
    Findings --> Analysis
    Analysis -->|Yes| Story[Implement story tasks]
    Story --> QA{Story QA passes}
    QA -->|No| Story
    QA -->|Yes| Sync{Story sync succeeds}
    Sync -->|No| Sync
    Sync -->|Yes| Pending{More tasks}
    Pending -->|Yes| Story
    Pending -->|No| Acceptance{All acceptance checks pass}
    Acceptance -->|No| Repair[Repair acceptance and retry]
    Repair --> Acceptance
    Acceptance -->|Yes| Complete[Record implementation completion]
```

## Data & State Preconditions

- The feature has completed tasking and has registered tasks.
- Implementation runs on the selected feature branch.

## Inputs & Outputs

| Direction | Description | Format |
| :-- | :-- | :-- |
| Input | Feature, task queue, story acceptance contracts, and saved progress | Caller-defined |
| Output | Next action, story review and sync results, and final acceptance evidence | Caller-defined |

## Constraints & Non-Goals

- Retain task records and dependency checks, independent QA, and the workspace sandbox.
- Tasks without a story retain their own closeout boundary.

## Requirements

### Functional Requirements

- **FR-001**: The workflow manifest MUST route implementation to the command agent, which starts or resumes work through the registered task queue.
- **FR-002**: Speckit MUST run cross-artifact analysis after tasking and block implementation on critical findings.
- **FR-003**: Speckit MUST review and sync each story as a unit and preserve individual task evidence.
- **FR-004**: Speckit MUST run all required story acceptance checks before recording implementation completion.
- **FR-005**: Speckit MUST report missing or failing checks and permit retries after the task queue closes.
- **FR-006**: Speckit MUST record successful completion once.

## Success Criteria

- **SC-001**: Critical findings block implementation, and a passing analysis yields a direct implementation handoff to the current agent.
- **SC-002**: A two-task story records one independent QA review and one sync.
- **SC-003**: A failing last-story check blocks completion, and a successful retry records exactly one completion event.

## Definition of Done

The repository's Speckit workflow reviews each story once and records implementation completion only after all required acceptance checks pass.
