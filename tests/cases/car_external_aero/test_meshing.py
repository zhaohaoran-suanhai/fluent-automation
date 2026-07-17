from __future__ import annotations

from pathlib import Path

import pytest

import fluent_automation.cases.car_external_aero.meshing as meshing_module
from fluent_automation.cases.car_external_aero.meshing import (
    MESH_CONTRACT,
    _boundary_layer_arguments,
    _canonical_zone_groups,
    _canonical_zone_renames,
    _describe_geometry_arguments,
    _external_boundary_arguments,
    _external_boundary_command_metadata,
    _fluid_region_arguments,
    _ftm_import_arguments,
    _import_command_metadata,
    _inspect_ascii_stl,
    _pm_file_management_inventory,
    _solver_zone_inventory,
    _update_region_arguments,
    _volume_mesh_arguments,
    mesh_acceptance,
    mesh_profile_contract,
    parse_meshing_transcript,
    required_tasks_for_profile,
    validate_car_meshing_inputs,
)

FULL_FACE_ZONES = [
    "inlet",
    "outlet",
    "side_left",
    "side_right",
    "top",
    "ground",
    "car_body",
    "wheels",
]


def _quality() -> dict[str, object]:
    return {
        "minimum_orthogonal_quality": 0.12,
        "maximum_skewness": 0.88,
        "cell_count": 1_500_000,
        "negative_cell_count": 0,
        "mesh_check_complete": True,
        "prism_layers": 5,
    }


def _acceptance(quality: dict[str, object], **overrides: object):
    arguments = {
        "cell_zone_names": ["external-fluid"],
        "face_zone_names": FULL_FACE_ZONES,
        "mesh_nonempty": True,
        "tasks_up_to_date": True,
        "vehicle_mode": "full",
    }
    arguments.update(overrides)
    return mesh_acceptance(quality, **arguments)


def test_pm_file_management_inventory_records_registered_files() -> None:
    class FakeValue:
        def __init__(self, state):
            self._state = state

        def get_state(self):
            return self._state

    class FakeFiles:
        def get_object_names(self):
            return ["probe.stl"]

        def __getitem__(self, name):
            assert name == "probe.stl"
            return FakeValue(
                {"Path": "C:/probe.stl", "FileUnit": "mm", "Updated": True}
            )

    class FakeSession:
        class PMFileManagement:
            FileManager = FakeValue({"Children": ["probe.stl"]})
            File = FakeFiles()

    assert _pm_file_management_inventory(FakeSession()) == {
        "FileManager": {"Children": ["probe.stl"]},
        "File": {
            "probe.stl": {
                "Path": "C:/probe.stl",
                "FileUnit": "mm",
                "Updated": True,
            }
        },
    }


def test_ftm_import_arguments_do_not_override_detected_stl_types() -> None:
    arguments = _ftm_import_arguments(Path("C:/input/two-solids.stl"))

    assert arguments == {
        "Context": 0,
        "CreateObjectPer": "One per part",
        "FMDFileName": "C:/input/two-solids.stl",
        "FileLoaded": "yes",
        "ObjectSetting": "DefaultObjectSetting",
    }
    assert "Options" not in arguments


def test_describe_geometry_arguments_select_external_wrapper_route() -> None:
    assert _describe_geometry_arguments() == {
        "FlowType": "External flow around object",
        "AddEnclosure": "Yes",
        "CloseCaps": "No",
        "LocalRefinementRegions": "No",
    }


def test_external_boundary_metadata_includes_objects_and_box_mode() -> None:
    class FakeField:
        def __init__(self, allowed, default):
            self._allowed = allowed
            self._default = default

        def allowed_values(self):
            return self._allowed

        def default_value(self):
            return self._default

    class FakeBox:
        SizeRelativeLength = FakeField(["absolute", "relative"], "relative")

    class FakeArguments:
        CreationMethod = FakeField(["Create new boundary"], "Create new boundary")
        ExtractionMethod = FakeField(["wrap"], "wrap")
        SelectionType = FakeField(["object"], "object")
        ObjectSelectionList = FakeField(["probe_body", "probe_wheel"], [])
        BoundingBoxObject = FakeBox()

    class FakeCommand:
        def create_instance(self):
            return FakeArguments()

    class FakeSession:
        class meshing:
            CreateExternalFlowBoundaries = FakeCommand()

    metadata = _external_boundary_command_metadata(FakeSession())

    assert metadata["ObjectSelectionList"]["allowed_values"] == [
        "probe_body",
        "probe_wheel",
    ]
    assert metadata["BoundingBoxObject.SizeRelativeLength"] == {
        "allowed_values": ["absolute", "relative"],
        "default": "relative",
    }


