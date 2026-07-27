# Profiles 0.1-draft

Profiles specialize Agent Package Core for a domain or product integration.

## Rules

A profile:

1. MUST have an `id` and version.
2. MUST document additional required fields, artifacts, events, and capabilities.
3. MUST NOT weaken Core integrity or archive safety requirements.
4. MUST define how completeness is evaluated under each permitted disclosure level.
5. SHOULD provide a machine-readable schema and valid/invalid fixtures.
6. SHOULD define behavior for consumers that understand Core but not the profile.

Profile-specific metadata SHOULD live under:

```text
profiles/<profile-id>/
```

The profile descriptor path is declared in `agent-package.json` and is integrity-protected like every other archive member.

## Unknown profiles

A Core consumer MUST preserve unknown profile metadata and MAY expose it as inert files. It MUST NOT auto-execute an adapter downloaded from the package.

## Multiple profiles

A package MAY declare multiple profiles. It is profile-complete only if every declared profile passes. Conflicting profile requirements make the package invalid for the combined profile set.

## Profile adapters

Applications SHOULD use an adapter registry instead of embedding product- or subject-specific branches in the Core parser:

```text
Core parser
└── Profile adapter registry
    ├── openclass.lesson
    └── third-party.profile
```

Adapters receive only a package that has already passed Core safety and integrity validation.

The generic registry contract and trust boundary are specified in [`adapters.md`](adapters.md).
