from __future__ import annotations

import json
import os
from pathlib import Path

import ansys.fluent.core as pyfluent

from fluent_automation.config import FluentConfig
from fluent_automation.launch_pyfluent import launch_kwargs


def safe_dir(value):
    return [name for name in dir(value) if not name.startswith("_")][:120]


def main() -> None:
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
    output = Path("examples/results/cavity_introspection.json")
    output.parent.mkdir(parents=True, exist_ok=True)

    session = pyfluent.launch_fluent(**kwargs)
    try:
        session.file.read_case(file_name=str(mesh))
        walls = session.setup.boundary_conditions.wall
        data = {
            "wall_zones": list(walls),
            "wall_dir": safe_dir(walls),
            "top_wall_dir": safe_dir(walls["top_moving_wall"]),
            "top_wall_state": walls["top_moving_wall"](),
        }
        output.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        print(json.dumps(data, indent=2, default=str), flush=True)
    finally:
        session.exit()


if __name__ == "__main__":
    main()
