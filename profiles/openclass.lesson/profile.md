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

## Evidence

Referenced learning sources are artifact entries with role `source`. Evidence metadata SHOULD retain source identity, content hash, physical page range, and the events or document artifacts that used it.

Authorized cited pages MAY be embedded as full-page image artifacts. The whole original source is not required when the cited pages and source identity are sufficient for the declared disclosure policy.

## Consumer behavior

A generic Agent Package consumer displays the package as inert data. OpenClass validates Core first, then dispatches this profile to an installed lesson adapter. Import produces an independent lesson history; it does not overwrite the original package.

Opening the package does not call a model. Continuing the lesson may call a currently configured model after explicit user action.
