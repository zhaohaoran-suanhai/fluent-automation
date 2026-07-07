from __future__ import annotations

import json
import os
from pathlib import Path

import ansys.fluent.core as pyfluent

from fluent_automation.config import FluentConfig
from fluent_automation.launch_pyfluent import launch_kwargs


def main() -> int:
    config = FluentConfig.from_env()
    config = type(config)(
        fluent_exe=config.fluent_exe,
        version=config.version,
        dimension="2ddp",
        processors=config.processors,
        gui=False,
    )
    awp_root = config.awp_root
    if awp_root is not None:
        os.environ.setdefault("AWP_ROOT241", str(awp_root))
    kwargs = launch_kwargs(config)
    kwargs["start_transcript"] = False
    kwargs["cleanup_on_exit"] = True

    mesh = Path("examples/cases/lid_driven_cavity.msh").resolve()
    output = Path("examples/results/cavity_bc_probe.json")
    output.parent.mkdir(parents=True, exist_ok=True)

    result = {"ok": False, "error": None, "state": None}
    session = pyfluent.launch_fluent(**kwargs)
    try:
        session.file.read_case(file_name=str(mesh))
        top_wall = session.setup.boundary_conditions.wall["top_moving_wall"]
        top_wall.momentum.set_state({"motion_bc": "Moving Wall"})
        result["state"] = top_wall()
        result["ok"] = True
    except Exception as exc:  # noqa: BLE001
        result["error"] = repr(exc)
    finally:
        output.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
        session.exit()

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
