from __future__ import annotations

from pathlib import Path

from fluent_automation.config import FluentConfig
from fluent_automation.launch_pyfluent import launch_kwargs, pyfluent_dimension, pyfluent_precision


def test_pyfluent_dimension_and_precision():
    assert pyfluent_dimension("2ddp") == 2
    assert pyfluent_dimension("3ddp") == 3
    assert pyfluent_precision("3ddp") == "double"
    assert pyfluent_precision("3d") == "single"


def test_launch_kwargs_include_local_fluent_path():
    config = FluentConfig(fluent_exe=Path("D:/Fluent/fluent.exe"), dimension="3ddp", gui=False)

    kwargs = launch_kwargs(config)

    assert kwargs["dimension"] == 3
    assert kwargs["precision"] == "double"
    assert kwargs["fluent_path"] == "D:\\Fluent\\fluent.exe"
    assert kwargs["ui_mode"] == "no_gui_or_graphics"


def test_compatibility_module_delegates_to_runtime_launcher():
    source = Path("src/fluent_automation/launch_pyfluent.py").read_text(encoding="utf-8")

    assert "launch_fluent_session" in source
    assert "close_fluent_session" in source
    assert "pyfluent.launch_fluent" not in source
    assert "session.exit()" not in source
