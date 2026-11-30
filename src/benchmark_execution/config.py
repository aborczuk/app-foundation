"""Load benchmark settings and compare component selections across profiles."""

from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

import yaml
from pydantic import ConfigDict, Field, ValidationError, model_validator

from benchmark_execution.models import BenchmarkConfiguration, BenchmarkModel, Name, PathIdentifier, PositiveSeconds

ProfileMode = Literal["baseline", "foundation", "ablation", "experimental"]


class StdioMCPServer(BenchmarkModel):
    """Describe a server command available inside the benchmark container."""

    name: PathIdentifier
    command: Name
    args: tuple[str, ...] = ()


class BenchmarkComponent(BenchmarkModel):
    """Select instructions, skills, MCP tools, and Codex runtime settings."""

    instruction_paths: tuple[Path, ...] = ()
    skills: tuple[Path, ...] = ()
    mcp_servers: tuple[StdioMCPServer, ...] = ()
    codex_config_path: Path | None = None
    codex_hooks_path: Path | None = None


class BenchmarkProfile(BenchmarkConfiguration):
    """Configure one agent variant and bound its Harbor trials."""

    mode: ProfileMode
    components: tuple[PathIdentifier, ...] = ()
    base_profile: PathIdentifier | None = None
    max_concurrency: Annotated[int, Field(strict=True, ge=1)] = 1
    verifier_timeout_seconds: PositiveSeconds | None = None

    @model_validator(mode="after")
    def _validate_mode(self) -> Self:
        """Require components and a comparison base according to the mode."""
        if len(self.components) != len(set(self.components)):
            raise ValueError("duplicate component in profile")
        if self.mode == "baseline" and self.components:
            raise ValueError("baseline profiles must have an empty component selection")
        if self.mode == "foundation" and not self.components:
            raise ValueError("foundation profiles must select components")
        if (self.mode in ("ablation", "experimental")) != (self.base_profile is not None):
            raise ValueError("base_profile is required and allowed for ablation and experimental profiles")
        return self


class ProfileCatalog(BenchmarkModel):
    """Resolve named benchmark profiles against a common component inventory."""

    model_config = ConfigDict(hide_input_in_errors=True)

    schema_version: Literal[1] = 1
    runtime_root: PurePosixPath = PurePosixPath(".")
    preinstalled_agent: bool = False
    components: dict[PathIdentifier, BenchmarkComponent] = Field(default_factory=dict)
    profiles: Annotated[tuple[BenchmarkProfile, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _validate_references(self) -> Self:
        """Check unique profiles and enforce the requested comparison semantics."""
        by_id = {profile.configuration_id: profile for profile in self.profiles}
        if len(by_id) != len(self.profiles):
            raise ValueError("duplicate configuration identifier")
        for profile in self.profiles:
            selected = set(profile.components)
            if selected.difference(self.components):
                raise ValueError("profile selects an unknown component")
            if profile.base_profile is None:
                continue
            base = by_id.get(profile.base_profile)
            if base is None or base.mode != "foundation":
                raise ValueError("variant requires an existing foundation base")
            original = set(base.components)
            if profile.mode == "ablation" and not selected < original:
                raise ValueError("ablation components must be a strict subset of the foundation base")
            if profile.mode == "experimental" and not selected > original:
                raise ValueError("experimental components must be a strict superset of the foundation base")
        return self

    def profile(self, configuration_id: str) -> BenchmarkProfile:
        """Return the exact named profile selected by the operator."""
        for profile in self.profiles:
            if profile.configuration_id == configuration_id:
                return profile
        raise ValueError(f"Unknown benchmark profile {configuration_id!r}")


def load_profiles(path: Path) -> ProfileCatalog:
    """Read a YAML catalog without logging raw settings or loading credentials."""
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (UnicodeError, yaml.YAMLError):
        raise ValueError(f"Invalid YAML in benchmark profile catalog {path}") from None
    try:
        return ProfileCatalog.model_validate(document)
    except ValidationError as error:
        raise ValueError(f"Invalid benchmark profile catalog {path}\n{error}") from None
