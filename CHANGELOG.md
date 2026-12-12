# Changelog

## Unreleased

- Support RIDOC 3.0–3.8 in the OpenClass course converter and profile.
- Document independent document states, range proofs, and content-addressed Board visual resources.
- Preserve the current board of every lesson and the original course members in converted packages.
- Add `inspect-ridoc` for RIDOC 3.x, opt-in lesson text and a validated, optional teaching script index in converted `openclass.lesson` packages. Older descriptors stay readable.
- Resolve the applied Board from branch occurrences, preserve deleted references without making them events, and check C0, M completeness, branch order and state ownership.
- Verify synthetic 3.0–3.8 courses using Studio bcc80f85, the OpenClass platform reader at 625a4429 and the reference converter. Isolated import, save, reopen, current Board and script comparisons passed. Checked synthetic interactive teaching, data bindings and selective History fixtures for resource and original-member preservation. These checks used local readers.

## 0.1.0a2 - 2026-07-27

- Add a generic installed Profile adapter registry and bounded read-only package view.
- Add the `openclass.lesson` validation adapter without modifying OpenClass.
- Add a loss-aware RIDOC v1 reader and `.ridoc` to `.agentpkg` converter.
- Preserve RIDOC history, snapshots, evidence, cited pages, assets, raw normalized events, warnings, and original integrity report.
- Add real-format conversion, tampering, version, unknown-profile, unsupported-version, and adapter-reference tests.

## 0.1.0a1 - 2026-07-27

- Define the Agent Package Core 0.1-draft ZIP contract.
- Define observable ordered events, profiles, disclosure, integrity, and safe opening.
- Add JSON Schemas for package manifests and events.
- Add a streaming Python reference CLI for pack, validate, inspect, and unpack.
- Add algorithm-task and OpenClass lesson examples.
- Define the `openclass.lesson` profile and legacy RIDOC v1 mapping.
- Add conformance coverage for tampering, traversal, duplicates, event ordering, accidental files, unknown profiles, and overwrite safety.
