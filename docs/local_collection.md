# Local result collection (preview)

The collection is an explicit, local SQLite archive of raw single and parallel result JSON files. It stores the original bytes, SHA-256, import time, result kind and a caller-selected machine alias. The default database is results/collection.sqlite3. It does not scan directories, execute simulations, upload data, start a server, or create official rankings.

    uv run --locked laserbench collection add results/mac.json --alias Mac-M4-Pro
    uv run --locked laserbench collection add results/windows.json --alias Windows-i9
    uv run --locked laserbench collection list
    uv run --locked laserbench collection list --alias Mac-M4-Pro

Use the full lowercase SHA-256 identifiers from the listing (replace REF_SHA and CAND_SHA):

    uv run --locked laserbench collection compare REF_SHA CAND_SHA --output results/comparison.json
    uv run --locked laserbench report results/comparison.json --format html --output results/comparison.html
    uv run --locked laserbench collection export REF_SHA --output results/reference-original.json

An optional --db PATH goes immediately after collection and before the subcommand. An alias is a local human-readable label, not an authenticated machine identity. Use non-identifying ASCII labels (letters, digits, spaces, periods, underscores, hyphens). Identical bytes under the same alias are deduplicated; identical bytes with a different alias are rejected. Distinct result files remain distinct even under the same alias. No automatic selection of the fastest result or baseline. Comparison requires explicit reference/candidate selection and uses the existing compatibility checks and provisional-only scoring. Incompatible or failed records may be retained for diagnosis; importing a file is not certification. Only raw single and parallel records are accepted; diagnostics, bundle manifests, derived comparisons and audit outputs are separate.

A 64 MiB per-file limit, duplicate-key and nonfinite rejection, header and record identity checks are applied on import. Stored bytes are checked against their digest and parsed again before export or comparison. This is not independent hardware authentication, full JSON Schema validation, or a server security boundary. The database is intended for trusted local storage; arbitrary untrusted SQLite files are not supported. The DB version and application identifier are checked before opening a collection.

Original JSON bytes are preserved without sanitizing arbitrary extra fields. Review data before importing and keep the collection private; never publish or share it as a sanitized export. The default output directory is ignored by Git. Keep original measurements and raw sweep journals separately; the collection is not a journal backup. Database backups should be taken when no write operation is active. No automatic deletion, remote access, or network operation is implemented. The leaderboard proposal remains deferred pending review of release eligibility, authenticated access, data minimization and retention.
