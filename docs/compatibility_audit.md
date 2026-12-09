# Conservative ranking compatibility screen

This administrator/release-review helper compares two exact committed Git trees without executing old code or reading any result archive. It is deliberately narrower than semantic equivalence: all changes must be restricted to the explicit support-file list in the script, and the raw uv.lock SHA-256 must match. Other changed paths, even a benign README edit, require manual review. File additions/deletions and mode changes are inspected; symlinks and executables cannot qualify as ordinary review support changes. A full history and ancestor relationship are required.

From a trusted full clone, use Python 3.12:

    python scripts/audit_compatibility.py --base FULL_40_CHAR_SHA --head FULL_40_CHAR_SHA --output results/compatibility-screen.json

Exit 0 means the narrow screen passed; exit 2 means manual review is required. Malformed input or operational failures produce a nonzero error, not a pass. The JSON records endpoint commits, lock hashes, changed paths and tree entries. It never approves a commit, emits a leaderboard policy, accesses measurement bundles, alters a database, or changes scores.

The CI historical positive control compares 353d8969f65ae772dce73cb30a782ad46e32f41c with 92210a60d0b311f063ff61e87d721f9a4fec9162 (scientific review, documentation and TLS test changes). The negative control compares 35da9fd4f2dd096cb8f5fcd7df3e6cc9e8d18abf with the same endpoint (production changes). These are repository history controls, not a claim that either older commit is the source of a particular measured bundle. The current-tree screen is diagnostic and may validly request manual review. CI artifacts contain only public source-tree metadata, not measured data.

For a real compatibility series, inspect the original bundle and recorded commit/lock, review the full source diff and measurement contracts, verify all intake checks, and explicitly approve each candidate commit in the administrator-owned policy. The screen is not a signature, a proof of noninterference or authorization to promote a historical benchmark. A failed screen alone does not prove that remeasurement is necessary; it indicates a broader semantic review is needed.

For existing private archives, use the [local ranking bundle preflight](ranking_preflight.md) to combine this screen with the actual recorded commit and lock.
