"""Validated identities, settings, and persisted benchmark result data."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

PathIdentifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,199}$")]
TraceIdentifier = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
TokenCount = Annotated[int, Field(strict=True, ge=0)]
UsageField = Literal["input_tokens", "cached_input_tokens", "output_tokens", "cost_usd"]
UsageSource = Literal["harbor.agent_result", "harbor.codex_pricing_estimate", "codex.exec_json"]
Seconds = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
PositiveSeconds = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]
ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra"]
VerifierStatus = Literal["passed", "failed", "timeout", "error", "unknown"]


class BenchmarkModel(BaseModel):
    """Reject unrecognized fields at benchmark data boundaries."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class TaskRunIdentity(BenchmarkModel):
    """Identify one task execution and join it to its OpenTelemetry trace."""

    run_id: PathIdentifier
    task_id: PathIdentifier
    configuration_id: PathIdentifier
    trace_id: TraceIdentifier

    @field_validator("trace_id")
    @classmethod
    def _reject_invalid_trace(cls, value: str) -> str:
        """Reject OpenTelemetry's reserved all-zero trace identifier."""
        if value == "0" * 32:
            raise ValueError("trace_id must be nonzero")
        return value


class BenchmarkConfiguration(BenchmarkModel):
    """Store the model settings selected for a benchmark configuration."""

    configuration_id: PathIdentifier
    model: Name
    reasoning_effort: ReasoningEffort
    timeout_seconds: PositiveSeconds


class UsageTotals(BenchmarkModel):
    """Represent unavailable measurements as null, with exact costs in USD."""

    input_tokens: TokenCount | None = None
    output_tokens: TokenCount | None = None
    cached_input_tokens: TokenCount | None = None
    cost_usd: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)] | None = None
    provenance: dict[UsageField, UsageSource] | None = None


class VerifierResult(BenchmarkModel):
    """Carry Harbor rewards and the observed task outcome."""

    status: VerifierStatus
    rewards: dict[str, Annotated[Decimal, Field(allow_inf_nan=False)]] = Field(default_factory=dict)


class ComponentUsage(BenchmarkModel):
    """Record available timing and usage for a component or phase."""

    component: Name
    phase: Name | None = None
    elapsed_seconds: Seconds | None = None
    started_at_unix_ns: Annotated[int, Field(strict=True, gt=0)] | None = None
    source: Name | None = None
    usage: UsageTotals = Field(default_factory=UsageTotals)


class BenchmarkEvent(BenchmarkModel):
    """Record an observed tool call, retry, or failure at its owning boundary."""

    kind: Literal["tool", "retry", "failure"]
    component: Name
    phase: Name | None = None
    name: Name | None = None
    attempt: Annotated[int, Field(strict=True, ge=1)] | None = None
    status: Literal["completed", "failed", "unknown"] | None = None
    source: Name | None = None
    trace_id: TraceIdentifier | None = None


class BenchmarkResult(TaskRunIdentity):
    """Serialize the seven required outputs with explicit v1 identity metadata."""

    schema_version: Literal[1] = 1
    verifier_result: VerifierResult
    usage_totals: UsageTotals
    wall_clock_seconds: Seconds
    component_breakdown: tuple[ComponentUsage, ...]
    events: tuple[BenchmarkEvent, ...]
