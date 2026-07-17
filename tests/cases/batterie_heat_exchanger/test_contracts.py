from __future__ import annotations

from copy import deepcopy

from fluent_automation.cases.batterie_heat_exchanger.geometry.contracts import (
    evaluate_extraction_report,
    evaluate_measurement_report,
    evaluate_reload_report,
)


def valid_measurement() -> dict[str, object]:
    return {
        "ok": True,
        "measurement_source": "spaceclaim-v241",
        "source_unit": "mm",
        "raw_measurements_complete": True,
        "connected_coil_count": 1,
        "connected_inner_wall_count": 1,
        "true_terminal_count": 2,
        "unclassified_interface_count": 0,
        "inner_diameter_mm": 13.5,
        "outer_diameter_mm": 16.25,
        "wall_thickness_mm": 1.375,
        "dimension_consistency_ok": True,
        "terminal_faces": [{"signature": "terminal-a"}, {"signature": "terminal-b"}],
    }


def valid_extraction() -> dict[str, object]:
    return {
        "ok": True,
        "geometry_source": "spaceclaim-v241-volume-extract",
        "source_sha256": "a" * 64,
        "fluid_body_count": 1,
        "fluid_connected_component_count": 1,
        "fluid_volume_positive": True,
        "fluid_volume_mm3": 9876.5,
        "fluid_face_count": 42,
        "fluid_bounding_box_mm": {
            "min": [-1.0, -2.0, -3.0],
            "max": [4.0, 5.0, 6.0],
        },
        "terminal_face_count": 2,
        "terminal_measurements": [
            {"signature": "terminal-a", "diameter_mm": 13.5},
            {"signature": "terminal-b", "diameter_mm": 13.5},
        ],
        "wall_face_count_positive": True,
        "named_selections_complete": True,
        "named_selection_counts": {"inlet": 1, "outlet": 1, "wall": 40, "fluid": 1},
        "non_fluid_body_count": 0,
        "source_unchanged": True,
        "measured_repeatability": {
            "length_mm": 1.0e-8,
            "volume_mm3": 1.0e-5,
        },
    }


def valid_reload() -> dict[str, object]:
    extraction = valid_extraction()
    return {
        "ok": True,
        "geometry_source": "spaceclaim-v241-reload",
        "source_sha256": extraction["source_sha256"],
        "fluid_body_count": extraction["fluid_body_count"],
        "fluid_connected_component_count": extraction[
            "fluid_connected_component_count"
        ],
        "fluid_volume_mm3": extraction["fluid_volume_mm3"],
        "fluid_face_count": extraction["fluid_face_count"],
        "fluid_bounding_box_mm": extraction["fluid_bounding_box_mm"],
        "terminal_face_count": extraction["terminal_face_count"],
        "terminal_measurements": extraction["terminal_measurements"],
        "named_selection_counts": extraction["named_selection_counts"],
    }


def test_measurement_gate_accepts_spaceclaim_measured_arbitrary_dimensions() -> None:
    gate = evaluate_measurement_report(valid_measurement())

    assert gate["evidence_ok"] is True
    assert gate["ready_for_extraction"] is True
    assert gate["measurement_source"] == "spaceclaim-v241"


def test_measurement_gate_rejects_screenshot_or_derived_only_measurements() -> None:
    report = valid_measurement()
    report["measurement_source"] = "screenshot-calculation"

    gate = evaluate_measurement_report(report)

    assert gate["evidence_ok"] is False
    assert gate["ready_for_extraction"] is False


def test_measurement_gate_separates_complete_evidence_from_topology_readiness() -> None:
    report = valid_measurement()
    report["unclassified_interface_count"] = 3

    gate = evaluate_measurement_report(report)

    assert gate["evidence_ok"] is True
    assert gate["ready_for_extraction"] is False


def test_measurement_gate_rejects_invalid_dimensions_and_terminal_signatures() -> None:
    report = valid_measurement()
    report["wall_thickness_mm"] = 0.0
    report["terminal_faces"] = [{"signature": "same"}, {"signature": "same"}]

    gate = evaluate_measurement_report(report)

    assert gate["evidence_ok"] is False
    assert gate["ready_for_extraction"] is False


def test_extraction_gate_requires_one_fully_named_fluid_body() -> None:
    gate = evaluate_extraction_report(valid_extraction())

    assert gate["ok"] is True
    assert gate["ready_for_reload"] is True


def test_extraction_gate_rejects_non_fluid_bodies_or_missing_names() -> None:
    report = valid_extraction()
    report["non_fluid_body_count"] = 1
    report["named_selections_complete"] = False

    gate = evaluate_extraction_report(report)

    assert gate["ok"] is False
    assert gate["ready_for_reload"] is False


def test_reload_gate_accepts_exact_spaceclaim_round_trip() -> None:
    gate = evaluate_reload_report(valid_reload(), valid_extraction())

    assert gate["ok"] is True
    assert gate["round_trip_consistent"] is True


def test_reload_gate_rejects_missing_repeatability_in_extraction() -> None:
    extraction = valid_extraction()
    extraction.pop("measured_repeatability")

    gate = evaluate_reload_report(valid_reload(), extraction)

    assert gate["ok"] is False
    assert gate["round_trip_consistent"] is False


def test_reload_gate_rejects_geometry_or_name_drift() -> None:
    reload_report = deepcopy(valid_reload())
    reload_report["fluid_volume_mm3"] = 9900.0
    reload_report["named_selection_counts"]["wall"] = 39

    gate = evaluate_reload_report(reload_report, valid_extraction())

    assert gate["ok"] is False
    assert gate["round_trip_consistent"] is False