def test_inspect_ascii_stl_returns_names_and_vertex_bounds(tmp_path: Path) -> None:
    geometry = tmp_path / "roles.stl"
    geometry.write_text(
        "solid car_body_001\n"
        "vertex -2 -3 -4\n"
        "vertex 5 6 7\n"
        "endsolid car_body_001\n"
        "solid wheels_001\n"
        "vertex 1 2 3\n"
        "endsolid wheels_001\n",
        encoding="utf-8",
    )

    assert _inspect_ascii_stl(geometry) == {
        "solid_names": ["car_body_001", "wheels_001"],
        "bounds_mm": {"min": [-2.0, -3.0, -4.0], "max": [5.0, 6.0, 7.0]},
    }


def test_external_boundary_arguments_apply_approved_domain_offsets() -> None:
    class Approval:
        vehicle_length_mm = 10.0
        ground_coordinate_mm = -3.0

    arguments = _external_boundary_arguments(
        object_names=["car_body_001", "wheels_001"],
        bounds_mm={"min": [-2.0, -3.0, -4.0], "max": [8.0, 7.0, 6.0]},
        approval=Approval(),
    )

    assert arguments == {
        "ExternalBoundariesName": "external-domain",
        "CreationMethod": "Create new boundary",
        "ExtractionMethod": "wrap",
        "SelectionType": "object",
        "ObjectSelectionList": ["car_body_001", "wheels_001"],
        "BoundingBoxObject": {
            "SizeRelativeLength": "Directly specify coordinates",
            "Xmin": -32.0,
            "Xmax": 88.0,
            "Ymin": -3.0,
            "Ymax": 37.0,
            "Zmin": -34.0,
            "Zmax": 36.0,
        },
    }


def test_fluid_region_arguments_place_point_upstream_inside_enclosure() -> None:
    class Approval:
        vehicle_length_mm = 10.0
        ground_coordinate_mm = -3.0

    arguments = _fluid_region_arguments(
        object_name="external-domain",
        bounds_mm={"min": [-2.0, -3.0, -4.0], "max": [8.0, 7.0, 6.0]},
        approval=Approval(),
    )

    assert arguments == {
        "MaterialPointsName": "external-fluid",
        "MptMethodType": "Numerical Inputs",
        "NewRegionType": "fluid",
        "SelectionType": "object",
        "ObjectSelectionList": ["external-domain"],
        "X": -12.0,
        "Y": 2.0,
        "Z": 1.0,
    }


def test_update_region_arguments_select_wrap_and_tetrahedral_fill() -> None:
    assert _update_region_arguments("external-fluid") == {
        "FilterCategory": "Identified Regions",
        "RegionNameList": ["external-fluid"],
        "RegionMeshMethodList": ["wrap"],
        "RegionTypeList": ["fluid"],
        "RegionVolumeFillList": ["tet"],
        "RegionLeakageSizeList": [""],
    }


def test_update_region_arguments_accept_coarse_hexcore_fill() -> None:
    arguments = _update_region_arguments(
        "external-fluid", volume_fill="hexcore"
    )

    assert arguments["RegionVolumeFillList"] == ["hexcore"]


def test_boundary_layer_arguments_use_v241_ftm_fields() -> None:
    assert _boundary_layer_arguments("car-wall-layers") == {
        "BLControlName": "car-wall-layers",
        "OffsetMethodType": "last-ratio",
        "NumberOfLayers": 5,
        "Rate": 1.2,
        "ZoneSelectionList": ["car_body", "wheels"],
        "BLZoneList": ["car_body", "wheels"],
        "BLRegionList": ["external-fluid"],
    }


def test_volume_mesh_arguments_use_ftm_region_tables() -> None:
    assert _volume_mesh_arguments(["car-surfaces"], "external-fluid") == {
        "AllRegionNameList": ["car-surfaces", "external-fluid"],
        "AllRegionVolumeFillList": ["none", "tet"],
        "AllRegionSizeList": ["450.0", "450.0"],
        "RegionNameList": ["external-fluid"],
        "RegionVolumeFillList": ["tet"],
        "RegionSizeList": ["450.0"],
        "EnableParallel": True,
        "TetPolyGrowthRate": 1.2,
        "MeshQuality": 0.06,
        "OrthogonalQuality": 0.06,
    }


