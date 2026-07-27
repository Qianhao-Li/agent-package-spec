# Agent Package Specification

`agentpkg` is an open, product-neutral package format for delivering an AI agent task together with its observable execution record, inputs, outputs, verification evidence, and resumable state.

Status: **0.1-draft**. The format is experimental and may change before the first stable release.

## One container, many profiles

Every package uses the `.agentpkg` extension and the same Core contract. Profiles add requirements for a domain without creating another physical format.

Examples:

- a software task can include source code, tests, build reports, and tool events;
- a research task can include datasets, notebooks, figures, and provenance;
- an OpenClass lesson uses the `openclass.lesson` profile for conversations, board state, evidence, replay, continuation, and forks.

Legacy `.ridoc` files remain importable, but their durable meaning moves to the `openclass.lesson` profile.

## Package shape

```text
example.agentpkg
├── agent-package.json
├── checksums.sha256
├── events/
│   └── events.jsonl
├── artifacts/
├── sources/
├── verification/
└── profiles/
```

The archive is inert data. Consumers MUST NOT execute scripts, install dependencies, follow remote references, or restore credentials merely because a package was opened.

## Repository map

- [`spec/core.md`](spec/core.md): container and manifest contract
- [`spec/events.md`](spec/events.md): ordered observable event stream
- [`spec/profiles.md`](spec/profiles.md): profile declaration and extension rules
- [`spec/adapters.md`](spec/adapters.md): installed adapter registry and trust boundary
- [`spec/integrity.md`](spec/integrity.md): hashes, completeness, and validation
- [`spec/privacy.md`](spec/privacy.md): disclosure and redaction semantics
- [`spec/security.md`](spec/security.md): safe archive handling
- [`spec/prior-art.md`](spec/prior-art.md): relationship to existing open specifications
- [`src/agentpkg/schemas`](src/agentpkg/schemas): machine-readable JSON Schemas
- [`profiles/openclass.lesson`](profiles/openclass.lesson): OpenClass lesson profile and RIDOC mapping
- [`examples`](examples): source directories used to build example packages
- [`conformance`](conformance): valid and invalid fixtures

## Reference CLI

```bash
python -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'

.venv/bin/agentpkg pack examples/algorithm-task -o algorithm-task.agentpkg
.venv/bin/agentpkg validate algorithm-task.agentpkg
.venv/bin/agentpkg inspect algorithm-task.agentpkg
.venv/bin/agentpkg unpack algorithm-task.agentpkg -o unpacked-task
.venv/bin/agentpkg profiles openclass-lesson.agentpkg
.venv/bin/agentpkg convert-ridoc lesson.ridoc -o lesson.agentpkg
```

`convert-ridoc` validates RIDOC v1 independently, preserves its history, snapshots, normalized events, evidence, cited pages, assets, warnings, and original integrity report, then emits a Core-valid and `openclass.lesson` Profile-valid `.agentpkg`. It does not import into or modify OpenClass.

## Design boundaries

The Core records observable facts, not private chain-of-thought. A package can include messages, tool inputs and outputs, explicit decisions, file changes, checkpoints, and verification results. Secrets and restricted source bytes must be omitted or redacted while their omission remains declared.

“Complete” means complete for the declared profile and disclosure policy. It never means that a producer may silently export credentials, unrelated private files, or hidden model reasoning.

## 中文说明

`.agentpkg` 是一个面向所有 AI Agent 任务的开放交付包格式。它把任务要求、可观察执行过程、输入资料、最终文件、测试结果、来源关系和继续执行状态放在同一个可校验文件中。OpenClass 课程通过 `openclass.lesson` Profile 表达，不再需要长期维护第二套物理格式。

## License

Apache-2.0.
