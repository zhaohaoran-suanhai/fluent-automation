from __future__ import annotations

import inspect
import os
from collections.abc import Callable, Mapping, MutableMapping
from contextlib import suppress
from pathlib import Path
from typing import Any

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.errors import (
    FluentLaunchError,
    JobExecutionError,
    JobStage,
    classify_launch_exception,
)
from fluent_automation.local_ansys.reports import LaunchReport

SUPPORTED_MODES = {"solver", "meshing"}


def pyfluent_dimension(dimension: str) -> int:
    return 2 if dimension.startswith("2") else 3


def pyfluent_precision(dimension: str) -> str:
    return "double" if "dp" in dimension.lower() else "single"


def build_launch_kwargs(
    config: FluentConfig,
    *,
    mode: str,
    cwd: Path,
    ui_mode: str | None = None,
    start_timeout: int = 60,
    extra_launch_kwargs: Mapping[str, object] | None = None,
) -> dict[str, object]:
    if mode not in SUPPORTED_MODES:
        raise ValueError(f"Unsupported Fluent mode: {mode}")
    kwargs: dict[str, object] = {
        "product_version": config.version,
        "mode": mode,
        "dimension": pyfluent_dimension(config.dimension),
        "precision": pyfluent_precision(config.dimension),
        "processor_count": config.processors,
        "fluent_path": str(config.fluent_exe),
        "ui_mode": ui_mode or ("gui" if config.gui else "no_gui_or_graphics"),
        "cwd": str(cwd),
        "start_timeout": start_timeout,
    }
    if extra_launch_kwargs:
        kwargs.update(extra_launch_kwargs)
    return kwargs


def apply_runtime_environment(
    config: FluentConfig,
    environ: MutableMapping[str, str] | None = None,
) -> dict[str, bool]:
    active = os.environ if environ is None else environ
    if config.awp_root is not None:
        active.setdefault("AWP_ROOT241", str(config.awp_root))
    if config.license_server:
        active.setdefault("ANSYSLMD_LICENSE_FILE", config.license_server)
    return {
        "awp_root_found": bool(active.get("AWP_ROOT241")),
        "license_environment_present": bool(active.get("ANSYSLMD_LICENSE_FILE")),
    }


def _supported_kwargs(
    function: Callable[..., Any], kwargs: dict[str, object]
) -> dict[str, object]:
    signature = inspect.signature(function)
    if any(
        parameter.kind is inspect.Parameter.VAR_KEYWORD
        for parameter in signature.parameters.values()
    ):
        return kwargs
    return {key: value for key, value in kwargs.items() if key in signature.parameters}


def launch_fluent_session(
    *,
    config: FluentConfig,
    mode: str,
    cwd: Path,
    ui_mode: str | None = None,
    start_timeout: int = 60,
    environ: MutableMapping[str, str] | None = None,
    launch_function: Callable[..., Any] | None = None,
    report_path: Path | None = None,
    extra_launch_kwargs: Mapping[str, object] | None = None,
):
    environment = apply_runtime_environment(config, environ)
    kwargs = build_launch_kwargs(
        config,
        mode=mode,
        cwd=cwd,
        ui_mode=ui_mode,
        start_timeout=start_timeout,
        extra_launch_kwargs=extra_launch_kwargs,
    )
    report = LaunchReport(
        mode=mode,
        fluent_exe=str(config.fluent_exe),
        product_version_requested=config.version,
        processor_count=config.processors,
        awp_root_found=environment["awp_root_found"],
        license_environment_present=environment["license_environment_present"],
        launch_kwargs=kwargs.copy(),
    )
    session = None
    try:
        config.ensure_fluent_exists()
        if launch_function is None:
            import ansys.fluent.core as pyfluent

            launch_function = pyfluent.launch_fluent
        compatible = _supported_kwargs(launch_function, kwargs)
        session = launch_function(**compatible)
        report.process_started = True
        report.connected = True
        if hasattr(session, "get_fluent_version"):
            report.fluent_version_reported = str(session.get_fluent_version())
    except Exception as exc:
        failure = classify_launch_exception(exc)
        report.failure_stage = failure.stage
        report.error_type = failure.error_type
        report.error_message = failure.message
        if session is not None:
            report.exit_requested = True
            try:
                session.exit()
                report.exit_confirmed = True
            except Exception:
                pass
        if report_path is not None:
            with suppress(Exception):
                report.write(report_path)
        raise FluentLaunchError(report) from exc
    if report_path is not None:
        try:
            report.write(report_path)
        except Exception as exc:
            report.exit_requested = True
            try:
                session.exit()
                report.exit_confirmed = True
            except Exception:
                pass
            raise JobExecutionError(
                JobStage.ARTIFACT_VALIDATION,
                f"failed to write Fluent launch report: {exc}",
            ) from exc
    return session, report


def close_fluent_session(
    session,
    report: LaunchReport,
    *,
    report_path: Path | None = None,
) -> None:
    report.exit_requested = True
    exit_error: Exception | None = None
    try:
        session.exit()
        report.exit_confirmed = True
    except Exception as exc:
        report.error_type = type(exc).__name__
        report.error_message = str(exc)
        exit_error = exc
    report_error: Exception | None = None
    if report_path is not None:
        try:
            report.write(report_path)
        except Exception as exc:
            report_error = exc
    if exit_error is not None:
        raise JobExecutionError(
            JobStage.PROCESS_CLEANUP, f"Fluent exit failed: {exit_error}"
        ) from exit_error
    if report_error is not None:
        raise JobExecutionError(
            JobStage.ARTIFACT_VALIDATION,
            f"failed to write Fluent exit report: {report_error}",
        ) from report_error
