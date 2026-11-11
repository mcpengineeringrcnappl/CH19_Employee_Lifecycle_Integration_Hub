"""Chapter 19 domain acceptance checks."""
import copy
import jsonschema
import pytest
from companion.config import PROFILE, domain
from companion.policy import DomainError


def record_fixture():
    return {**copy.deepcopy(PROFILE["records"][0]), "version": 1, "source": "sandbox://fixture", "observed_at": "2026-11-10"}


def test_capabilities_return_typed_data_minimized_results():
    record = record_fixture()
    results = {}
    for descriptor in PROFILE["capabilities"]:
        handler, _ = domain.CAPABILITIES[descriptor["name"]]
        results[descriptor["name"]] = handler(record, descriptor["example_parameters"])
    profile = results["employee_profile_reference"]
    assert profile.employee_reference == "employee-pseudonym-alpha"
    assert not hasattr(profile, "name") and not hasattr(profile, "payroll_id")
    assert len(results["onboarding_task_status"].pending_tasks) == 1
    assert results["equipment_request"].allowed
    assert results["equipment_request"].proposed_patch == {"asset_request": "reviewed", "asset_type": "managed_laptop"}
    assert results["policy_lookup"].version == "1.0"
    assert len({type(result) for result in results.values()}) == len(PROFILE["capabilities"])


def test_equipment_preview_requires_pending_task_and_managed_asset_type():
    record = record_fixture()
    record["data"]["tasks"][-1]["complete"] = True
    completed = domain.equipment_request(record, {"asset_type": "managed_laptop", "reason": "Replace device"})
    assert not completed.allowed and completed.proposed_patch == {}
    with pytest.raises(DomainError, match="not in the managed equipment catalogue"):
        domain.equipment_request(record_fixture(), {"asset_type": "personal_device", "reason": "Request"})


def test_approved_lifecycle_fields_remain_valid_for_subsequent_reads():
    record = record_fixture()
    record["data"].update({"review_state": "reviewed", "asset_request": "reviewed", "asset_type": "managed_laptop"})
    profile = domain.employee_profile_reference(record, {})
    assert profile.employee_reference == "employee-pseudonym-alpha"


def test_capability_schemas_reject_undeclared_inputs():
    for descriptor in PROFILE["capabilities"]:
        jsonschema.validate(descriptor["example_parameters"], descriptor["parameter_schema"])
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({"personal_email": "person@example.test"}, descriptor["parameter_schema"])


def test_all_domain_entities_and_capabilities_are_declared():
    assert PROFILE["chapter"] == 19
    assert len(PROFILE["entities"]) >= 4
    assert len(PROFILE["capabilities"]) == 4
    jsonschema.validate(PROFILE["records"][0]["data"], PROFILE["record_schema"])
