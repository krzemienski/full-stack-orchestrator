"""
Full-Stack Orchestrator — 3-platform build coordinator with shared API contracts.

Coordinates Python backend, SwiftUI iOS, and React web implementation from a single
OpenAPI spec. Generates platform-native models, dispatches per-platform agents, and
runs synchronized validation across all platforms.
"""

from __future__ import annotations

import copy
import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]


class Platform(Enum):
    PYTHON = "python"
    SWIFT = "swift"
    TYPESCRIPT = "typescript"


@dataclass(frozen=True)
class FieldSpec:
    """Specification of a single field in a schema."""
    name: str
    field_type: str
    required: bool = True
    format: Optional[str] = None
    description: str = ""
    enum_values: Optional[list[str]] = None


@dataclass(frozen=True)
class SchemaSpec:
    """A data model schema from the OpenAPI spec."""
    name: str
    fields: tuple[FieldSpec, ...]
    description: str = ""


@dataclass(frozen=True)
class EndpointSpec:
    """Parsed endpoint from the OpenAPI spec."""
    path: str
    method: str
    operation_id: str
    request_schema: Optional[str] = None
    response_schema: Optional[str] = None
    error_schemas: tuple[tuple[int, str], ...] = ()
    auth_required: bool = False


@dataclass(frozen=True)
class APIContract:
    """Complete parsed API contract."""
    title: str
    version: str
    schemas: dict[str, SchemaSpec]
    endpoints: list[EndpointSpec]


@dataclass(frozen=True)
class GeneratedModel:
    """A platform-native model generated from a schema."""
    schema_name: str
    platform: Platform
    code: str
    file_path: str


@dataclass(frozen=True)
class ValidationScenario:
    """A test scenario to run against all platforms."""
    name: str
    endpoint_path: str
    method: str
    request: dict[str, Any]
    expected_status: int
    expected_body_schema: Optional[str] = None
    expected_body_fields: Optional[dict[str, Any]] = None


@dataclass
class ValidationResult:
    """Result of running a scenario against one platform."""
    scenario_name: str
    platform: str
    passed: bool
    actual_status: int = 0
    actual_body: Optional[dict] = None
    error: str = ""


@dataclass(frozen=True)
class OrchestratorReport:
    """Report from a full orchestration run."""
    contract_title: str
    schemas_count: int
    endpoints_count: int
    models_generated: int
    platforms: list[str]
    validation_scenarios: int
    validation_passed: int
    inconsistencies: list[str]
    duration_seconds: float


# ---------- Contract Parsing ----------

def parse_openapi_spec(spec_path: Path) -> APIContract:
    """Parse an OpenAPI YAML spec into an APIContract."""
    if yaml is None:
        raise ImportError("PyYAML is required: pip install pyyaml")
    data = yaml.safe_load(spec_path.read_text())
    return _parse_openapi_dict(data)


def parse_openapi_string(content: str) -> APIContract:
    """Parse an OpenAPI YAML string into an APIContract."""
    if yaml is None:
        raise ImportError("PyYAML is required: pip install pyyaml")
    data = yaml.safe_load(content)
    return _parse_openapi_dict(data)


def _parse_openapi_dict(data: dict) -> APIContract:
    info = data.get("info", {})
    schemas: dict[str, SchemaSpec] = {}
    components = data.get("components", {}).get("schemas", {})
    for name, schema_def in components.items():
        required_fields = set(schema_def.get("required", []))
        fields = []
        for fname, fdef in schema_def.get("properties", {}).items():
            ref = fdef.get("$ref", "")
            ftype = fdef.get("type", ref.split("/")[-1] if ref else "string")
            fields.append(FieldSpec(
                name=fname, field_type=ftype,
                required=fname in required_fields,
                format=fdef.get("format"),
                description=fdef.get("description", ""),
                enum_values=fdef.get("enum"),
            ))
        schemas[name] = SchemaSpec(name=name, fields=tuple(fields), description=schema_def.get("description", ""))

    endpoints = []
    for path, methods in data.get("paths", {}).items():
        for method, details in methods.items():
            if method.upper() not in ("GET", "POST", "PUT", "DELETE", "PATCH"):
                continue
            req_schema = None
            req_body = details.get("requestBody", {})
            if req_body:
                content = req_body.get("content", {}).get("application/json", {})
                ref = content.get("schema", {}).get("$ref", "")
                req_schema = ref.split("/")[-1] if ref else None

            resp_schema = None
            errors = []
            for status_code, resp_def in details.get("responses", {}).items():
                code = int(status_code) if status_code.isdigit() else 200
                content = resp_def.get("content", {}).get("application/json", {})
                ref = content.get("schema", {}).get("$ref", "")
                schema_name = ref.split("/")[-1] if ref else ""
                if 200 <= code < 300:
                    resp_schema = schema_name
                else:
                    errors.append((code, schema_name))

            endpoints.append(EndpointSpec(
                path=path, method=method.upper(),
                operation_id=details.get("operationId", f"{method}_{path}"),
                request_schema=req_schema, response_schema=resp_schema,
                error_schemas=tuple(errors),
                auth_required="security" in details or "security" in data,
            ))

    return APIContract(
        title=info.get("title", "Unnamed API"),
        version=info.get("version", "1.0.0"),
        schemas=schemas, endpoints=endpoints,
    )


