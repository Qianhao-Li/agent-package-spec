# Profile adapter registry 0.1-draft

Profile adapters give a consumer domain behavior without adding product branches to the Core parser.

## Trust boundary

Adapters are installed by the consumer. An `.agentpkg` archive can declare a profile but MUST NOT provide executable adapter code that is automatically loaded. Every adapter receives an inert, Core-validated, bounded `PackageView`.

## Adapter contract

An adapter declares:

- one profile id;
- supported profile versions;
- a validation function that reads bounded package members and returns profile findings.

The registry returns one of four states for each declared profile:

```text
valid
invalid
unsupported
unknown
```

Unknown profiles do not invalidate Core. They prevent a consumer from claiming profile-complete support.

## Product integration

Applications register adapters explicitly at startup. Core remains unaware of OpenClass, software development, research, or any other product/domain semantics.
