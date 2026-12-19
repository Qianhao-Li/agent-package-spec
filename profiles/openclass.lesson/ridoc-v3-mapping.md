# OpenClass RIDOC 3.x course mapping

RIDOC uses the ZIP media type application/vnd.openclass.ridoc+zip and profile learning.course-package for standalone lessons and multi-lesson courses. The checked versions run from 3.0 through 3.8. The 1.0 lesson mapping has its own reference.

## Version guide

| Version | Course data |
| --- | --- |
| 3.0 | Lesson order, branches, history and document snapshots |
| 3.1 | Edited history and preserved merge roles |
| 3.2 | Explicit learning order, replay snapshots and document actions |
| 3.3 | Branch-local document cursor for undo and redo |
| 3.4 | Independent input and output states, NodeRefs and per-branch occurrences |
| 3.5 | Range proofs, replay traces and independent current branch state |
| 3.6 | Portable interactive experiments |
| 3.7 | Declarative components with content-addressed dependencies |
| 3.8 | Structured replay, cross-table calculations and named series |

Read [the teaching script guide](course-scripts.md) for the distinction between storage, causal ancestry, the current learning path and the displayed document. A course may remain at an earlier version when it uses only earlier features.

## Members and integrity

| Member | Contents |
| --- | --- |
| manifest.json | Specification version, course profile, media type and capabilities |
| package.json | Course identity, ordered lessons, branches, node order and document cursor |
| nodes/{lesson}/{node}.json | Message and response (M), document change (C), or merge (E) |
| documents/{sha256}.json | Board snapshots with structured content and display projections |
| evidence/index.json | Evidence referenced by learning nodes |
| assets/{sha256} | Addressed resource bytes |
| references/index.json and states/{sha256}.json | Independent document states and node references, available since 3.4 |
| range-proofs/{sha256}.json and range-traces/{sha256}.json | Replay proofs and traces, available since 3.5 |
| integrity/checksums.json | Complete map of SHA-256 digests of all other members, plus the archive revision |

The revision is the SHA-256 of the checksum map encoded as compact UTF-8 JSON with sorted keys. Hashes cover original member bytes. Validate safe member paths, archive limits, member coverage, history references and resource identities before conversion.

## Board resources

RIDOC 3.6 introduces interactive Board artifacts. A structured interactiveVisualBlock references its artifact by artifactHash. Version 3.7 adds declarative artifact version 1.2 and retains its exact viewer, media, and datasets as content-addressed dependencies. Every referenced digest resolves within the archive. Stable component identity and the saved initial state travel with the course. Consumer interaction state is ephemeral.

Readers open assets as inert data. An interactive reader mounts a visual in an isolated viewer after the course has been validated. Asset hashes verify identity and integrity. Consumer authorization governs external sources and model calls.

## Agent Package projection

The converter retains original members with their RIDOC paths in artifact metadata. The openclass.lesson descriptor keeps a primary lesson and board for existing consumers. The optional course object records the RIDOC version, revision, and ordered lesson identities and current boards. Each stored live node produces one observable event linked to its original member. The separate learning_scripts index selects the ordered event IDs and withdrawn Board changes of each current branch. For a branch occurrence, after_state_ref describes the applied Board. A node's output_state_ref describes its original result. A converter preserves all branches and the independent states, proofs, traces, and Board resources without executing them.

The profile represents portable course data. Continuing a lesson or rendering an interactive Board requires an installed consumer that implements the course and resource contracts.

### Measurement bindings

A structured block can carry a stable `blockId`. A version 1 `tableBinding` on a chart identifies its native table, field cell, orientation, unit, and pairs of label and value cell IDs. Names, numeric values and array indices are display data. References resolve inside that document snapshot. A `dataFormula` on a derived cell identifies its two input cells, a difference or percent change, and output precision. A `dataReview` records which inputs were checked for an explanation or activity. A `bindingStatus` of `review` requests another content review. A `snapshot` displays the last saved value.

A version 2 `tableBinding` links the same cell IDs to a reviewed literal OpenUI record column. It uses row orientation and a `record` object with the declaration name (`array`), row label property (`label`) and numeric property (`value`). Each source row has a unique label and a stable value cell. A compatible editor verifies the complete old column before replacing the corresponding literals. Missing, ambiguous or independently replaced data stays available as a snapshot. Readers can replay the immutable component resource without editing the binding. The converter preserves both versions and reports unresolved references without executing the course program.


