from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"
FIXTURES = ROOT / "tests/fixtures/local-execution"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def validate(instance: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Small dependency-free validator for the schema keywords used by these contracts."""
    errors: list[str] = []
    if "const" in schema and not (instance == schema["const"] and (not isinstance(instance, bool) and not isinstance(schema["const"], bool) or type(instance) is type(schema["const"]))):
        errors.append(f"{path}: expected const {schema['const']!r}")
        return errors
    if "enum" in schema and not any(instance == value and (not isinstance(instance, bool) and not isinstance(value, bool) or type(instance) is type(value)) for value in schema["enum"]):
        errors.append(f"{path}: value {instance!r} not in enum")
        return errors

    expected = schema.get("type")
    if expected is not None:
        allowed = expected if isinstance(expected, list) else [expected]
        type_ok = any(
            (kind == "object" and isinstance(instance, dict))
            or (kind == "array" and isinstance(instance, list))
            or (kind == "string" and isinstance(instance, str))
            or (kind == "integer" and isinstance(instance, int) and not isinstance(instance, bool))
            or (kind == "boolean" and isinstance(instance, bool))
            or (kind == "null" and instance is None)
            for kind in allowed
        )
        if not type_ok:
            errors.append(f"{path}: wrong type")
            return errors

    if isinstance(instance, str):
        if isinstance(schema.get("minLength"), int) and len(instance) < schema["minLength"]:
            errors.append(f"{path}: shorter than minLength")
        if isinstance(schema.get("maxLength"), int) and len(instance) > schema["maxLength"]:
            errors.append(f"{path}: longer than maxLength")
        pattern = schema.get("pattern")
        if pattern and re.search(pattern, instance) is None:
            errors.append(f"{path}: does not match pattern")

    if isinstance(instance, list):
        if isinstance(schema.get("minItems"), int) and len(instance) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems")
        if isinstance(schema.get("maxItems"), int) and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: more than maxItems")
        if schema.get("uniqueItems"):
            encoded = [json.dumps(item, sort_keys=True) for item in instance]
            if len(encoded) != len(set(encoded)):
                errors.append(f"{path}: duplicate items")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(instance):
                errors.extend(validate(item, item_schema, f"{path}[{index}]"))

    if isinstance(instance, dict):
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        for key in required:
            if key not in instance:
                errors.append(f"{path}: missing required field {key}")
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in properties:
                    errors.append(f"{path}: unsupported field {key}")
        for key, value in instance.items():
            child = properties.get(key)
            if isinstance(child, dict):
                errors.extend(validate(value, child, f"{path}.{key}"))
    return errors


def bundle_errors(task: dict[str, Any], result: dict[str, Any], review: dict[str, Any], *, trusted_ref_sha: str) -> list[str]:
    errors: list[str] = []
    for field in ("task_id", "repository", "workflow_id", "stage_id", "base_sha"):
        if task[field] != result[field] or task[field] != review[field]:
            errors.append(f"bundle identity mismatch: {field}")
    if task["base_sha"] != trusted_ref_sha:
        errors.append("stale base SHA")
    if result["status"] == "pass":
        if result["candidate_sha"] is None:
            errors.append("passing result requires candidate SHA")
        if result["protected_state"] != "unchanged":
            errors.append("passing result requires unchanged protected state")
        if result["next_action"] != "await_review":
            errors.append("passing result must await review")
    if review["candidate_sha"] != result["candidate_sha"]:
        errors.append("review candidate SHA mismatch")
    if not review["independent"] or review["reviewer_identity"] == review["executor_identity"]:
        errors.append("reviewer is not independent")
    return errors


class LocalExecutionSchemaTests(unittest.TestCase):
    def schema(self, name: str) -> dict[str, Any]:
        return load_json(SCHEMAS / name)

    def fixture(self, relative: str) -> dict[str, Any]:
        return load_json(FIXTURES / relative)

    def test_schema_files_are_strict_draft_2020_12_objects(self):
        for name in ("icm-task.schema.json", "icm-result.schema.json", "icm-review.schema.json"):
            schema = self.schema(name)
            self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
            self.assertEqual(schema["type"], "object")
            self.assertIs(schema["additionalProperties"], False)

    def test_candidate_ref_is_mandatory_for_results(self):
        result = self.fixture("valid/result.json")
        result.pop("candidate_ref")
        errors = validate(result, self.schema("icm-result.schema.json"))
        self.assertTrue(any("candidate_ref" in error for error in errors), errors)

    def test_boolean_is_not_equal_to_numeric_const(self):
        self.assertTrue(validate(True, {"const": 1}))
        self.assertTrue(validate(1, {"const": False}))

    def test_valid_task_result_review_pass(self):
        for fixture_name, schema_name in (
            ("valid/task.json", "icm-task.schema.json"),
            ("valid/result.json", "icm-result.schema.json"),
            ("valid/review.json", "icm-review.schema.json"),
        ):
            errors = validate(self.fixture(fixture_name), self.schema(schema_name))
            self.assertEqual(errors, [], (fixture_name, errors))

    def test_untrusted_origin_fails_closed(self):
        errors = validate(self.fixture("invalid/task-untrusted-origin.json"), self.schema("icm-task.schema.json"))
        self.assertTrue(any("origin.kind" in error for error in errors), errors)

    def test_force_claim_mutation_fails_closed(self):
        errors = validate(self.fixture("invalid/task-force-claim.json"), self.schema("icm-task.schema.json"))
        self.assertTrue(any("allow_force_update" in error for error in errors), errors)

    def test_unbounded_write_scope_fails_closed(self):
        errors = validate(self.fixture("invalid/task-unbounded-write.json"), self.schema("icm-task.schema.json"))
        self.assertTrue(any("write_paths" in error for error in errors), errors)

    def test_bad_base_sha_fails_closed(self):
        errors = validate(self.fixture("invalid/result-bad-sha.json"), self.schema("icm-result.schema.json"))
        self.assertTrue(any("base_sha" in error for error in errors), errors)

    def test_non_independent_review_fails_closed(self):
        errors = validate(self.fixture("invalid/review-not-independent.json"), self.schema("icm-review.schema.json"))
        self.assertTrue(any("independent" in error for error in errors), errors)

    def test_bundle_gate_rejects_stale_base(self):
        task = self.fixture("valid/task.json")
        result = self.fixture("valid/result.json")
        review = self.fixture("valid/review.json")
        errors = bundle_errors(task, result, review, trusted_ref_sha="9" * 40)
        self.assertIn("stale base SHA", errors)

    def test_bundle_gate_requires_distinct_reviewer_identity(self):
        task = self.fixture("valid/task.json")
        result = self.fixture("valid/result.json")
        review = self.fixture("valid/review.json")
        review["reviewer_identity"] = review["executor_identity"]
        errors = bundle_errors(task, result, review, trusted_ref_sha=task["base_sha"])
        self.assertIn("reviewer is not independent", errors)

    def test_valid_bundle_passes_semantic_gate(self):
        task = self.fixture("valid/task.json")
        result = self.fixture("valid/result.json")
        review = self.fixture("valid/review.json")
        self.assertEqual(bundle_errors(task, result, review, trusted_ref_sha=task["base_sha"]), [])


if __name__ == "__main__":
    unittest.main()
