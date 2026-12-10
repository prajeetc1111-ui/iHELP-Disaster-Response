import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable


@dataclass
class AgentMessage:
    sender: str
    recipient: str
    message_type: str  # alert, analysis, constraint, conflict_resolution, request
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "sender": self.sender,
            "recipient": self.recipient,
            "message_type": self.message_type,
            "summary": self.summary,
            "payload": self.payload,
            "timestamp": self.timestamp,
        }


@dataclass
class AgentOutput:
    agent_name: str
    agent_role: str
    status: str  # completed, retried, failed, timed_out
    execution_time_ms: float = 0.0
    retry_count: int = 0
    findings: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    outgoing_messages: list[AgentMessage] = field(default_factory=list)
    error_message: str | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class AgentSharedState:
    scenario_id: int
    trigger_type: str
    trigger_summary: str
    zone_name: str | None = None
    rainfall_mm_hr: float | None = None
    wind_speed_kmh: float | None = None
    warning_message: str | None = None
    timeout_seconds: float = 12.0
    weather_data: dict[str, Any] = field(default_factory=dict)
    demand_data: dict[str, Any] = field(default_factory=dict)
    supply_data: dict[str, Any] = field(default_factory=dict)
    vehicle_data: dict[str, Any] = field(default_factory=dict)
    route_data: dict[str, Any] = field(default_factory=dict)
    messages: list[AgentMessage] = field(default_factory=list)


async def run_agent_with_resilience(
    agent_name: str,
    agent_role: str,
    coro_factory: Callable[[], Awaitable[AgentOutput]],
    timeout_seconds: float = 12.0,
    max_retries: int = 2,
) -> AgentOutput:
    """Execute an autonomous agent with timeout guard, retry backoff, and timing telemetry."""
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    last_err: str | None = None

    for attempt in range(max_retries + 1):
        try:
            result = await asyncio.wait_for(coro_factory(), timeout=timeout_seconds)
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            result.execution_time_ms = elapsed
            result.retry_count = attempt
            result.started_at = started
            result.completed_at = datetime.now(timezone.utc)
            if attempt > 0 and result.status == "completed":
                result.status = "retried"
            return result
        except asyncio.TimeoutError:
            last_err = f"{agent_name} timed out after {timeout_seconds}s (attempt {attempt + 1})"
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"

        if attempt < max_retries:
            await asyncio.sleep(0.15 * (attempt + 1))

    elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
    status = "timed_out" if (last_err and "timed out" in last_err) else "failed"
    return AgentOutput(
        agent_name=agent_name,
        agent_role=agent_role,
        status=status,
        execution_time_ms=elapsed,
        retry_count=max_retries,
        findings=[],
        decisions=[],
        warnings=[last_err or "Agent execution failed"],
        data={},
        outgoing_messages=[],
        error_message=last_err,
        started_at=started,
        completed_at=datetime.now(timezone.utc),
    )