def test_coarse_volume_mesh_arguments_use_hexcore() -> None:
    assert _volume_mesh_arguments(
        ["car_body_001", "wheels_001"],
        "external-fluid",
        volume_fill="hexcore",
        region_size_mm=800.0,
    ) == {
        "AllRegionNameList": [
            "car_body_001",
            "wheels_001",
            "external-fluid",
        ],
        "AllRegionVolumeFillList": ["none", "none", "hexcore"],
        "AllRegionSizeList": ["800.0", "800.0", "800.0"],
        "RegionNameList": ["external-fluid"],
        "RegionVolumeFillList": ["hexcore"],
        "RegionSizeList": ["800.0"],
        "EnableParallel": True,
        "TetPolyGrowthRate": 1.2,
        "MeshQuality": 0.06,
        "OrthogonalQuality": 0.06,
    }


def test_coarse_closure_profile_is_hexcore_without_boundary_layers() -> None:
    assert mesh_profile_contract("coarse_closure") == {
        "volume_fill": "hexcore",
        "region_size_mm": 800.0,
        "boundary_layers": 0,
        "enforce_production_cell_range": False,
    }


def test_coarse_closure_required_tasks_skip_boundary_layers() -> None:
    tasks = required_tasks_for_profile("coarse_closure")

    assert "Add Boundary Layers" not in tasks
    assert "Generate the Surface Mesh" in tasks
    assert "Generate the Volume Mesh" in tasks


def test_unknown_mesh_profile_is_rejected() -> None:
    with pytest.raises(ValueError, match="unsupported mesh profile"):
        mesh_profile_contract("experimental")


def test_mesh_contract_is_fixed_for_first_external_aero_loop() -> None:
    assert MESH_CONTRACT == {
        "target_min_cells": 1_000_000,
        "target_max_cells": 3_000_000,
        "prism_layers": 5,
        "prism_growth_rate": 1.2,
        "wake_length_factor": 4.0,
        "minimum_orthogonal_quality": 0.05,
        "maximum_skewness": 0.95,
    }


def test_car_meshing_uses_only_fault_tolerant_wrapper_route() -> None:
    source = Path(meshing_module.__file__).read_text(encoding="utf-8")

    assert 'WorkflowType="Fault-tolerant Meshing"' in source
    assert '"Import CAD and Part Management"' in source
    assert '"Describe Geometry and Flow"' in source
    assert '"Create External Flow Boundaries"' in source
    assert '"Identify Regions"' in source
    assert '"Generate the Surface Mesh"' in source
    assert 'WorkflowType="Watertight Geometry"' not in source
    assert 'spaceclaim_enclosure_subtract_v1' not in source
    assert 'FileLengthUnit="mm"' in source
    assert '"part-management-input-file-changed"' in source
    assert '"part-management-files-loaded"' in source
    assert '"workflow-after-external-boundary.json"' in source
    assert '"workflow-after-surface-mesh.json"' in source
    assert 'surface_task.Arguments.set_state(' not in source
    assert '"CFDSurfaceMeshControls"' not in source
    expected_order = (
        'workflow.TaskObject["Identify Regions"]',
        'workflow.TaskObject["Update Region Settings"]',
        'workflow.TaskObject["Choose Mesh Control Options"]',
        'workflow.TaskObject["Generate the Surface Mesh"]',
        'workflow.TaskObject["Update Boundaries"]',
    )
    assert [source.index(marker) for marker in expected_order] == sorted(
        source.index(marker) for marker in expected_order
    )
    assert 'workflow.TaskObject["Describe Geometry"]' not in source
    assert 'workflow.TaskObject["Create Regions"]' not in source
    assert 'workflow.TaskObject["Update Regions"]' not in source
    assert 'PartPerBody=True' in source
    assert '.OneZonePer.set_state("body")' in source
    assert '.OneZonePer.set_state("part")' not in source
    assert "session.mesh.repair_improve.improve_quality()" in source
    assert "session.file.write_case(" in source
    assert "file_name=solver_case_path.as_posix()" in source


def test_coarse_meshing_performs_fresh_solver_reload() -> None:
    source = Path(meshing_module.__file__).read_text(encoding="utf-8")

    assert 'mode="solver"' in source
    assert "fresh_session.file.read_case" in source
    assert "fresh_session.tui.mesh.check()" in source


def test_ftm_wrapped_zones_map_to_canonical_solver_roles() -> None:
    assert _canonical_zone_renames(
        [
            "external-domain-xmin",
            "external-domain-xmax",
            "external-domain-ymin",
            "external-domain-ymax",
            "external-domain-zmin",
            "external-domain-zmax",
            "car_body_001",
            "wheels_001",
        ]
    ) == {
        "external-domain-xmin": "inlet",
        "external-domain-xmax": "outlet",
        "external-domain-ymin": "ground",
        "external-domain-ymax": "top",
        "external-domain-zmin": "side_left",
        "external-domain-zmax": "side_right",
        "car_body_001": "car_body",
        "wheels_001": "wheels",
    }


