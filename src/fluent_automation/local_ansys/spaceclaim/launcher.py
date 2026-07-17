from __future__ import annotations

import subprocess
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from fluent_automation.local_ansys.errors import JobExecutionError, JobStage
from fluent_automation.local_ansys.spaceclaim.config import SpaceClaimConfig
from fluent_automation.local_ansys.spaceclaim.reports import SpaceClaimLaunchReport

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PLATFORM_SCRIPT_ROOT = Path(__file__).resolve().parent / "scripts"
CASE_ROOT = PACKAGE_ROOT / "cases"
REPORT_TAIL_LENGTH = 4000


def _default_script_roots() -> tuple[Path, ...]:
    case_roots = sorted(CASE_ROOT.glob("*/geometry/spaceclaim_scripts"))
    return (PLATFORM_SCRIPT_ROOT, *case_roots)


def _is_within(path: Path, roots: Sequence[Path]) -> bool:
    return any(path.is_relative_to(root.resolve()) for root in roots)


def _tail(value: object) -> str:
    if value is None:
        return ""
    text = (
        value.decode("utf-8", errors="replace")
        if isinstance(value, bytes)
        else str(value)
    )
    return text[-REPORT_TAIL_LENGTH:]


def build_spaceclaim_command(
    config: SpaceClaimConfig,
    script_path: Path,
    script_output: Path,
) -> list[str]:
    return [
        str(config.executable),
        f"/RunScript={script_path}",
        f"/ScriptAPI={config.script_api}",
        f"/ScriptOutput={script_output}",
        "/Headless=True",
        "/ExitAfterScript=True",
        "/Splash=False",
        "/UseCurrentDirectory=True",
    ]


def launch_spaceclaim_script(
    *,
    config: SpaceClaimConfig,
    script_path: Path,
    run_root: Path,
    script_output: Path,
    report_path: Path,
    install_roots: Sequence[Path],
    script_roots: Sequence[Path] | None = None,
    run_function: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> SpaceClaimLaunchReport:
    run_root = run_root.resolve()
    script_path = script_path.resolve()
    script_output = script_output.resolve()
    report_path = report_path.resolve()
    roots = tuple(script_roots) if script_roots is not None else _default_script_roots()

    try:
        executable = config.ensure_executable_allowed(install_roots)
        if not run_root.is_dir():
            raise FileNotFoundError(f"SpaceClaim run root does not exist: {run_root}")
        if not script_path.is_file() or not _is_within(script_path, roots):
            raise PermissionError(f"SpaceClaim script is not trusted: {script_path}")
        for label, path in (("script output", script_output), ("launch report", report_path)):
            if not path.is_relative_to(run_root):
                raise PermissionError(f"SpaceClaim {label} is outside run root: {path}")
    except Exception as exc:
        raise JobExecutionError(JobStage.PROCESS_START, str(exc)) from exc

    script_output.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    effective_config = SpaceClaimConfig(
        executable=executable,
        script_api=config.script_api,
        timeout_seconds=config.timeout_seconds,
    )
    command = build_spaceclaim_command(effective_config, script_path, script_output)
    report = SpaceClaimLaunchReport(
        executable=str(executable),
        script_api=config.script_api,
        script_path=str(script_path),
        working_directory=str(run_root),
        timeout_seconds=config.timeout_seconds,
        script_output=str(script_output),
    )
    started_at = time.monotonic()
    report.process_started = True
    try:
        completed = run_function(
            command,
            cwd=run_root,
            timeout=config.timeout_seconds,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        report.return_code = completed.returncode
        report.stdout_tail = _tail(completed.stdout)
        report.stderr_tail = _tail(completed.stderr)
        report.exit_confirmed = completed.returncode == 0
        if completed.returncode != 0:
            report.error_type = "SpaceClaimScriptError"
            report.error_message = (
                f"SpaceClaim script returned exit code {completed.returncode}"
            )
            raise JobExecutionError(JobStage.MESH_OR_GEOMETRY, report.error_message)
        return report
    except JobExecutionError:
        raise
    except Exception as exc:
        report.error_type = type(exc).__name__
        report.error_message = str(exc)
        if isinstance(exc, subprocess.TimeoutExpired):
            report.stdout_tail = _tail(exc.output)
            report.stderr_tail = _tail(exc.stderr)
        raise JobExecutionError(
            JobStage.PROCESS_START,
            "SpaceClaim process start or timeout failure: " + str(exc),
        ) from exc
    finally:
        report.elapsed_seconds = round(time.monotonic() - started_at, 3)
        if not script_output.is_file() or script_output.stat().st_size == 0:
            script_output.write_text(
                "\n".join(
                    (
                        "SpaceClaim native /ScriptOutput was not created or was empty.",
                        "Captured process stdout:",
                        report.stdout_tail,
                        "Captured process stderr:",
                        report.stderr_tail,
                    )
                ),
                encoding="utf-8",
            )
        report.write(report_path)
