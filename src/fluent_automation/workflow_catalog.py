from fluent_automation.cases.cgns_validation.registration import (
    register_cgns_validation_workflows,
)
from fluent_automation.cases.steel_filling.registration import (
    register_steel_filling_workflows,
)
from fluent_automation.local_ansys.diagnostics.registration import (
    register_diagnostic_workflows,
)
from fluent_automation.local_ansys.registry import WorkflowRegistry


def build_workflow_registry() -> WorkflowRegistry:
    registry = WorkflowRegistry()
    register_diagnostic_workflows(registry)
    register_cgns_validation_workflows(registry)
    register_steel_filling_workflows(registry)
    return registry


__all__ = ["build_workflow_registry"]
