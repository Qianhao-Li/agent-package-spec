# Contributing

Agent Package is an early draft. Issues should describe a portable capability, content shape, data contract, security requirement, or adapter boundary rather than a single product example.

## Changes to Core

Core changes require:

1. a use case that remains valid across unrelated task domains;
2. a normative specification update;
3. a JSON Schema or validator update when machine-checkable;
4. valid and invalid conformance coverage;
5. compatibility notes.

Domain-specific requirements belong in a profile. Product integration code belongs in an adapter.

## Development

```bash
python -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/ruff check .
.venv/bin/pytest
```

All changes are expected to preserve inert opening, explicit disclosure, safe paths, bounded resource use, and fail-closed integrity validation.
