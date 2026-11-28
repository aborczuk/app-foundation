# Feature Specification: Extend Repo Hooks, Config, and Skills to Antigravity

**Feature Branch**: `063-antigravity-hooks-config-skills`
**Created**: 2026-11-28
**Status**: Draft
**Input**: User description: "Extend the repository's hooks, MCP/agent config, and skills from Codex/Claude to Antigravity so Antigravity sessions enforce the same governance guards, expose the same local MCP servers, and discover the repo's SpecKit and workflow skills."

## One-Line Purpose *(mandatory)*

Antigravity sessions operating in this repository automatically load the same lifecycle hooks, local MCP server configuration, and SpecKit/repo skills as Codex and Claude from one shared, drift-free repo-local setup.

## Consumer & Context *(mandatory)*

Developers and Antigravity agents working in `/Users/andreborczuk/app-foundation` consume workspace customizations under `.agents/` (rules, hooks, skills, and workspace plugin/MCP config) so behavior, guardrails, and discovery tools match Codex and Claude sessions.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Antigravity Lifecycle Hooks Parity (Priority: P1)

As a repo maintainer, I want Antigravity's `SessionStart`, `PreToolUse`, and `PostToolUse` lifecycle hooks configured in `.agents/hooks.json` so Antigravity enforces the same guarded command/read rules and non-blocking edit tracking as Codex without duplicating guard logic.

**Why this priority**: Guardrails (`hook_pretool_dispatch.py` and `hook_posttool_edit_validation.py`) protect the repo from raw unguarded commands and keep edit-tracking/staleness state accurate regardless of which agent runtime is active.

**Independent Test**: Validate `.agents/hooks.json` against the Antigravity hook schema and run simulated Antigravity `SessionStart`, `PreToolUse` (`run_command`), and `PostToolUse` (`edit_file`, `write_file`) payloads against the repo hook scripts, confirming identical allow/block and changed-path tracking behavior.

**Acceptance Scenarios**:

1. **Given** a fresh Antigravity session in this workspace, **When** `SessionStart` fires, **Then** `.agents/hooks.json` executes the repo's session-start context hook cleanly.
2. **Given** an Antigravity `run_command` tool call invoking a blocked raw command (e.g., raw `pytest`, `ruff`, `pyright`, `git diff`, or broad shell read), **When** `PreToolUse` fires, **Then** `scripts/hook_pretool_dispatch.py` parses the Antigravity payload and blocks it with the same guidance as Codex.
3. **Given** an Antigravity `edit_file` or `write_file` tool call, **When** `PostToolUse` fires, **Then** `scripts/hook_posttool_edit_validation.py` parses the Antigravity file path payload, records changed paths, and marks affected scopes stale without running intermediate validators or synchronous refreshes.

---

### User Story 2 - Antigravity MCP & Agent Config Parity (Priority: P1)

As an Antigravity agent, I want the repo's local MCP servers (`semble`, structural graph backend, `codebase-lsp`) configured in Antigravity's `mcp_config.json` / workspace plugin format so fresh Antigravity sessions immediately have the same semantic, structural, and LSP tools as Codex.

**Why this priority**: Without Antigravity MCP registration, Antigravity falls back to CLI subprocesses instead of using the warm MCP servers already configured in `.codex/config.toml`.

**Independent Test**: Validate the generated/checked-in Antigravity plugin (`plugin.json` + `mcp_config.json`) against Antigravity's customization schema and verify all configured local MCP stdio commands (`uv run --no-sync ...`) and repo-local env vars (`SEMBLE_CACHE_LOCATION`, `UV_CACHE_DIR`) resolve cleanly.

**Acceptance Scenarios**:

1. **Given** the repo's Antigravity workspace plugin or `mcp_config.json`, **When** Antigravity loads workspace customizations, **Then** `semble`, the active structural graph MCP server, and `codebase-lsp` are registered with repo-local cache/environment paths.
2. **Given** `.codex/config.toml` and Antigravity's `mcp_config.json`, **When** a config drift check runs, **Then** any divergence in local MCP server commands, arguments, or required env vars is flagged deterministically.

---

### User Story 3 - Antigravity Skills Parity for SpecKit & Repo Workflows (Priority: P2)

As an Antigravity user, I want the repo's SpecKit commands (`.claude/commands/speckit.*.md`) and `.codex/skills/` exposed as progressive-disclosure Antigravity skills under `.agents/skills/<name>/SKILL.md` (or bundled in the workspace plugin) so Antigravity discovers and follows the same workflows without manual file reading.

**Why this priority**: Progressive-disclosure skills keep context lean while giving Antigravity native access to `/speckit.*` and repo-specific workflows.

**Independent Test**: Validate every generated `.agents/skills/<name>/SKILL.md` has valid YAML frontmatter (`name`, `description`), references canonical repo scripts/templates, and passes a drift/sync check against `.claude/commands/` and `.codex/skills/`.

**Acceptance Scenarios**:

1. **Given** the repo's `.claude/commands/` and `.codex/skills/` sources, **When** Antigravity discovers workspace skills, **Then** each active workflow is available under `.agents/skills/<name>/SKILL.md` with valid frontmatter and concise instructions.
2. **Given** an update to a canonical command or skill source, **When** the repo sync/validation check runs, **Then** Antigravity skills stay synchronized without hand-maintaining divergent copies.

### Edge Cases

- Antigravity hook payloads use different tool names (`run_command`, `edit_file`, `write_file`) and field names (`CommandLine`, `Path`) than Codex (`Bash`, `Edit`, `Write`, `command`, `file_path`).
- Antigravity already loads `AGENTS.md` automatically, so rules must not be duplicated in a way that injects conflicting or redundant instructions.
- Machine-specific absolute paths (e.g. `/Users/...`) in checked-in `.agents/` configs could break portability across checkouts if not handled cleanly.

