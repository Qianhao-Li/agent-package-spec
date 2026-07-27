# Agent Package Core 0.1-draft

## 1. Scope

Agent Package Core defines a portable archive for an AI-assisted task or project. It standardizes package identity, ordered observable activity, embedded and referenced artifacts, verification evidence, disclosure, and integrity. Domain semantics belong in profiles.

The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHOULD**, **SHOULD NOT**, and **MAY** are to be interpreted as normative requirements.

## 2. Media type and extension

- File extension: `.agentpkg`
- Provisional media type: `application/vnd.agentpkg+zip`
- Container encoding: ZIP
- Core version in this draft: `0.1-draft`

The extension is a convenience. A consumer MUST validate the archive and `agent-package.json`; it MUST NOT trust the extension or media type alone.

## 3. Required archive members

Every package MUST contain exactly one regular file at each path:

```text
agent-package.json
checksums.sha256
```

An event log is optional in Core and can be required by a profile. When present, its path is declared by `event_log.path`.

All other regular files MUST be integrity-protected by `checksums.sha256`. Directory entries are not semantically significant.

## 4. Manifest

`agent-package.json` MUST be UTF-8 JSON and conform to `package.schema.json`.

Required top-level members are:

| Member | Meaning |
| --- | --- |
| `format` | Constant `agentpkg` |
| `spec_version` | Core version used by the producer |
| `package_id` | Stable identifier for this package instance |
| `created_at` | RFC 3339 creation timestamp |
| `profiles` | Declared profile identifiers and versions |
| `capabilities` | Machine-readable capabilities actually carried |
| `task` | Task identity and human-facing description |
| `artifacts` | Embedded or externally referenced task resources |
| `disclosure` | Export/redaction policy applied to this package |
| `integrity` | Integrity manifest declaration |

Unknown members MUST be preserved by tools that rewrite a package unless a user explicitly requests their removal.

## 5. Task

`task` identifies the task represented by the archive. Core requires an `id` and `title`. A producer MAY include the original request, acceptance criteria, status, and parent task identifiers.

A task package represents an observed run or delivery, not a promise that the task can be reproduced on every consumer.

## 6. Artifacts

An artifact describes an input, output, intermediate result, snapshot, report, log, source, or embedded package.

An embedded artifact MUST declare `path`. A referenced artifact MUST declare `uri`. An artifact MAY declare both when the embedded bytes are a frozen copy of an external resource.

For embedded artifacts, a valid package MUST provide:

- a safe canonical relative path;
- `sha256` matching the embedded bytes;
- `size_bytes` matching the embedded bytes.

Artifact roles are extensible strings. Core roles include:

```text
input
source
intermediate
final
report
test
log
snapshot
embedded_package
```

Profiles MAY define additional roles without changing Core.

## 7. Capabilities

Capabilities describe what the package actually supports. They MUST NOT advertise operations that cannot be completed from the included or explicitly referenced state.

Recommended Core capability identifiers include:

```text
events.observable
artifacts.final
artifacts.intermediate
verification.recorded
state.checkpoint
state.branch
continuation.supported
```

A consumer MUST treat unknown capabilities as opaque identifiers.

## 8. Profiles

Profiles add requirements while preserving Core validity. Each profile declaration contains:

- `id`: globally meaningful profile identifier;
- `version`: profile version;
- optional `descriptor`: safe archive path to profile-specific metadata.

A generic consumer can validate and inspect Core without understanding every profile. It MUST preserve unknown profile declarations and files. It MUST NOT claim profile-specific continuation or replay support for an unknown profile.

## 9. Ordering and time

Event order is defined by integer `seq`, not by timestamps. Timestamps are descriptive and may be missing, imprecise, or produced by clocks with different offsets.

## 10. Completeness and validity

A package is **Core-complete** when all Core-required members exist and every declared embedded artifact is present.

A package is **profile-complete** when it is Core-complete and meets every requirement of each declared profile.

A package is **valid** when it is complete for the requested validation level, schemas pass, archive safety requirements pass, and every declared checksum matches.

Completeness is evaluated relative to `disclosure`. Redaction does not make a package invalid when the omission is explicitly declared and the active profile permits it.

## 11. Execution boundary

Opening, inspecting, validating, or unpacking a package MUST NOT execute included code, install dependencies, invoke tools, fetch remote resources, restore credentials, or contact external services.

Execution and continuation are separate, explicit consumer operations governed by user authorization and profile-specific adapters.

## 12. Compatibility

Consumers MUST reject unsupported major versions. Consumers SHOULD accept unknown optional members in a supported version and preserve them on rewrite.

The `0.1-draft` identifier is pre-stable. Compatibility is not guaranteed until `1.0`.
