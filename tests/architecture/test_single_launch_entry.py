from pathlib import Path


def test_application_code_has_no_direct_pyfluent_launch_calls() -> None:
    roots = [Path("src"), Path("examples"), Path("scripts")]
    allowed = Path("src/fluent_automation/local_ansys/launcher.py")
    offenders = []

    for root in roots:
        for path in root.rglob("*.py"):
            if path == allowed:
                continue
            if "pyfluent.launch_fluent" in path.read_text(encoding="utf-8"):
                offenders.append(path.as_posix())

    assert offenders == []


def test_application_code_has_no_untrusted_ansys_process_launchers() -> None:
    roots = [Path("src"), Path("examples"), Path("scripts")]
    spaceclaim_launcher = Path(
        "src/fluent_automation/local_ansys/spaceclaim/launcher.py"
    )
    forbidden_everywhere = ("subprocess.Popen", "os.system", "journal_command(")
    offenders = []

    for root in roots:
        for path in root.rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            if any(token in source for token in forbidden_everywhere):
                offenders.append(path.as_posix())
            if path != spaceclaim_launcher and "subprocess.run" in source:
                offenders.append(path.as_posix())

    assert offenders == []


def test_spaceclaim_executable_is_only_referenced_by_platform_adapter() -> None:
    roots = [Path("src"), Path("examples"), Path("scripts")]
    allowed = {
        Path("src/fluent_automation/local_ansys/spaceclaim/config.py"),
        Path("src/fluent_automation/local_ansys/spaceclaim/launcher.py"),
    }
    offenders = []

    for root in roots:
        for path in root.rglob("*.py"):
            if path in allowed:
                continue
            if "SpaceClaim.exe" in path.read_text(encoding="utf-8"):
                offenders.append(path.as_posix())

    assert offenders == []


def test_application_code_has_no_direct_session_exit_calls() -> None:
    roots = [Path("src"), Path("examples"), Path("scripts")]
    allowed = Path("src/fluent_automation/local_ansys/launcher.py")
    offenders = []

    for root in roots:
        for path in root.rglob("*.py"):
            if path == allowed:
                continue
            if ".exit()" in path.read_text(encoding="utf-8"):
                offenders.append(path.as_posix())

    assert offenders == []


def test_fixed_powershell_runner_is_the_only_windows_ansys_entry() -> None:
    windows = Path("scripts/windows")
    runner = windows / "run-ansys-job.ps1"
    scripts = sorted(windows.glob("*.ps1"))

    assert scripts == [runner]
    source = runner.read_text(encoding="utf-8")
    assert "fluent_automation.cli.ansys_job" in source
    assert "fluent_automation.runtime.job_runner" not in source
    assert "[string]$Job" in source
    for forbidden in (
        "-Command",
        "Invoke-Expression",
        "Start-Process",
        "$Executable",
        "fluent.exe",
    ):
        assert forbidden not in source


def test_python_console_entry_uses_the_fixed_job_runner() -> None:
    project = Path("pyproject.toml").read_text(encoding="utf-8")

    assert (
        'ansys-job-runner = "fluent_automation.cli.ansys_job:main"' in project
    )
