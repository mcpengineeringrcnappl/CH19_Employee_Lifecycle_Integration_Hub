"""Typed, data-minimized employee lifecycle capabilities for synthetic records."""

from pydantic import BaseModel, ConfigDict, ValidationError

from companion.policy import DomainError


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Task(Contract):
    name: str
    complete: bool


class EmployeeData(Contract):
    employee_reference: str
    role: str
    tasks: list[Task]
    review_state: str | None = None
    asset_request: str | None = None
    asset_type: str | None = None


class CapabilityResult(Contract):
    source: str
    observed_at: str
    limitation: str = "Synthetic pseudonymous employee records; no HR, identity, payroll, or equipment system is contacted."


class EmployeeProfileResult(CapabilityResult):
    allowed: bool = True
    summary: str
    employee_reference: str
    role: str


class OnboardingStatusResult(CapabilityResult):
    allowed: bool = True
    summary: str
    employee_reference: str
    total_tasks: int
    completed_tasks: int
    pending_tasks: list[Task]


class EquipmentRequestResult(CapabilityResult):
    allowed: bool
    summary: str
    employee_reference: str
    asset_type: str
    reason: str
    pending_equipment_task: bool
    proposed_patch: dict


class PolicyLookupResult(CapabilityResult):
    allowed: bool = True
    summary: str
    policy_id: str
    version: str
    requirements: list[str]
    limitation: str = "Learning policy fixture; not an approved HR or employment policy."


ASSET_TYPES = {"managed_laptop", "managed_phone", "accessory"}
POLICIES = {
    "equipment": ["Use only managed, role-appropriate equipment.", "Do not provision an asset until an authorized reviewer approves the request."],
    "onboarding": ["Use the pseudonymous employee reference only.", "Track task completion without copying identity or payroll data."],
}


def validated_data(record):
    try:
        return EmployeeData.model_validate(record["data"])
    except (KeyError, ValidationError) as error:
        raise DomainError("invalid_employee_context", "Employee lifecycle context failed its typed contract.", 502) from error


def employee_profile_reference(record, parameters):
    data = validated_data(record)
    return EmployeeProfileResult(summary="Retrieved the minimal pseudonymous employee profile reference.",
                                 employee_reference=data.employee_reference, role=data.role,
                                 source=record["source"], observed_at=record["observed_at"])


def onboarding_task_status(record, parameters):
    data = validated_data(record)
    pending = [task for task in data.tasks if not task.complete]
    return OnboardingStatusResult(summary=f"{len(pending)} of {len(data.tasks)} synthetic onboarding task(s) remain open.",
                                  employee_reference=data.employee_reference, total_tasks=len(data.tasks),
                                  completed_tasks=len(data.tasks) - len(pending), pending_tasks=pending,
                                  source=record["source"], observed_at=record["observed_at"])


def equipment_request(record, parameters):
    data = validated_data(record)
    asset_type = parameters.get("asset_type", "managed_laptop")
    reason = parameters.get("reason", "Role-appropriate managed equipment").strip()
    if asset_type not in ASSET_TYPES:
        raise DomainError("validation", "Requested asset type is not in the managed equipment catalogue.", 422)
    if not reason:
        raise DomainError("validation", "An equipment request reason is required.", 422)
    pending = any(task.name == "Managed equipment" and not task.complete for task in data.tasks)
    allowed = pending
    return EquipmentRequestResult(
        allowed=allowed,
        summary="Prepared a local equipment request preview for independent approval." if allowed else "No equipment request is needed because the managed-equipment task is complete.",
        employee_reference=data.employee_reference, asset_type=asset_type, reason=reason,
        pending_equipment_task=pending,
        proposed_patch={"asset_request": "reviewed", "asset_type": asset_type} if allowed else {},
        source=record["source"], observed_at=record["observed_at"])


def policy_lookup(record, parameters):
    validated_data(record)
    policy_id = parameters.get("policy_id", "equipment")
    if policy_id not in POLICIES:
        raise DomainError("not_found", "No policy fixture exists for the requested lifecycle topic.", 404)
    return PolicyLookupResult(summary="Returned a static, versioned learning policy reference.",
                              policy_id=policy_id, version="1.0", requirements=POLICIES[policy_id],
                              source=record["source"], observed_at=record["observed_at"])


CAPABILITIES = {
    "equipment_request": (equipment_request, EquipmentRequestResult),
    "employee_profile_reference": (employee_profile_reference, EmployeeProfileResult),
    "onboarding_task_status": (onboarding_task_status, OnboardingStatusResult),
    "policy_lookup": (policy_lookup, PolicyLookupResult),
}


def evaluate_capability(record, capability, parameters):
    if capability not in CAPABILITIES:
        raise DomainError("unknown_capability", "Unknown employee lifecycle capability.", 404)
    handler, _ = CAPABILITIES[capability]
    output = handler(record, parameters)
    return {"allowed": output.allowed, "summary": output.summary,
            "facts": output.model_dump(mode="json"),
            "proposed_patch": getattr(output, "proposed_patch", {})}


def evaluate(record, parameters):
    return evaluate_capability(record, "equipment_request", parameters)
