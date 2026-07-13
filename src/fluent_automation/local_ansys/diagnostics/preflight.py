from __future__ import annotations

import argparse
import json
import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.launcher import SUPPORTED_MODES, build_launch_kwargs


@dataclass
class PreflightReport:
    ok: bool
    level: int
    route: str
    mode: str
    fluent_exe: str
    fluent_exe_found: bool
    awp_root_found: bool
    license_environment_present: bool
    working_directory_writable: bool
    launch_kwargs: dict[str, object] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False, default=str)


def run_preflight(
    config: FluentConfig,
    *,
    mode: str,
    cwd: Path,
    environ: Mapping[str, str] | None = None,
    level: int = 1,
) -> PreflightReport:
    active = os.environ if environ is None else environ
    errors: list[str] = []
    executable_found = config.fluent_available()
    if not executable_found:
        errors.append("fluent_executable_not_found")
    if mode not in SUPPORTED_MODES:
        errors.append(f"unsupported_mode:{mode}")
    writable = cwd.is_dir() and os.access(cwd, os.W_OK)
    if not writable:
        errors.append("working_directory_not_writable")
    awp_root_found = config.awp_root is not None or bool(active.get("AWP_ROOT241"))
    license_present = bool(config.license_server or active.get("ANSYSLMD_LICENSE_FILE"))
    kwargs: dict[str, object] = {}
    if level >= 1 and mode in SUPPORTED_MODES:
        kwargs = build_launch_kwargs(config, mode=mode, cwd=cwd)
    return PreflightReport(
        ok=not errors,
        level=level,
        route="pyfluent",
        mode=mode,
        fluent_exe=str(config.fluent_exe),
        fluent_exe_found=executable_found,
        awp_root_found=awp_root_found,
        license_environment_present=license_present,
        working_directory_writable=writable,
        launch_kwargs=kwargs,
        errors=errors,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect Fluent launch configuration without starting Fluent."
    )
    parser.add_argument("--mode", choices=sorted(SUPPORTED_MODES), default="solver")
    parser.add_argument("--level", type=int, choices=(0, 1), default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run_preflight(
        FluentConfig.from_env(), mode=args.mode, cwd=Path.cwd(), level=args.level
    )
    text = report.to_json()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text)
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
