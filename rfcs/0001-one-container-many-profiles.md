# RFC 0001: One container, many profiles

- Status: Accepted for 0.1-draft
- Date: 2026-07-27

## Decision

The project defines one `.agentpkg` physical format and one Core schema. Domain formats are profiles, not new archive extensions.

The existing OpenClass `.ridoc` format becomes a legacy input and maps to the `openclass.lesson` profile. New package capabilities are added to `.agentpkg`, not to a parallel RIDOC specification.

## Consequences

- All consumers share archive safety, integrity, event, artifact, and disclosure behavior.
- A generic consumer can inspect unknown profiles without understanding their domain.
- Domain applications keep their semantics in adapters.
- Existing RIDOC files require a compatibility converter and remain importable.
