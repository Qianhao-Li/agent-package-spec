# Observable Event Stream 0.1-draft

## Purpose

The event stream records observable task activity in a replayable order. It is an audit and state-transfer mechanism, not a record of hidden model chain-of-thought.

## Encoding

The default event log is UTF-8 JSON Lines. Each non-empty line contains exactly one JSON object conforming to `event.schema.json`.

Events MUST be ordered by strictly increasing `seq`. Core validation requires the first event to use `seq: 1` and subsequent events to be contiguous.

## Required fields

| Field | Meaning |
| --- | --- |
| `seq` | Stable replay order |
| `id` | Unique event identifier within the package |
| `type` | Extensible event type |
| `actor` | User, agent, tool, or system actor identifier |

Events MAY reference artifacts, parent events, timestamps, status, public messages, or structured details.

## Core event vocabulary

```text
task.received
task.completed
message.created
agent.started
agent.delegated
tool.started
tool.completed
tool.failed
artifact.created
artifact.modified
artifact.removed
verification.started
verification.completed
checkpoint.created
branch.created
redaction.applied
```

The vocabulary is open. Profile-specific events SHOULD use a stable namespace such as `openclass.board.snapshot`.

## Sensitive values

Tool arguments and outputs MAY contain credentials or unrelated private data. Producers MUST apply the declared disclosure policy before packaging. A redacted event SHOULD preserve its identity, type, actor, order, and omission reason when safe to do so.

## Replay

Deterministic replay means reading stored results in `seq` order. It does not require re-running a model or tool. Re-execution is a separate capability and MUST NOT be inferred from the presence of an event log.
