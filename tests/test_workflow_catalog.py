from fluent_automation.workflow_catalog import build_workflow_registry


def test_catalog_contains_platform_and_case_workflows() -> None:
    registry = build_workflow_registry()

    assert registry.names == (
        "cgns_validation.validate",
        "doctor.meshing",
        "doctor.solver",
        "fluent_meshing.smoke",
        "steel_filling.mesh",
        "steel_filling.reload_audit",
        "steel_filling.solve",
    )