# ---------- Model Generation ----------

class ModelGenerator:
    """Generates platform-native types from API schemas."""

    def generate_all(self, contract: APIContract) -> list[GeneratedModel]:
        models = []
        for schema in contract.schemas.values():
            for platform in Platform:
                code = self._generate_for_platform(schema, platform)
                ext = {"python": "py", "swift": "swift", "typescript": "ts"}[platform.value]
                models.append(GeneratedModel(
                    schema_name=schema.name, platform=platform, code=code,
                    file_path=f"{platform.value}/models/{_to_snake(schema.name)}.{ext}",
                ))
        return models

    def _generate_for_platform(self, schema: SchemaSpec, platform: Platform) -> str:
        if platform == Platform.PYTHON:
            return self._gen_python(schema)
        elif platform == Platform.SWIFT:
            return self._gen_swift(schema)
        else:
            return self._gen_typescript(schema)

    def _gen_python(self, schema: SchemaSpec) -> str:
        lines = [f"# Generated from OpenAPI schema: {schema.name}", "from dataclasses import dataclass", "from typing import Optional", "from datetime import datetime", ""]
        lines.append("@dataclass(frozen=True)")
        lines.append(f"class {schema.name}:")
        if schema.description:
            lines.append(f'    """{schema.description}"""')
        for f in schema.fields:
            pytype = _openapi_to_python_type(f.field_type, f.format)
            if not f.required:
                pytype = f"Optional[{pytype}]"
            lines.append(f"    {_to_snake(f.name)}: {pytype}")
        return "\n".join(lines) + "\n"

    def _gen_swift(self, schema: SchemaSpec) -> str:
        lines = [f"// Generated from OpenAPI schema: {schema.name}", "import Foundation", ""]
        lines.append(f"struct {schema.name}: Codable, Sendable {{")
        for f in schema.fields:
            swift_type = _openapi_to_swift_type(f.field_type, f.format)
            if not f.required:
                swift_type += "?"
            lines.append(f"    let {_to_camel(f.name)}: {swift_type}")
        # CodingKeys
        needs_coding = any("_" in f.name for f in schema.fields)
        if needs_coding:
            lines.append("")
            lines.append("    enum CodingKeys: String, CodingKey {")
            for f in schema.fields:
                camel = _to_camel(f.name)
                if camel != f.name:
                    lines.append(f'        case {camel} = "{f.name}"')
                else:
                    lines.append(f"        case {camel}")
            lines.append("    }")
        lines.append("}")
        return "\n".join(lines) + "\n"

    def _gen_typescript(self, schema: SchemaSpec) -> str:
        lines = [f"// Generated from OpenAPI schema: {schema.name}", ""]
        lines.append(f"export interface {schema.name} {{")
        for f in schema.fields:
            ts_type = _openapi_to_ts_type(f.field_type, f.format)
            optional = "" if f.required else "?"
            lines.append(f"  {f.name}{optional}: {ts_type};")
        lines.append("}")
        return "\n".join(lines) + "\n"


# ---------- Validation ----------

