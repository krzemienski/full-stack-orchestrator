"""CLI entry point for Full-Stack Orchestrator."""

import argparse
import json
import sys
from pathlib import Path

from .core import parse_openapi_spec, ModelGenerator, CrossPlatformValidator, run_orchestration


def main():
    parser = argparse.ArgumentParser(
        prog="fullstack",
        description="3-platform build coordinator with shared API contracts",
    )
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="Run full orchestration from OpenAPI spec")
    run.add_argument("spec", help="Path to OpenAPI YAML spec")
    run.add_argument("--platforms", nargs="+", default=["python", "swift", "typescript"])

    gen = sub.add_parser("generate-models", help="Generate platform models from spec")
    gen.add_argument("spec", help="Path to OpenAPI YAML spec")
    gen.add_argument("--output", default="generated", help="Output directory")

    val = sub.add_parser("validate", help="Generate validation scenarios from spec")
    val.add_argument("spec", help="Path to OpenAPI YAML spec")

    init = sub.add_parser("init", help="Generate a sample OpenAPI spec")
    init.add_argument("--output", default="openapi.yaml", help="Output path")

    args = parser.parse_args()

    if args.command == "run":
        report = run_orchestration(Path(args.spec), platforms=args.platforms)
        print(f"\nOrchestration complete:")
        print(f"  Models: {report.models_generated}, Scenarios: {report.validation_scenarios}")
        print(f"  Passed: {report.validation_passed}, Inconsistencies: {len(report.inconsistencies)}")

    elif args.command == "generate-models":
        contract = parse_openapi_spec(Path(args.spec))
        gen = ModelGenerator()
        models = gen.generate_all(contract)
        out_dir = Path(args.output)
        out_dir.mkdir(parents=True, exist_ok=True)
        for m in models:
            p = out_dir / m.file_path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(m.code)
            print(f"  Generated {m.file_path}")

    elif args.command == "validate":
        contract = parse_openapi_spec(Path(args.spec))
        validator = CrossPlatformValidator()
        scenarios = validator.generate_scenarios(contract)
        for s in scenarios:
            print(f"  {s.name}: {s.method} {s.endpoint_path} -> expect {s.expected_status}")

    elif args.command == "init":
        sample = """openapi: "3.0.3"
info:
  title: Example API
  version: "1.0.0"
paths:
  /auth/login:
    post:
      operationId: loginUser
      security:
        - bearerAuth: []
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/LoginRequest'
      responses:
        '200':
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/AuthResponse'
        '401':
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ErrorResponse'
components:
  schemas:
    LoginRequest:
      type: object
      required: [email, password]
      properties:
        email:
          type: string
          format: email
        password:
          type: string
    AuthResponse:
      type: object
      required: [access_token, expires_at]
      properties:
        access_token:
          type: string
        expires_at:
          type: string
          format: date-time
    ErrorResponse:
      type: object
      required: [code, message]
      properties:
        code:
          type: string
        message:
          type: string
"""
        Path(args.output).write_text(sample)
        print(f"Sample spec written to {args.output}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
