from pathlib import Path

AGENT_RULES = Path("AGENTS.md")
CASE_GUIDE = Path("docs/guides/integrating-pyfluent-case.md")
SPACECLAIM_GUIDE = Path("docs/guides/spaceclaim-geometry-audit.md")
TRUSTED_RUNNER_GUIDE = Path("docs/guides/ansys-trusted-job-runner.md")
CASE_README = Path(
    "src/fluent_automation/cases/batterie_heat_exchanger/README.md"
)


def test_current_guides_use_canonical_module_and_single_entry() -> None:
    current_docs = (
        Path("README.md"),
        Path("docs/guides/ansys-trusted-job-runner.md"),
        Path("docs/guides/fluent-local-launch-runbook.md"),
    )
    combined = "\n".join(
        path.read_text(encoding="utf-8") for path in current_docs
    )

    assert "fluent_automation.local_ansys" in combined
    assert "fluent_automation.cli.ansys_job" in combined
    assert "scripts/windows/run-ansys-job.ps1" in combined
    assert "scripts/windows/fluent-doctor.ps1" not in combined


def test_new_sessions_have_an_automatic_ansys_instruction_entry() -> None:
    source = AGENT_RULES.read_text(encoding="utf-8")

    for required in (
        "docs/guides/integrating-pyfluent-case.md",
        "scripts/windows/run-ansys-job.ps1",
        "fluent_automation.local_ansys",
        "fluent_automation.cases",
        "fluent_automation.workflow_catalog",
        "不修改许可证",
        "不关闭",
        "append-only",
    ):
        assert required in source
    assert "fluent.exe -i" not in source


def test_case_integration_guide_covers_the_complete_trusted_flow() -> None:
    source = CASE_GUIDE.read_text(encoding="utf-8")

    for required in (
        "WorkflowContext",
        "WorkflowResult",
        "WorkflowSpec",
        "registration.py",
        "workflow_catalog.py",
        "job JSON",
        "doctor.solver",
        "doctor.meshing",
        "最小文件闭环",
        "物理验收",
        "process_audit.json",
        "SpaceClaim",
        "Workbench",
    ):
        assert required in source
    assert "scripts/windows/fluent-doctor.ps1" not in source


def test_current_indexes_link_the_case_integration_guide() -> None:
    for path in (Path("README.md"), Path("docs/README.md")):
        source = path.read_text(encoding="utf-8")
        assert "integrating-pyfluent-case.md" in source, path


def test_spaceclaim_guide_documents_the_trusted_audit_gate() -> None:
    source = SPACECLAIM_GUIDE.read_text(encoding="utf-8")

    for required in (
        "doctor.spaceclaim",
        "batterie_heat_exchanger.geometry_audit",
        "scripts/windows/run-ansys-job.ps1",
        "SPACECLAIM_EXE",
        "truth_status",
        "pending_review",
        "ready_for_extraction",
        "geometry_manifest.json",
        "candidate_openings.json",
        "process_audit.json",
        "外部空气 enclosure",
    ):
        assert required in source


def test_batterie_docs_define_the_approved_five_stage_pipeline() -> None:
    sources = (
        AGENT_RULES.read_text(encoding="utf-8"),
        TRUSTED_RUNNER_GUIDE.read_text(encoding="utf-8"),
        CASE_GUIDE.read_text(encoding="utf-8"),
        SPACECLAIM_GUIDE.read_text(encoding="utf-8"),
        CASE_README.read_text(encoding="utf-8"),
    )
    combined = "\n".join(sources)

    for required in (
        "approved_geometry.json",
        "manual_review_required",
        "geometry_measure",
        "geometry_build_fluid",
        "reload_audit",
        "pipeline-complete.json",
        "batterie_heat_exchanger.pipeline",
    ):
        assert required in combined

    for source in (sources[1], sources[2], sources[4]):
        assert "complete 不表示收敛" in source
        assert "scripts/windows/run-ansys-job.ps1" in source
