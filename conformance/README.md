# Conformance suite

The executable conformance suite lives in `tests/`. It covers valid round trips and invalid archives including checksum tampering, path traversal, duplicate entries, unreferenced files, broken event ordering, and non-empty extraction targets.

`valid/` and `invalid/` are reserved for versioned binary fixtures once the draft container stabilizes. Tests generate archives in temporary directories so repository history is not filled with mutable pre-stable ZIP files.
