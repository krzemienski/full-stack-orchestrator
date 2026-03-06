#!/usr/bin/env python3
"""Basic usage of full-stack-orchestrator.

Demonstrates 3-platform build coordination from a single OpenAPI spec:
1. Parse an OpenAPI YAML spec
2. Generate platform-native models (Python, Swift, TypeScript)
3. Create cross-platform validation scenarios
4. Run synchronized validation
5. Execute the full orchestration pipeline
"""

from pathlib import Path
from full_stack_orchestrator.core import (
    CrossPlatformValidator,
    ModelGenerator,
    parse_openapi_string,
    run_orchestration,
)


EXAMPLE_SPEC = """
openapi: "3.0.3"
info:
  title: "Task Manager API"
  version: "1.0.0"
  description: "A simple task management API for demonstrating cross-platform generation"

paths:
  /tasks:
    get:
      operationId: listTasks
      responses:
        "200":
          description: "List of tasks"
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/TaskList"
    post:
      operationId: createTask
      requestBody:
        content:
          application/json:
            schema:
              $ref: "#/components/schemas/CreateTaskRequest"
      responses:
        "201":
          description: "Task created"
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/Task"
        "422":
          description: "Validation error"
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/ErrorResponse"
      security:
        - bearerAuth: []

  /tasks/{task_id}:
    get:
      operationId: getTask
      responses:
        "200":
          description: "Task details"
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/Task"
        "404":
          description: "Not found"
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/ErrorResponse"

components:
  schemas:
    Task:
      description: "A task in the system"
      required:
        - id
        - title
        - status
        - created_at
      properties:
        id:
          type: string
          format: uuid
        title:
          type: string
        description:
          type: string
        status:
          type: string
          enum: [pending, in_progress, completed]
        created_at:
          type: string
          format: date-time

    CreateTaskRequest:
      required:
        - title
      properties:
        title:
          type: string
        description:
          type: string

    TaskList:
      properties:
        tasks:
          type: array
        total:
          type: integer

    ErrorResponse:
      required:
        - code
        - message
      properties:
        code:
          type: integer
        message:
          type: string

  securitySchemes:
    bearerAuth:
      type: http
      scheme: bearer

security:
  - bearerAuth: []
"""


def main() -> None:
    # --- 1. Parse the OpenAPI spec ---
    print("=== Parsing OpenAPI Spec ===\n")
    contract = parse_openapi_string(EXAMPLE_SPEC)
    print(f"API: {contract.title} v{contract.version}")
    print(f"Schemas: {len(contract.schemas)}")
    for name, schema in contract.schemas.items():
        fields = ", ".join(f.name for f in schema.fields)
        print(f"  {name}: [{fields}]")
    print(f"Endpoints: {len(contract.endpoints)}")
    for ep in contract.endpoints:
        auth = " (auth)" if ep.auth_required else ""
        print(f"  {ep.method} {ep.path}{auth} -> {ep.response_schema or 'none'}")

    # --- 2. Generate platform-native models ---
    print("\n=== Model Generation ===\n")
    generator = ModelGenerator()
    models = generator.generate_all(contract)
    print(f"Generated {len(models)} models across 3 platforms:\n")

    # Show one example per platform
    for platform_name in ["python", "swift", "typescript"]:
        example = next(m for m in models if m.platform.value == platform_name and m.schema_name == "Task")
        print(f"--- {platform_name.upper()}: {example.file_path} ---")
        print(example.code)

    # --- 3. Generate validation scenarios ---
    print("=== Validation Scenarios ===\n")
    validator = CrossPlatformValidator()
    scenarios = validator.generate_scenarios(contract)
    print(f"Generated {len(scenarios)} scenarios:")
    for s in scenarios:
        print(f"  {s.name}: {s.method} {s.endpoint_path} -> expect {s.expected_status}")

    # --- 4. Run cross-platform validation ---
    print("\n=== Cross-Platform Validation ===\n")
    platforms = ["python", "swift", "typescript"]
    results, inconsistencies = validator.run_scenarios(scenarios, platforms)
    passed = sum(1 for r in results if r.passed)
    print(f"Results: {passed}/{len(results)} passed")
    if inconsistencies:
        print("Inconsistencies:")
        for inc in inconsistencies:
            print(f"  {inc}")
    else:
        print("No cross-platform inconsistencies detected.")

    # --- 5. Save spec for full pipeline run ---
    print("\n=== Full Orchestration ===\n")
    spec_path = Path("example_spec.yaml")
    spec_path.write_text(EXAMPLE_SPEC)

    report = run_orchestration(spec_path)
    print(f"Contract: {report.contract_title}")
    print(f"Schemas: {report.schemas_count}")
    print(f"Endpoints: {report.endpoints_count}")
    print(f"Models generated: {report.models_generated}")
    print(f"Platforms: {report.platforms}")
    print(f"Validation: {report.validation_passed}/{report.validation_scenarios}")
    print(f"Inconsistencies: {len(report.inconsistencies)}")
    print(f"Duration: {report.duration_seconds:.2f}s")

    # Cleanup
    spec_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
