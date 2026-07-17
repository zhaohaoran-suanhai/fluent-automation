from fluent_automation.workflow_catalog import build_workflow_registry


def test_catalog_contains_platform_and_case_workflows() -> None:
    registry = build_workflow_registry()

    assert registry.names == (
        "batterie_heat_exchanger.geometry_audit",
        "batterie_heat_exchanger.geometry_build_fluid",
        "batterie_heat_exchanger.geometry_measure",
        "batterie_heat_exchanger.mesh",
        "batterie_heat_exchanger.reload_audit",
        "batterie_heat_exchanger.solve",
        "car_external_aero.geometry_audit",
        "car_external_aero.geometry_prepare",
        "car_external_aero.mesh",
        "car_external_aero.reload_audit",
        "car_external_aero.solve",
        "cgns_validation.validate",
        "doctor.meshing",
        "doctor.solver",
        "doctor.spaceclaim",
        "doctor.spaceclaim.geometry_ops",
        "doctor.spaceclaim.preprocess",
        "doctor.spaceclaim.sweep",
        "fluent_meshing.smoke",
        "steel_filling.mesh",
        "steel_filling.reload_audit",
        "steel_filling.solve",
    )
