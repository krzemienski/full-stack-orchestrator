# Full-Stack Orchestrator

> Coordinating Python backend, SwiftUI iOS, and React web implementation with shared API contracts and synchronized validation.

Three platforms, one session. A shared OpenAPI spec drives parallel agent implementation across Python (FastAPI), SwiftUI, and React TypeScript. Cross-platform model generation eliminates serialization bugs at the boundary. Synchronized validation runs identical scenarios against all three clients. Result: 3-platform auth implementation in 14 hours versus 4 days sequential, with zero cross-platform serialization bugs.

## Architecture

```mermaid
graph TD
    SPEC[OpenAPI Spec<br/>Single Source of Truth] --> ORCH[Orchestrator Agent]
    ORCH --> BE[Backend Agent<br/>Python / FastAPI]
    ORCH --> IOS[iOS Agent<br/>Swift / SwiftUI]
    ORCH --> WEB[Web Agent<br/>TypeScript / React]

    SPEC --> MODELS[Shared Model<br/>Generator]
    MODELS --> BE_M[Python Pydantic<br/>Models]
    MODELS --> IOS_M[Swift Codable<br/>Structs]
    MODELS --> WEB_M[TypeScript<br/>Interfaces]

    BE_M --> BE
    IOS_M --> IOS
    WEB_M --> WEB

    BE --> VAL[Validation Runner<br/>Same Scenarios x3]
    IOS --> VAL
    WEB --> VAL

    VAL -->|Pass| DONE[Ship]
    VAL -->|Fail| ORCH
```

## Quick Start

```bash
pip install -e .
fullstack generate-models --spec openapi.yaml --output ./generated
fullstack validate --spec openapi.yaml --targets backend,ios,web
```

## Usage

```python
from full_stack_orchestrator.core import (
    SpecParser, ModelGenerator, ValidationRunner, PlatformTarget
)

# Parse the OpenAPI spec
spec = SpecParser.load("openapi.yaml")

# Generate platform-native models from the same schema
generator = ModelGenerator(spec)
generator.emit_python("generated/python/models.py")
generator.emit_swift("generated/swift/Models.swift")
generator.emit_typescript("generated/typescript/models.ts")

# Run synchronized validation across all platforms
runner = ValidationRunner(spec=spec)
results = await runner.validate_all(
    targets=[
        PlatformTarget(name="backend", url="http://localhost:8000"),
        PlatformTarget(name="ios", url="http://localhost:8001"),
        PlatformTarget(name="web", url="http://localhost:3000"),
    ],
    scenarios=runner.scenarios_from_spec(),
)

for name, platform_results in results.items():
    passed = sum(1 for r in platform_results if r.passed)
    print(f"{name}: {passed}/{len(platform_results)} passed")
```

## Key Numbers

| Metric | Sequential (before) | Orchestrated (after) |
|--------|--------------------|--------------------|
| Total elapsed time | 4 days | 14 hours |
| Cross-platform serialization bugs | 3 | 0 |
| Time debugging format mismatches | ~6 hours | 0 |
| Validation scenarios | Manual curl | 12 automated, 3 platforms |

## From the Blog

This is the companion repo for [Agentic Development #18: Three Platforms, One Session](https://agenticdevelopment.com/posts/post-18-full-stack-orchestration).

## License

MIT