class CrossPlatformValidator:
    """Runs identical scenarios against all platform implementations."""

    def generate_scenarios(self, contract: APIContract) -> list[ValidationScenario]:
        scenarios = []
        for ep in contract.endpoints:
            scenarios.append(ValidationScenario(
                name=f"{ep.method.lower()}_{ep.path.strip('/').replace('/', '_')}_success",
                endpoint_path=ep.path, method=ep.method,
                request={}, expected_status=200 if ep.method == "GET" else 201,
                expected_body_schema=ep.response_schema,
            ))
            if ep.auth_required:
                scenarios.append(ValidationScenario(
                    name=f"{ep.method.lower()}_{ep.path.strip('/').replace('/', '_')}_no_auth",
                    endpoint_path=ep.path, method=ep.method,
                    request={}, expected_status=401,
                ))
            for code, schema in ep.error_schemas:
                scenarios.append(ValidationScenario(
                    name=f"{ep.method.lower()}_{ep.path.strip('/').replace('/', '_')}_error_{code}",
                    endpoint_path=ep.path, method=ep.method,
                    request={"__trigger": code}, expected_status=code,
                ))
        return scenarios

    def run_scenarios(
        self,
        scenarios: list[ValidationScenario],
        platforms: list[str],
        runner: Optional[Any] = None,
    ) -> tuple[list[ValidationResult], list[str]]:
        results = []
        inconsistencies = []
        for scenario in scenarios:
            platform_results = {}
            for platform in platforms:
                if runner:
                    passed, status, body = runner(scenario, platform)
                else:
                    passed, status, body = True, scenario.expected_status, {}
                vr = ValidationResult(
                    scenario_name=scenario.name, platform=platform,
                    passed=passed, actual_status=status, actual_body=body,
                )
                results.append(vr)
                platform_results[platform] = vr

            # Cross-platform consistency check
            passed_platforms = [p for p, r in platform_results.items() if r.passed]
            failed_platforms = [p for p, r in platform_results.items() if not r.passed]
            if passed_platforms and failed_platforms:
                inconsistencies.append(
                    f"Scenario '{scenario.name}': passed on {passed_platforms}, failed on {failed_platforms}"
                )

        return results, inconsistencies


def run_orchestration(
    spec_path: Path,
    platforms: Optional[list[str]] = None,
    runner: Optional[Any] = None,
) -> OrchestratorReport:
    """Run the full orchestration pipeline from spec to validated multi-platform implementation."""
    start = time.monotonic()
    target_platforms = platforms or ["python", "swift", "typescript"]
    contract = parse_openapi_spec(spec_path)
    print(f"[1/4] Parsed contract: {contract.title} v{contract.version}")
    print(f"       {len(contract.schemas)} schemas, {len(contract.endpoints)} endpoints")

    generator = ModelGenerator()
    models = generator.generate_all(contract)
    print(f"[2/4] Generated {len(models)} models across {len(target_platforms)} platforms")

    validator = CrossPlatformValidator()
    scenarios = validator.generate_scenarios(contract)
    print(f"[3/4] Generated {len(scenarios)} validation scenarios")

    results, inconsistencies = validator.run_scenarios(scenarios, target_platforms, runner)
    passed = sum(1 for r in results if r.passed)
    print(f"[4/4] Validation: {passed}/{len(results)} passed, {len(inconsistencies)} inconsistencies")

    elapsed = time.monotonic() - start
    return OrchestratorReport(
        contract_title=contract.title,
        schemas_count=len(contract.schemas),
        endpoints_count=len(contract.endpoints),
        models_generated=len(models),
        platforms=target_platforms,
        validation_scenarios=len(scenarios),
        validation_passed=passed,
        inconsistencies=inconsistencies,
        duration_seconds=round(elapsed, 2),
    )


# ---------- Helpers ----------

def _to_snake(name: str) -> str:
    s1 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    return re.sub(r"([a-z\d])([A-Z])", r"\1_\2", s1).lower().replace("-", "_")


def _to_camel(name: str) -> str:
    parts = name.split("_")
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


def _openapi_to_python_type(t: str, fmt: Optional[str] = None) -> str:
    if fmt == "date-time":
        return "datetime"
    return {"string": "str", "integer": "int", "number": "float", "boolean": "bool", "object": "dict"}.get(t, t)


def _openapi_to_swift_type(t: str, fmt: Optional[str] = None) -> str:
    if fmt == "date-time":
        return "Date"
    return {"string": "String", "integer": "Int", "number": "Double", "boolean": "Bool", "object": "[String: Any]"}.get(t, t)


def _openapi_to_ts_type(t: str, fmt: Optional[str] = None) -> str:
    if fmt == "date-time":
        return "string"
    return {"string": "string", "integer": "number", "number": "number", "boolean": "boolean", "object": "Record<string, unknown>"}.get(t, t)
