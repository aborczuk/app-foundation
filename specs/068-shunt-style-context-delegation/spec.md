# Feature Specification: Shunt-Style Context Delegation

**Feature Branch**: `068-shunt-style-context-delegation`
**Created**: 2026-12-03
**Status**: Draft
**Input**: Reproduce the behavior described in Spotify Engineering's September 3, 2026 article and the upstream Shunt plugin, rather than imposing smaller read windows or mandatory semantic search.

## One-Line Purpose *(mandatory)*

A coding agent preserves primary-model context by delegating bulk comprehension and routine generation while keeping direct, targeted source access available.

## Consumer & Context *(mandatory)*

App Foundation agents in Codex and Claude Code use their normal tools for precise discovery, reasoning and edits, and invoke reusable lower-cost workers for eligible I/O-heavy work.

## Source of Truth

- [Spotify Engineering: Portal by Spotify cut my Claude Code token usage by 90%](https://engineering.atspotify.com/2026/9/portal-by-spotify-cut-my-claude-code-token-usage-by-90)
- [Upstream Shunt plugin documentation](https://github.com/spotify/portal-ai-plugins/blob/main/plugins/shunt/README.md)

The source describes savings in primary-model consumption for selected delegated operations, not a measured 90% reduction in total end-to-end tokens, cost or latency. Delegation introduces network/model overhead. The following routing contract mirrors the published behavior; the App Foundation integration and measurement requirements below are local adaptations.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Use ordinary targeted discovery and reads (Priority: P1)

The agent obtains precise code evidence without unnecessary delegation or fragmented read calls.

**Why this priority**: Normal search and editing should remain inexpensive and usable.

**Independent Test**: Exercise native read and shell tools on fixtures containing 350 and 351 lines with and without explicit range arguments.

**Acceptance Scenarios**:

1. **Given** a file of 350 lines or fewer, **When** the agent requests its complete contents, **Then** the routing guard permits the native read.
2. **Given** a file exceeding 350 lines, **When** the agent supplies an explicit offset or limit, **Then** the guard permits the targeted read; the threshold concerns file size, not the number of lines requested by a targeted operation.
3. **Given** a large file, **When** the agent searches for a specific identifier with grep or rg, uses a filtered pipeline, or requests a targeted head/tail range, **Then** the routing guard permits the operation.
4. **Given** an exact filename or symbol is known, **When** the agent uses native search or reads, **Then** no Semble call is required first.
5. **Given** a missing file, **When** a read is requested, **Then** native error handling remains available.

### User Story 2 - Delegate bulk comprehension (Priority: P1)

The agent answers a question about substantial source material without inserting the entire corpus into its own context.

**Why this priority**: This is the main mechanism behind the published token savings.

**Independent Test**: Ask a question spanning large files, inspect the worker request and primary tool response, and verify the answer against source.

**Acceptance Scenarios**:

1. **Given** an unqualified whole-file read of a file exceeding the configured threshold, **When** the agent attempts the read through the native read tool or supported shell reader, **Then** the guard redirects it to the bulk-reader capability before raw contents enter primary context.
2. **Given** a question and selected file paths, **When** the bulk-reader executes, **Then** the worker receives the source material with identifiable file boundaries and returns only relevant compact findings.
3. **Given** a follow-up question, **When** the worker is invoked again, **Then** the invocation is independent and the corpus is supplied anew to the worker without replaying it into primary context.
4. **Given** findings that lead to an edit, **When** the primary agent changes code, **Then** it first obtains exact source evidence through a targeted direct read rather than treating worker line references as authoritative.
5. **Given** a worker error, **When** the invocation fails, **Then** the caller receives an actionable failure and no automatic full-corpus response.

### User Story 3 - Delegate predictable code output (Priority: P2)

The agent generates routine tests, configuration, stubs and other pattern-based artifacts without generating or ingesting every output token itself.

**Why this priority**: Routine generation is the second published delegation mode.

**Independent Test**: Generate a new test file from a specification and a real reference file, inspect tool output, and run the relevant verification.

**Acceptance Scenarios**:

1. **Given** a sufficiently clear specification and an existing reference file, **When** the agent chooses the code-writer capability, **Then** the worker produces a new artifact consistent with the reference.
2. **Given** an explicit target path, **When** generation succeeds, **Then** the wrapper writes the artifact to disk and returns a compact status instead of its full contents.
3. **Given** no reference file or a failed worker invocation, **When** generation is attempted, **Then** it fails clearly rather than silently writing incomplete output.
4. **Given** debugging, architecture, safety-critical logic or an edit to existing code, **When** the primary agent chooses how to proceed, **Then** it retains responsibility for reasoning and precise changes.
5. **Given** a generated artifact, **When** it enters the existing implementation workflow, **Then** normal verification and approval requirements still apply.

### User Story 4 - Verify the effect on completed tasks (Priority: P3; App Foundation adaptation)

The owner compares identical tasks across existing and Shunt-style configurations using the already implemented benchmark and telemetry capabilities.

**Independent Test**: Run paired control and variant cases through feature 062, with equivalent checkout, task, primary model and verifier.

**Acceptance Scenarios**:

1. **Given** matched tasks, **When** both profiles finish, **Then** compare verifier outcome, primary and worker tokens (including cached/uncached input where available), total tokens, model/tool call counts, setup time and execution time.
2. **Given** a mixed set of small edits, bulk comprehension and predictable generation, **When** results are reviewed, **Then** each case category is reported separately and tradeoffs between cost, latency and quality remain visible.
3. **Given** unavailable telemetry, **When** results are recorded, **Then** the missing measurements are marked unknown rather than zero.

## Functional Requirements

### Published Shunt routing contract

- **FR-001**: Default whole-file delegation cutoff is 350 lines, configurable. Only unqualified reads above that size are blocked. Do not impose a separate fixed window limit on targeted reads.
- **FR-002**: Guard native Read and shell whole-file reader paths (cat, head, tail, less, more). Allow targeted flags, filtered pipelines, redirections that do not return the corpus to the model, and non-reader shell commands. These rules are routing behavior, not a security sandbox.
- **FR-003**: Provide separate reusable bulk-reader and code-writer capabilities. Worker model and instructions are configurable independently of routing.
- **FR-004**: Bulk-reader accepts a question and file paths, supplies the corpus to the worker, and returns concise structured findings limited to the question. Each invocation is stateless.
- **FR-005**: Code-writer accepts a specification, mandatory reference file and optional destination; requests code-only output and supports direct disk writing. A compact status is returned for a destination write; stdout output is available only when intentionally requested.
- **FR-006**: Enforce bulk-read redirection through pre-tool guards; provide skill/instruction guidance for invoking the wrappers. Code-writer delegation is advisory, not a mandatory hook.
- **FR-007**: Do not delegate small reads merely to save tokens. Keep exact editing, complex debugging, architectural judgment and safety-critical reasoning with the primary agent.

### App Foundation integration (local adaptations)

- **FR-008**: Update AGENTS.md and corresponding Claude instructions to remove the prescribed Semble-first path and mandatory 80-line reads. Replace the existing read/search restrictions with FR-001/002. Preserve Semble as optional semantic discovery, CodeGraph as optional structural discovery, and LSP for diagnostics. Retain existing security and authorization controls.
- **FR-009**: Support Codex and Claude Code through their actual native tool/hook surfaces. Verify tool interception and allowed cases on both; do not assume Claude plugin compatibility with Codex. Evaluate reuse of upstream scripts or compatible ports before custom implementation.
- **FR-010**: Use the existing model gateway where appropriate; worker transport must be replaceable and must not require Spotify Portal. Do not introduce a new orchestrator or change SpecKit state ownership as part of this feature.
- **FR-011**: Preserve existing TDD, acceptance, ledger and approval behavior, including verification of worker-generated files. Do not bypass write permissions or overwrite existing files without explicit authorization.
- **FR-012**: Use 062 benchmark evidence and existing observability from 067 where available; report worker and primary consumption separately, failures, delegation latency, total execution duration and verifier results. Do not add a duplicate telemetry stack.

## Definition of Done

- Routing fixtures prove threshold boundaries, explicit ranges, search, shell pipelines, and missing-file behavior.
- Bulk-reader isolation and destination-writing behavior are verified on actual worker invocations.
- Codex and Claude Code integration are tested; unsupported behavior is documented, not represented as passing.
- Matched benchmark evidence covers ordinary edits, multi-file comprehension and routine generation. Quality and latency tradeoffs are visible; the article's reported savings are not assumed as acceptance targets.
- No unrelated SpecKit, search backend, or observability redesign is included.

## Open Questions

- **OQ-1**: Which supported worker model and transport should be the initial default? Stakes: cost, privacy, latency and quality differ by deployment; the article uses Gemini 2.5 Flash but does not require it.
- **OQ-2**: Can existing Codex hooks reliably distinguish whole-file shell reads from targeted reads across supported clients? Stakes: incorrect matching could either block useful operations or admit bulk contents. Prove compatibility in planning before final implementation.
