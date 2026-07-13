from fluent_automation.workflow_catalog import build_workflow_registry


def test_catalog_contains_platform_and_case_workflows() -> None:
    registry = build_workflow_registry()

    assert registry.names == (
        "batterie_heat_exchanger.geometry_audit",
        "batterie_heat_exchanger.geometry_measure",
        "cgns_validation.validate",
        "doctor.meshing",
        "doctor.solver",
        "doctor.spaceclaim",
        "doctor.spaceclaim.geometry_ops",
        "doctor.spaceclaim.preprocess",
        "fluent_meshing.smoke",
        "steel_filling.mesh",
        "steel_filling.reload_audit",
        "steel_filling.solve",
    )