## Flowchart *(mandatory)*

```mermaid
flowchart TD
    A[Canonical Repo Sources: scripts/hooks, .codex/config.toml, .claude/commands, .codex/skills] --> B[Antigravity Workspace Layer: .agents/]
    B --> C[.agents/hooks.json -> repo hook scripts with Antigravity payload support]
    B --> D[Workspace plugin / mcp_config.json -> semble, graph MCP, codebase-lsp]
    B --> E[.agents/skills/*/SKILL.md -> progressive-disclosure SpecKit & repo skills]
    C --> F[Automated Parity & Schema Validation Tests]
    D --> F
    E --> F
```

## Data & State Preconditions *(mandatory)*

- Antigravity workspace discovery reads `.agents/hooks.json`, `.agents/skills/*/SKILL.md`, `.agents/plugins/<name>/plugin.json` (+ `mcp_config.json`), and `AGENTS.md`.
- Existing repo hook entrypoints (`scripts/hook_pretool_dispatch.py`, `scripts/hook_posttool_edit_validation.py`, `scripts/hook_edit_paths.py`, `.codex/hooks/session_start_context.py`) are Python scripts that read JSON payloads from stdin.

## Inputs & Outputs *(mandatory)*

| Direction | Description | Format |
| :-- | :-- | :-- |
| Input | Antigravity hook stdin payloads, canonical `.codex/config.toml` / `.claude/commands/` / `.codex/skills/` | JSON, TOML, Markdown |
| Output | `.agents/hooks.json`, Antigravity plugin + `mcp_config.json`, `.agents/skills/*/SKILL.md`, and deterministic parity/schema validation results | JSON, Markdown, Exit Code |

## Constraints & Non-Goals *(mandatory)*

**Must NOT**:
- Fork or duplicate guard logic into separate Antigravity-only Python scripts; extend the shared `scripts/hook_*.py` payload parsers instead.
- Break existing Codex (`.codex/`) or Claude (`.claude/`) hook, config, or command behavior.
- Duplicate `AGENTS.md` content into `.agents/rules/` (Antigravity already loads `AGENTS.md` natively).
- Hardcode secrets or personal tokens into checked-in `.agents/` files.

**Out of scope**:
- Changing Antigravity's built-in skills or global `~/.gemini/config/` outside explicit opt-in setup docs.
- Replacing the underlying MCP servers themselves (covered by Feature `061`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST provide `.agents/hooks.json` using Antigravity's named-hook schema for `SessionStart`, `PreToolUse` (`run_command`), and `PostToolUse` (`edit_file`, `write_file`).
- **FR-002**: Shared hook scripts (`scripts/hook_pretool_dispatch.py`, `scripts/hook_edit_paths.py`, `scripts/hook_posttool_edit_validation.py`) MUST accept both Codex/Claude payload shapes and Antigravity tool payload shapes without regressing existing Codex/Claude tests.
- **FR-003**: The repository MUST provide an Antigravity MCP configuration (via workspace plugin `.agents/plugins/` `plugin.json` + `mcp_config.json` or repo-local config) registering `semble`, the active structural graph MCP server, and `codebase-lsp` with repo-local cache/environment variables.
- **FR-004**: The repository MUST expose active SpecKit workflow commands and `.codex/skills/` as valid Antigravity skills (`SKILL.md` with YAML frontmatter `name` and `description`) under `.agents/skills/` or the workspace plugin.
- **FR-005**: A deterministic sync/validation script MUST verify schema validity and detect drift between Codex/Claude canonical sources and the Antigravity `.agents/` layer.
- **FR-006**: Active governance documentation (`docs/governance/shell-hook-guards.md` and `AGENTS.md`) MUST document the `.agents/` Antigravity customization surface alongside `.codex/` and `.claude/`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Automated tests verify `.agents/hooks.json` schema validity and confirm `PreToolUse` blocks raw guarded commands and `PostToolUse` tracks changed paths/staleness for Antigravity payloads while all existing Codex hook tests continue to pass.
- **SC-002**: Automated tests verify the Antigravity `mcp_config.json` / plugin manifest parses cleanly and matches the active local MCP servers (`semble`, structural graph backend, `codebase-lsp`) without drift.
- **SC-003**: Automated tests verify 100% of active SpecKit commands and `.codex/skills/` are represented as valid Antigravity `SKILL.md` files with zero broken script/path references.
- **SC-004**: A fresh Antigravity session in this repository loads `.agents/` hooks, MCP servers, and skills without manual copying or editing.

## Definition of Done *(mandatory)*

This feature is shipped when `.agents/hooks.json`, Antigravity MCP/plugin configuration, and Antigravity skills are checked into the repository, shared hook scripts handle both Codex/Claude and Antigravity payloads, automated schema and parity tests pass, and existing Codex/Claude workflows remain unaffected.

## Open Questions *(include if any unresolved decisions exist)*

- **OQ-001**: Should Antigravity MCP servers and skills be packaged together as a single workspace plugin under `.agents/plugins/app-foundation/` (so they can be enabled/disabled as one unit and carry `mcp_config.json`), or placed loose under `.agents/skills/` + `~/.gemini/config/mcp_config.json`? **Stakes**: Antigravity's `mcp_config.json` is discovered in plugins or global config, so packaging as a workspace plugin makes MCP registration repo-local and version-controlled.
- **OQ-002**: Should `.agents/skills/` be generated by a repo sync script from `.claude/commands/` + `.codex/skills/`, or maintained directly as thin wrapper `SKILL.md` files that reference `.claude/commands/`? **Stakes**: Thin wrappers avoid content duplication, while a sync script makes skills self-contained if `.claude/commands/` changes.
