# RIDOC v1 compatibility mapping

Legacy `.ridoc` remains a supported import source. A converter maps it to `.agentpkg` with profile `openclass.lesson`.

| RIDOC v1 member | Agent Package representation |
| --- | --- |
| `manifest.json` | `agent-package.json` plus profile descriptor |
| `events.jsonl` | declared observable event log |
| history graph and lineage | history artifact and branch/checkpoint events |
| board snapshot/document | lesson document artifact |
| evidence index | source artifacts and evidence metadata |
| embedded cited pages | source artifacts with physical page metadata |
| board assets | embedded artifacts |
| checksum index | `checksums.sha256` |

RIDOC import warnings become disclosure omissions or verification findings. RIDOC identifiers are retained as origin metadata while new package, task, artifact, and event identifiers are assigned where necessary.

The conversion MUST NOT claim complete tool history, environment reproduction, or project delivery when those records were never present in RIDOC.

The reference converter is intentionally external to OpenClass:

```bash
agentpkg convert-ridoc lesson.ridoc -o lesson.agentpkg
agentpkg profiles lesson.agentpkg
```

It validates RIDOC paths, sizes, executable suffixes, history, contiguous events, source-page indexes, and the original checksum set before conversion. The output preserves raw RIDOC manifest, event log, and integrity report as declared artifacts alongside the normalized Agent Package representation.
