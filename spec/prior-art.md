# Prior art and interoperability

Agent Package 0.1-draft reuses established ideas while defining an operational contract for interactive AI agent deliveries.

## RO-Crate

[RO-Crate](https://www.researchobject.org/ro-crate/specification.html) organizes file-based data and contextual metadata and supports domain profiles. Agent Package adopts the one-Core/many-profiles approach and intends to provide a loss-aware metadata mapping. Core 0.1 is not yet an RO-Crate profile and does not claim RO-Crate conformance.

## Workflow Run RO-Crate

[Workflow Run RO-Crate](https://www.researchobject.org/workflow-run-crate/) records workflow and tool executions, inputs, outputs, and provenance at different levels of detail. Agent Package adds interactive messages, delegated agents, disclosure-aware observable events, checkpoints, branches, continuation declarations, and product adapters.

## W3C PROV

[W3C PROV-O](https://www.w3.org/TR/prov-o/) provides the Entity, Activity, and Agent provenance model. Agent Package artifacts, events, and actors are designed to admit a future deterministic mapping to those concepts.

## BagIt

[RFC 8493 BagIt](https://www.rfc-editor.org/rfc/rfc8493.html) defines reliable transfer of arbitrary payloads using manifests. Agent Package uses a simpler ZIP-native checksum manifest in 0.1. A future serializer may offer strict BagIt wrapping without changing Core semantics.

## in-toto attestations

[in-toto Attestation Framework](https://github.com/in-toto/attestation) binds authenticated metadata to software artifacts. Agent Package 0.1 keeps signatures outside Core but permits integrity-protected attestation artifacts and leaves room for a future standard envelope.

## Non-goal

Agent Package does not replace these specifications. It defines the missing portable delivery contract between an interactive task request, observable agent work, project artifacts, verification, and resumable product state.
