# OpenClass RIDOC 3.x course mapping

RIDOC uses the ZIP media type application/vnd.openclass.ridoc+zip and profile learning.course-package for standalone lessons and multi-lesson courses. The checked versions run from 3.0 through 3.8. The 1.0 lesson mapping has its own reference.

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

The converter retains original members with their RIDOC paths in artifact metadata. The openclass.lesson descriptor keeps a primary lesson and board for existing consumers. The optional course object records the RIDOC version, revision, and ordered lesson identities and current boards. Each learning node produces an observable event linked to its original member. A converter preserves all branches and the independent states, proofs, traces, and Board resources without executing them.

The profile represents portable course data. Continuing a lesson or rendering an interactive Board requires an installed consumer that implements the course and resource contracts.

### Measurement bindings

A structured block can carry a stable `blockId`. A version 1 `tableBinding` on a chart identifies its native table, field cell, orientation, unit, and pairs of label and value cell IDs. Names, numeric values and array indices are display data. References resolve inside that document snapshot. A `dataFormula` on a derived cell identifies its two input cells, a difference or percent change, and output precision. A `dataReview` records which inputs were checked for an explanation or activity. A `bindingStatus` of `review` requests another content review. A `snapshot` displays the last saved value.

A version 2 `tableBinding` links the same cell IDs to a reviewed literal OpenUI record column. It uses row orientation and a `record` object with the declaration name (`array`), row label property (`label`) and numeric property (`value`). Each source row has a unique label and a stable value cell. A compatible editor verifies the complete old column before replacing the corresponding literals. Missing, ambiguous or independently replaced data stays available as a snapshot. Readers can replay the immutable component resource without editing the binding. The converter preserves both versions and reports unresolved references without executing the course program.


Original RIDOC members and their hashes survive conversion. The conversion report counts uniquely resolved bindings across distinct current boards. Unknown versions, missing cells and duplicate targets contribute to the unresolved count. A report counts references and preserves the available snapshot. Rendering, recalculation, and learning assessment belong to the course consumer.

RIDOC 3.8 supports selective History replay of structured boards. A version 3 range trace tracks each top-level object, individual table cells, the contents of a paragraph, and the assignment of a missing block locator. A saved component ID identifies its original chart across changes to its resource hash. Deleting or inserting rows without a reliable row or cell identity can conservatively cover that table. An independent paragraph remains separately reversible. Root document properties and discontinuous histories retain their full original-state checks.

The writer selects version 3.8 when saving a structured replay. Opening an earlier course preserves its file version. Readers validate version 2 lineage with the original compiler and version 3 lineage with the structured compiler. Both store the identities and hashes needed to verify replay against the original snapshots. Deleted parents may remain as same-lesson tombstones in the reference index, with no new history event.
