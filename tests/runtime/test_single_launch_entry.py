from pathlib import Path


def test_application_code_has_no_direct_pyfluent_launch_calls() -> None:
    roots = [Path("src"), Path("examples"), Path("scripts")]
    allowed = Path("src/fluent_automation/runtime/launcher.py")
    offenders = []

    for root in roots:
        for path in root.rglob("*.py"):
            if path == allowed:
                continue
            if "pyfluent.launch_fluent" in path.read_text(encoding="utf-8"):
                offenders.append(path.as_posix())

    assert offenders == []


def test_application_code_has_no_direct_fluent_process_launchers() -> None:
    roots = [Path("src"), Path("examples"), Path("scripts")]
    forbidden = ("subprocess.run", "subprocess.Popen", "os.system", "journal_command(")
    offenders = []

    for root in roots:
        for path in root.rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            if any(token in source for token in forbidden):
                offenders.append(path.as_posix())

    assert offenders == []


def test_application_code_has_no_direct_session_exit_calls() -> None:
    roots = [Path("src"), Path("examples"), Path("scripts")]
    allowed = Path("src/fluent_automation/runtime/launcher.py")
    offenders = []

    for root in roots:
        for path in root.rglob("*.py"):
            if path == allowed:
                continue
            if ".exit()" in path.read_text(encoding="utf-8"):
                offenders.append(path.as_posix())

    assert offenders == []
