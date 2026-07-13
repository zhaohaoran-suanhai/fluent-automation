from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.policy import RunnerPolicy


@dataclass(frozen=True)
class WorkflowResult:
    ok: bool
    acceptance: dict[str, object] = field(default_factory=dict)
    artifacts: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class WorkflowContext:
    job: AnsysJob
    policy: RunnerPolicy
    run_root: Path


@dataclass(frozen=True)
class WorkflowSpec:
    name: str
    application: str
    mode: str
    input_fields: frozenset[str]
    parameter_fields: frozenset[str]
    handler: Callable[[WorkflowContext], WorkflowResult]
    validator: Callable[[AnsysJob], None] | None = None


class WorkflowRegistry:
    def __init__(self) -> None:
        self._specs: dict[str, WorkflowSpec] = {}

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._specs))

    def register(self, spec: WorkflowSpec) -> None:
        if spec.name in self._specs:
            raise ValueError(f"workflow already registered: {spec.name}")
        self._specs[spec.name] = spec

    def resolve(self, job: AnsysJob) -> WorkflowSpec:
        try:
            spec = self._specs[job.workflow]
        except KeyError as exc:
            raise ValueError(f"unknown workflow: {job.workflow}") from exc
        if job.application != spec.application:
            raise ValueError(
                f"application mismatch for {job.workflow}: "
                f"expected {spec.application}, got {job.application}"
            )
        if job.mode != spec.mode:
            raise ValueError(
                f"mode mismatch for {job.workflow}: expected {spec.mode}, got {job.mode}"
            )
        input_fields = frozenset(job.inputs)
        if input_fields != spec.input_fields:
            raise ValueError(
                f"input fields mismatch for {job.workflow}: "
                f"expected {sorted(spec.input_fields)}, got {sorted(input_fields)}"
            )
        parameter_fields = frozenset(job.parameters)
        if parameter_fields != spec.parameter_fields:
            raise ValueError(
                f"parameter fields mismatch for {job.workflow}: "
                f"expected {sorted(spec.parameter_fields)}, got {sorted(parameter_fields)}"
            )
        if spec.validator is not None:
            spec.validator(job)
        return spec
