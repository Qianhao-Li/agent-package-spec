# Security 0.1-draft

An `.agentpkg` is untrusted input.

## Archive handling

Consumers MUST reject:

- absolute paths, parent traversal, backslashes, drive-qualified paths, and non-NFC paths;
- duplicate member names;
- symbolic links, devices, sockets, and other non-regular members;
- encrypted members;
- entries or totals exceeding configured compressed and uncompressed limits;
- suspicious compression ratios beyond configured policy;
- invalid or incomplete checksum manifests.

Consumers MUST write only beneath an explicitly selected extraction directory and SHOULD refuse to overwrite a non-empty directory by default.

The reference packer ignores only a fixed set of known development cache files such as version-control metadata, `__pycache__`, `.pytest_cache`, and `.ruff_cache`. Any other undeclared regular file stops packaging so unrelated workspace data cannot be included silently.

## Active content

Opening a package MUST be inert. Consumers MUST NOT automatically:

- execute scripts or binaries;
- load browser-active HTML with unrestricted privileges;
- install dependencies;
- run package-defined commands;
- fetch remote artifacts;
- restore network sessions or credentials;
- load executable adapters from the archive.

## Resource limits

Implementations MUST define limits for archive bytes, member count, member size, total uncompressed bytes, JSON metadata size, and compression ratio. Limits are consumer policy and may be stricter than the reference implementation.

## Fail closed

Integrity, path safety, or schema failures MUST stop import and extraction. A consumer MAY offer metadata-only inspection only if it can do so without trusting unverified paths or bytes, and it must clearly label the result as invalid.
