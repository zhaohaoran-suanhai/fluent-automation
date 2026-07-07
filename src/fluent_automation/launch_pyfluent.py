from __future__ import annotations

import argparse
import inspect
import json
import os
from datetime import datetime
from pathlib import Path

from fluent_automation.config import FluentConfig


def pyfluent_dimension(dimension: str) -> int:
    return 2 if dimension.startswith("2") else 3


def pyfluent_precision(dimension: str) -> str:
    return "double" if "dp" in dimension.lower() else "single"


def launch_kwargs(config: FluentConfig) -> dict[str, object]:
    return {
        "product_version": config.version,
        "mode": "solver",
        "dimension": pyfluent_dimension(config.dimension),
        "precision": pyfluent_precision(config.dimension),
        "processor_count": config.processors,
        "fluent_path": str(config.fluent_exe),
        "ui_mode": "gui" if config.gui else "no_gui_or_graphics",
        "cwd": str(Path.cwd()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch Fluent through PyFluent.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--result-file",
        type=Path,
        default=Path("examples/results/pyfluent_connection.json"),
    )
    args = parser.parse_args()

    config = FluentConfig.from_env()
    config.ensure_fluent_exists()
    awp_root = config.awp_root
    if awp_root is not None:
        os.environ.setdefault("AWP_ROOT241", str(awp_root))

    kwargs = launch_kwargs(config)
    result = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "awp_root": os.environ.get("AWP_ROOT241"),
        "kwargs": kwargs,
        "dry_run": args.dry_run,
        "connected": False,
        "fluent_version": None,
    }

    if "AWP_ROOT241" in os.environ:
        print(f"AWP_ROOT241={os.environ['AWP_ROOT241']}", flush=True)
    else:
        print(
            "AWP_ROOT241 is not set; set it in the environment if PyFluent requires it.",
            flush=True,
        )
    print(f"Requested PyFluent launch kwargs: {kwargs}", flush=True)

    if args.dry_run:
        args.result_file.parent.mkdir(parents=True, exist_ok=True)
        args.result_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return

    import ansys.fluent.core as pyfluent

    signature = inspect.signature(pyfluent.launch_fluent)
    compatible_kwargs = {k: v for k, v in kwargs.items() if k in signature.parameters}
    session = pyfluent.launch_fluent(**compatible_kwargs)
    try:
        result["connected"] = True
        print("Connected to Fluent through PyFluent.", flush=True)
        if hasattr(session, "get_fluent_version"):
            result["fluent_version"] = str(session.get_fluent_version())
            print(result["fluent_version"], flush=True)
    finally:
        session.exit()
        args.result_file.parent.mkdir(parents=True, exist_ok=True)
        args.result_file.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
