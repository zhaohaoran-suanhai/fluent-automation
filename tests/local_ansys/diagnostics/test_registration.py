from fluent_automation.local_ansys.diagnostics.registration import (
    register_diagnostic_workflows,
)
from fluent_automation.local_ansys.registry import WorkflowRegistry


def test_register_diagnostic_workflows_adds_only_platform_checks() -> None:
    registry = WorkflowRegistry()

    register_diagnostic_workflows(registry)

    assert registry.names == (
        "doctor.meshing",
        "doctor.solver",
        "fluent_meshing.smoke",
    )
