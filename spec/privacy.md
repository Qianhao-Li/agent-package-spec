# Privacy and Disclosure 0.1-draft

## Principle

A complete delivery package is not permission to export everything visible to an agent. Producers must minimize data and declare omissions.

## Disclosure levels

Core defines three levels:

- `full`: all profile-required observable records and embedded artifacts are present, except prohibited secret material;
- `redacted`: selected values or bytes are omitted and each material omission is declared;
- `metadata_only`: artifacts may be represented by identity, hashes, ranges, and authorized references without embedded bytes.

## Prohibited exports

Producers MUST NOT intentionally include:

- authentication tokens, passwords, private keys, or session cookies;
- environment secrets;
- hidden model chain-of-thought;
- unrelated files discovered in a workspace;
- restricted source bytes without an authorized distribution basis.

## Omission records

Each material omission SHOULD contain:

- `kind`;
- human-readable `reason`;
- affected event or artifact references when safe;
- whether continuation, replay, verification, or reproduction is affected.

Consumers MUST display reduced capabilities rather than silently treating a redacted package as fully reproducible.

## Source rights

Source entries SHOULD declare a license or rights statement. A producer may embed an authorized cited page while omitting the whole source, or may retain only a content hash and page range when redistribution is not permitted.
