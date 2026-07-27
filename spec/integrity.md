# Integrity 0.1-draft

## Checksum manifest

`checksums.sha256` contains one line for every regular archive member except itself:

```text
<lowercase sha256><two spaces><canonical relative path>
```

Paths MUST be unique, safe, UTF-8, NFC-normalized relative paths. The checksum list MUST exactly match the archive file set excluding `checksums.sha256`; missing and unlisted files are validation failures.

## Artifact index

Checksums protect archive bytes. Artifact entries additionally bind task semantics to particular paths. An embedded artifact's `sha256` and `size_bytes` MUST match its file.

## Event log

When `event_log` is declared, its hash, byte size, and event count MUST match the embedded log.

## Canonical packaging

The reference packer uses:

- lexicographically ordered paths;
- normalized UTF-8 JSON with a trailing newline;
- a fixed ZIP timestamp;
- regular-file permissions only.

Canonical packaging improves reproducibility but byte-identical ZIP output is not required of every conforming producer. Integrity is defined by member bytes and checksums.

## Signatures

Digital signatures and attestations are intentionally outside Core 0.1. Profiles MAY carry them as integrity-protected artifacts. A future Core version may standardize signature envelopes without changing the meaning of SHA-256 checksums.
