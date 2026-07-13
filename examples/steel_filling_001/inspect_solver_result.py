from __future__ import annotations

import argparse
import json
from contextlib import suppress
from pathlib import Path

from fluent_automation.config import FluentConfig
from fluent_automation.runtime.launcher import close_fluent_session, launch_fluent_session


def stats(values) -> dict[str, float | int] | None:
    try:
        numbers = [float(value) for value in values]
    except (TypeError, ValueError):
        return None
    if not numbers:
        return None
    return {"count": len(numbers), "minimum": min(numbers), "maximum": max(numbers)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    config = FluentConfig.from_env()
    launch_report_path = args.output.with_name(f"{args.output.stem}_launch_report.json")
    session, launch_report = launch_fluent_session(
        config=config,
        mode="solver",
        cwd=Path.cwd(),
        ui_mode="no_gui_or_graphics",
        start_timeout=60,
        report_path=launch_report_path,
    )
    try:
        session.tui.file.read_case_data(args.case_data.resolve().as_posix())
        inlet = session.setup.boundary_conditions.velocity_inlet["inlet"]()
        models = {
            "multiphase": session.setup.models.multiphase(),
            "viscous": session.setup.models.viscous(),
        }
        fields = session.fields.field_info.get_scalar_fields_info()
        surfaces = session.fields.field_info.get_surfaces_info()
        phase_fields = [
            name
            for name in fields
            if "volume-fraction" in name.lower() or "vof" in name.lower()
        ]
        field_stats: dict[str, object] = {}
        for field in phase_fields:
            for surface in ("fluid", "inlet", "outlet", "wall_in"):
                if surface not in surfaces:
                    continue
                with suppress(Exception):
                    data = session.fields.field_data.get_scalar_field_data(
                        field_name=field,
                        surfaces=[surface],
                        node_value=False,
                    )
                    values = data[surface] if isinstance(data, dict) else data
                    field_stats[f"{field}@{surface}"] = stats(values)
        payload = {
            "models": models,
            "inlet": inlet,
            "phase_fields": phase_fields,
            "field_stats": field_stats,
            "surface_names": sorted(surfaces),
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(payload, indent=2, default=str), encoding="utf-8"
        )
    finally:
        with suppress(Exception):
            close_fluent_session(
                session, launch_report, report_path=launch_report_path
            )


if __name__ == "__main__":
    main()
