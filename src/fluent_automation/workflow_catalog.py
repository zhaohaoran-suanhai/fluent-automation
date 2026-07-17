from fluent_automation.cases.batterie_heat_exchanger.registration import (
    register_batterie_heat_exchanger_workflows,
)
from fluent_automation.cases.car_external_aero.registration import (
    register_car_external_aero_workflows,
)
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
from fluent_automation.local_ansys.spaceclaim.diagnostics import (
    register_spaceclaim_workflows,
)


def build_workflow_registry() -> WorkflowRegistry:
    registry = WorkflowRegistry()
    register_diagnostic_workflows(registry)
    register_spaceclaim_workflows(registry)
    register_batterie_heat_exchanger_workflows(registry)
    register_car_external_aero_workflows(registry)
    register_cgns_validation_workflows(registry)
    register_steel_filling_workflows(registry)
    return registry


__all__ = ["build_workflow_registry"]
