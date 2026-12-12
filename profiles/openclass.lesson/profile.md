# OpenClass Lesson Profile 0.1-draft

Profile ID: `openclass.lesson`

This profile represents a replayable, editable, continuable, and forkable OpenClass lesson inside an `.agentpkg` archive.

## Required capabilities

```text
events.observable
openclass.lesson.document
openclass.lesson.history
openclass.lesson.replay
```

Packages that advertise continuation or forking additionally declare:

```text
continuation.supported
state.branch
```

## Descriptor

The profile declaration points to `profiles/openclass.lesson/profile.json`. The descriptor conforms to `profile.schema.json` and identifies:

- lesson identity and title;
- conversation event stream;
- current board/document artifact;
- history graph artifact;
- optional checkpoint, evidence, cited-page, and asset artifacts;
- replay, continuation, and fork capabilities.

The optional course object identifies a complete ordered RIDOC 3.x course and each lesson's current board. See the [course mapping](ridoc-v3-mapping.md).

## Teaching script index

A converted 3.x descriptor MAY include `learning_scripts` at the top level. Its absence keeps older descriptors valid. When present, there MUST be one entry for each course lesson in course order. Each entry has:

| Field | Meaning |
| --- | --- |
| `lesson_id` | Lesson identity in `course.lessons` |
| `branch` | That lesson's selected branch |
| `event_ids` | Unique event IDs in branch learning order, starting with the initial C |
| `withdrawn_event_ids` | Ordered subset of C changes withdrawn by the Board cursor |

Each referenced event MUST identify a retained node in this lesson through `details.lesson_id`, `details.node_id`, `details.kind` and `details.artifact_id`. The full log follows the stored lesson and node order. The script can reorder and select entries without duplicating events. Opening the script MUST preserve the other branches and the complete original evidence. See [teaching scripts](course-scripts.md) for the selection algorithm and examples.

## Evidence

Referenced learning sources are artifact entries with role `source`. Evidence metadata SHOULD retain source identity, content hash, physical page range, and the events or document artifacts that used it.

Authorized cited pages MAY be embedded as full-page image artifacts. The whole original source is not required when the cited pages and source identity are sufficient for the declared disclosure policy.

## Consumer behavior

A generic Agent Package consumer displays the package as inert data. A consumer of this profile validates Core first and uses an installed lesson adapter. Native OpenClass import accepts the original RIDOC. Profile validation by itself does not establish native upload support for an Agent Package.

Opening the package does not call a model. Continuing the lesson may call a currently configured model after explicit user action.
