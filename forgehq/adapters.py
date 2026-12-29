"""Provider adapter contract and deterministic offline implementation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from threading import Lock
from typing import Literal, Mapping, Protocol

from .engine import CAPABILITIES, GROUPS


@dataclass(frozen=True)
class AdapterManifest:
    provider: str
    model: str | None
    auth_mode: str
    quota_group: str
    capabilities: frozenset[str]
    allowed_data_classes: frozenset[str]
    cost_ceiling_inr: int
    evidence_version: str
    supports_health: bool
    supports_usage: bool


@dataclass(frozen=True)
class AttemptRef:
    project: str
    task: str
    attempt: str


@dataclass(frozen=True)
class TaskRequest:
    ref: AttemptRef
    employee: str
    provider: str
    capability: str
    data_class: str
    title: str
    criteria: str
    checkpoint: str | None
    simulation: bool


Outcome = Literal["completed", "failed", "quota_exhausted"]


@dataclass(frozen=True)
class AdapterResult:
    outcome: Outcome
    text: str


PollResult = AdapterResult | Literal["queued", "running", "cancelled"]
Health = Literal["ready", "unavailable", "unknown"]


@dataclass(frozen=True)
class UsageObservation:
    quota_group: str
    unit: str
    remaining: int | None
    observed_at: datetime
    source: str
    resets_at: datetime | None = None


class UnsupportedOperation(NotImplementedError):
    """The adapter cannot perform the named operation."""


class Adapter(Protocol):
    """Execute an approved attempt. Scheduling and acceptance belong to the engine.

    Implementations raise UnsupportedOperation for unavailable optional operations.
    Usage providers return remaining=None when the allowance cannot be observed.
    """

    def discover(self) -> AdapterManifest:
        """Describe the adapter, including data and cost constraints."""
        ...

    def health(self) -> Health:
        """Report whether the adapter is ready to accept work."""
        ...

    def submit(self, request: TaskRequest) -> AttemptRef:
        """Accept an attempt. An identical retry must not start it twice."""
        ...

    def poll(self, ref: AttemptRef) -> PollResult:
        """Return progress or a stable terminal result for this attempt."""
        ...

    def cancel(self, ref: AttemptRef) -> None:
        """Request cancellation. Poll to confirm it took effect."""
        ...

    def checkpoint(self, ref: AttemptRef) -> str | None:
        """Return resumable state, if available, without changing the attempt."""
        ...

    def usage(self) -> tuple[UsageObservation, ...]:
        """Report observed usage for this adapter's quota group."""
        ...


class FakeAdapter:
    """Resolve synthetic requests immediately from predefined results."""

    def __init__(
        self,
        provider: str,
        results: Mapping[tuple[str, str], AdapterResult] | None = None,
    ) -> None:
        self._manifest = AdapterManifest(
            provider=provider,
            model=None,
            auth_mode="none",
            quota_group=GROUPS[provider],
            capabilities=frozenset(CAPABILITIES[provider]),
            allowed_data_classes=frozenset({"synthetic"}),
            cost_ceiling_inr=0,
            evidence_version="simulation-v1",
            supports_health=True,
            supports_usage=False,
        )
        self._results = dict(results or {})
        self._requests: dict[AttemptRef, TaskRequest] = {}
        self._lock = Lock()

    def discover(self) -> AdapterManifest:
        return self._manifest

    def health(self) -> Health:
        return "ready"

    def submit(self, request: TaskRequest) -> AttemptRef:
        if not request.simulation or request.data_class not in self._manifest.allowed_data_classes:
            raise ValueError("Fake adapter requires synthetic simulation data")
        if request.provider != self._manifest.provider:
            raise ValueError("Request targets a different provider")
        if request.capability not in self._manifest.capabilities:
            raise ValueError("Provider does not support the requested capability")
        with self._lock:
            existing = self._requests.setdefault(request.ref, request)
            if existing != request:
                raise ValueError("Attempt was already submitted with different input")
        return request.ref

    def poll(self, ref: AttemptRef) -> AdapterResult:
        with self._lock:
            if ref not in self._requests:
                raise KeyError(ref)
        return self._results.get(
            (ref.project, ref.task),
            AdapterResult("completed", "Mock result; no AI or filesystem work performed."),
        )

    def cancel(self, ref: AttemptRef) -> None:
        raise UnsupportedOperation("cancel")

    def checkpoint(self, ref: AttemptRef) -> str | None:
        raise UnsupportedOperation("checkpoint")

    def usage(self) -> tuple[UsageObservation, ...]:
        raise UnsupportedOperation("usage")
