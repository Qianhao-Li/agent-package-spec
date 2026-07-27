# Roadmap

## 0.1-draft: portable Core

- [x] One `.agentpkg` container and profile mechanism
- [x] Observable ordered event stream
- [x] Embedded and referenced artifact model
- [x] Disclosure and omission declarations
- [x] SHA-256 integrity manifest
- [x] Safe streaming pack, validate, inspect, and unpack CLI
- [x] Core conformance tests and examples
- [x] `openclass.lesson` profile draft

## 0.2-draft: compatibility and application adapters

- [ ] Loss-aware RIDOC v1 to `openclass.lesson` converter
- [ ] Generic profile adapter registry contract
- [ ] OpenClass `.agentpkg` importer and read-only package viewer
- [ ] OpenClass `.agentpkg` lesson exporter
- [ ] Replay, continuation, and fork conformance fixtures
- [ ] Artifact-level source range and cited-page schema

## 0.3-draft: ecosystem interoperability

- [ ] W3C PROV mapping
- [ ] RO-Crate metadata/profile mapping
- [ ] Optional in-toto attestation profile
- [ ] Cross-implementation conformance runner
- [ ] Version negotiation and upgrade rules

## Stable release criteria

- Two independent readers validate the same fixtures.
- At least two unrelated task profiles use the Core without subject-specific branches.
- OpenClass imports legacy RIDOC and native `.agentpkg` lessons without history loss.
- Security review covers traversal, resource exhaustion, active content, secret handling, and remote references.