Original RIDOC members and their hashes survive conversion. The conversion report counts uniquely resolved bindings across distinct current boards. Unknown versions, missing cells and duplicate targets contribute to the unresolved count. A report counts references and preserves the available snapshot. Rendering, recalculation, and learning assessment belong to the course consumer.

RIDOC 3.8 supports selective History replay of structured boards. A version 3 range trace tracks each top-level object, individual table cells, the contents of a paragraph, and the assignment of a missing block locator. A saved component ID identifies its original chart across changes to its resource hash. Deleting or inserting rows without a reliable row or cell identity can conservatively cover that table. An independent paragraph remains separately reversible. Root document properties and discontinuous histories retain their full original-state checks.

The writer selects version 3.8 when saving a structured replay. Opening an earlier course preserves its file version. Readers validate version 2 lineage with the original compiler and version 3 lineage with the structured compiler. Both store the identities and hashes needed to verify replay against the original snapshots. Deleted parents may remain as same-lesson tombstones in the reference index, with no new history event.

## Cross-table data in RIDOC 3.8

A version 3 `tableBinding` records a list of ECharts series. Each entry contains the existing or assigned series `id` and a version 1 `source` with its own table, unit, header and ordered label/value cell pairs. The cell identifiers carry the correspondence across differently sorted tables. Editors verify the former series and its category axis before regenerating data. If a source disappears, compatible series on that axis can continue. The `snapshots` field names the frozen series and `bindingStatus: partial` identifies the mixed view. A shared axis with conflicting labels retains the saved categories.

A version 2 `dataFormula` belongs to its output cell and table. It declares a unit, decimal places, an operation and an ordered list of operands with `table`, `cell` and `unit`. Supported operations are sum, mean, product, difference (second minus first), ratio (first divided by second), and percent change from the first reading to the second. Calculations run in dependency order. Cycles, missing sources, changed units, incompatible manual results and division by zero preserve visible snapshots. Unaffected outputs continue to update.

A version 2 `dataReview` contains independent entries for a passage or a particular question. Each entry binds its sources, reviewed reading fingerprint and, for questions, question identity and content fingerprint. A pending entry carries the current decision fingerprint and readable source values. Confirmation applies to that one entry at the observed source revision. Unresolved inputs keep the review open. The converter reports active series, snapshots, formulas, unresolved references and pending reviews without executing course code.

## Selected course material

A message can carry a version 1 `decision_metadata.course_references` annotation.
Its `items` contain 1–12 pointers within the same Lesson. Each has a `node_id`,
a `part` (question, answer, exchange or document) and a lowercase SHA-256 `digest`.
The optional `relation` defaults to `quotes`. A learner can select `uses` for a premise
or `replaces` for a replacement in the receiving path. `recalled` identifies earlier
material retrieved for the turn. Reading order alone establishes no semantic relationship.

Question and answer ranges use zero-based Unicode code point offsets with an exclusive
`end`. Hash the entire original field as UTF-8 before slicing. For an exchange, hash
the UTF-8 concatenation of the two lowercase hex field digests in question–answer order.
For a document, use its original C after-document reference. Whole-node pointers have
no offsets (or both zero). An unavailable target remains a historical reference. A converter
preserves the original bytes, resolves only the indicated Lesson member and reports
availability in the event details. The annotation is optional for all supported 3.x
archives. Unknown annotation versions can be preserved without interpreting them.

### Editable sections and reusable styles

Preserve the entire snapshot, including optional layout attributes and style templates. An absent
field keeps its original meaning. Do not add null defaults to existing hashed members or rebuild
the document from text. Page settings supply the initial column count and optional
`column_gap_mm` (0 through 40). On each top-level block, `sectionColumns` (1 or 2) starts a
continuous section. The new count remains active until the next section. A true `spanColumns`
uses the full width for just this block. `breakBefore` requests a column or page break.
`guardLines` enables widow and orphan control. These attributes do not introduce extra nodes.

Optional `page_settings.style_templates` contains named, reusable style steps. Keep these as
data. Applying them requires a separate action in an editor that validates properties, target
scope and values. Conversion never executes steps or interprets them as markup. The conversion
report summarizes optional layout features of distinct current documents under `document_layout`.
Earlier revisions remain in the original preserved archive members.