def test_body_zones_are_grouped_for_car_and_wheel_merge() -> None:
    assert _canonical_zone_groups(
        [
            "interior--external-fluid",
            "car_body_001",
            "car_body_010",
            "wheels_001",
            "wheels_008",
            "external-domain-xmin",
        ]
    ) == {
        "car_body": ["car_body_001", "car_body_010"],
        "wheels": ["wheels_001", "wheels_008"],
    }


def test_meshing_records_import_task_state_before_override() -> None:
    source = Path(meshing_module.__file__).read_text(encoding="utf-8")

    assert '"import-task-before-set.json"' in source
    assert "import_task.Arguments.get_state()" in source


def test_meshing_records_import_task_state_and_allowed_values_after_set() -> None:
    source = Path(meshing_module.__file__).read_text(encoding="utf-8")

    assert '"import-task-after-set.json"' in source
    assert "_import_command_metadata(session)" in source


def test_meshing_records_part_management_inventory_after_import() -> None:
    source = Path(meshing_module.__file__).read_text(encoding="utf-8")

    assert '"part-management-after-import.json"' in source
    marker = "_write_json(\n            part_inventory_after_import_path"
    assert marker in source
    assert source.index("import_task.Execute()") < source.index(marker)


def test_import_command_metadata_uses_meshing_command_fields() -> None:
    class FakeField:
        def __init__(self, allowed, default):
            self._allowed = allowed
            self._default = default

        def allowed_values(self):
            return self._allowed

        def default_value(self):
            return self._default

    class FakeArguments:
        CreateObjectPer = FakeField(["Part", "Custom"], "Custom")
        FileLengthUnit = FakeField(["mm", "m"], "mm")

    class FakeCommand:
        def create_instance(self):
            return FakeArguments()

    class FakeSession:
        class meshing:
            PartManagement = FakeCommand()

    assert _import_command_metadata(FakeSession()) == {
        "CreateObjectPer": {
            "allowed_values": ["Part", "Custom"],
            "default": "Custom",
        },
        "FileLengthUnit": {
            "allowed_values": ["mm", "m"],
            "default": "mm",
        },
    }


def test_parse_meshing_transcript_extracts_quality_and_counts() -> None:
    transcript = """
    The final maximum surface skewness is 0.88.
    ---------------- 1500000 cells were created in : 2.0 minutes
    ---------------- The mesh has a minimum Orthogonal Quality of: 0.12
    0 negative volume cells were found.
    Total Number of Cell Zones : 1
    Mesh check complete.
    """

    result = parse_meshing_transcript(transcript)

    assert result == {
        "minimum_orthogonal_quality": 0.12,
        "maximum_skewness": 0.88,
        "cell_count": 1_500_000,
        "negative_cell_count": 0,
        "cell_zone_count": 1,
        "mesh_check_complete": True,
    }


def test_parse_meshing_transcript_accepts_ftm_quality_table_and_solver_check() -> None:
    transcript = """
    Overall Summary               8               0         0.057     216980
    Total cells : 216980
    minimum volume (m3): 8.326417e-08
    The final maximum surface skewness is 0.79854997.
    Checking mesh.....................................
    Done.
    """

    result = parse_meshing_transcript(transcript)

    assert result["minimum_orthogonal_quality"] == pytest.approx(0.057)
    assert result["maximum_skewness"] == pytest.approx(0.79854997)
    assert result["cell_count"] == 216_980
    assert result["negative_cell_count"] == 0
    assert result["mesh_check_complete"] is True


def test_parse_meshing_transcript_reads_ftm_surface_skewness_table() -> None:
    transcript = """
    name skewed-cells (> 0.80) averaged-skewness maximum-skewness face count
    external-fluid 0 0.056330891 0.79885869 32218
    name skewed-cells (> 0.80) averaged-skewness maximum-skewness face count
    Overall Summary 0 0.056330891 0.79885869 32218
    """

    assert parse_meshing_transcript(transcript)[
        "maximum_skewness"
    ] == pytest.approx(0.79885869)


def test_solver_zone_inventory_excludes_interior_from_boundary_roles() -> None:
    class Collection:
        def __init__(self, names: list[str]):
            self._names = names

        def get_object_names(self) -> list[str]:
            return self._names

    class Group:
        def __init__(self, groups: dict[str, list[str]]):
            self.child_names = list(groups)
            for name, values in groups.items():
                setattr(self, name, Collection(values))

    class Setup:
        cell_zone_conditions = Group({"fluid": ["external-fluid"]})
        boundary_conditions = Group(
            {
                "wall": ["car_body", "ground"],
                "interior": ["interior--external-fluid"],
            }
        )

    class Session:
        setup = Setup()

    assert _solver_zone_inventory(Session())["face_zone_names"] == [
        "car_body",
        "ground",
    ]


def test_mesh_acceptance_requires_one_region_exact_roles_and_quality() -> None:
    acceptance = _acceptance(_quality())

    assert acceptance["ok"] is True
    assert acceptance["single_external_fluid_region"] is True
    assert acceptance["exact_boundary_roles"] is True
    assert acceptance["cell_count_in_target_range"] is True


def test_coarse_acceptance_can_feed_solver_but_is_not_production() -> None:
    quality = _quality()
    quality.update(cell_count=250_000, prism_layers=0)

    acceptance = _acceptance(
        quality,
        mesh_profile="coarse_closure",
        fresh_reload_ok=True,
        solver_case_nonempty=True,
    )

    assert acceptance["ok"] is True
    assert acceptance["ready_for_solver"] is True
    assert acceptance["coarse_closure_ready"] is True
    assert acceptance["production_mesh_ready"] is False
    assert acceptance["cell_count_in_target_range"] is False
    assert acceptance["prism_layers_exact"] is False
    assert acceptance["mesh_profile"] == "coarse_closure"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("minimum_orthogonal_quality", 0.05),
        ("maximum_skewness", 0.95),
        ("negative_cell_count", 1),
        ("cell_count", 0),
        ("mesh_check_complete", False),
    ],
)
def test_coarse_acceptance_keeps_solver_safety_gates(
    field: str, value: object
) -> None:
    quality = _quality()
    quality.update(cell_count=250_000, prism_layers=0)
    quality[field] = value

    assert _acceptance(
        quality,
        mesh_profile="coarse_closure",
        fresh_reload_ok=True,
        solver_case_nonempty=True,
    )["ok"] is False


def test_coarse_acceptance_requires_fresh_solver_reload() -> None:
    quality = _quality()
    quality.update(cell_count=250_000, prism_layers=0)

    acceptance = _acceptance(
        quality,
        mesh_profile="coarse_closure",
        fresh_reload_ok=False,
        solver_case_nonempty=True,
    )

    assert acceptance["ok"] is False
    assert acceptance["fresh_reload_ok"] is False


def test_coarse_acceptance_requires_persisted_solver_case() -> None:
    quality = _quality()
    quality.update(cell_count=250_000, prism_layers=0)

    acceptance = _acceptance(
        quality,
        mesh_profile="coarse_closure",
        fresh_reload_ok=True,
        solver_case_nonempty=False,
    )

    assert acceptance["ok"] is False
    assert acceptance["solver_case_nonempty"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("minimum_orthogonal_quality", 0.05),
        ("maximum_skewness", 0.95),
        ("negative_cell_count", 1),
        ("cell_count", 0),
        ("cell_count", 999_999),
        ("cell_count", 3_000_001),
        ("prism_layers", 4),
    ],
)
def test_mesh_acceptance_rejects_threshold_edges(
    field: str, value: float
) -> None:
    quality = _quality()
    quality[field] = value

    assert _acceptance(quality)["ok"] is False


def test_mesh_acceptance_rejects_extra_zone_or_boundary_role() -> None:
    quality = _quality()

    extra_cell = _acceptance(
        quality, cell_zone_names=["external-fluid", "unexpected-solid"]
    )
    extra_face = _acceptance(
        quality, face_zone_names=[*FULL_FACE_ZONES, "unclassified"]
    )

    assert extra_cell["ok"] is False
    assert extra_face["ok"] is False


def test_half_vehicle_requires_exact_symmetry_role() -> None:
    rejected = _acceptance(_quality(), vehicle_mode="half")
    accepted = _acceptance(
        _quality(),
        vehicle_mode="half",
        face_zone_names=[*FULL_FACE_ZONES, "symmetry_center"],
    )

    assert rejected["ok"] is False
    assert accepted["ok"] is True


def test_validate_car_meshing_inputs_requires_existing_scdoc_and_json(
    tmp_path: Path,
) -> None:
    geometry = tmp_path / "car.stl"
    geometry.write_bytes(b"STL")
    approval = tmp_path / "approval.json"
    approval.write_text("{}", encoding="utf-8")

    validate_car_meshing_inputs(geometry, approval)

    with pytest.raises(ValueError, match="stl"):
        validate_car_meshing_inputs(tmp_path / "car.scdoc", approval)
    with pytest.raises(ValueError, match="JSON"):
        validate_car_meshing_inputs(geometry, tmp_path / "approval.txt")
