"""Create a fresh private managed ranking store from an explicitly pinned reference.

No conversion of a populated local store, automatic approval, credentials,
network listener, service installation or mutation of the source archives.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from check_staging import private_dir, owned_file, MIN_FREE
from retain_ranking_backups import sync_dir
from laserbench import ranking_store as store, participant_store as members, rank_backup
from laserbench.comparison import require


def bootstrap(db, reference, reference_sha256, alias, series, series_sha256, uid):
    require(sys.platform == "linux" and uid == os.geteuid() and uid != 0,
            "dedicated unprivileged Linux identity required")
    db, reference, series = map(Path, (db, reference, series))
    require(db.is_absolute() and db.resolve() == db, "absolute canonical database path required")
    for path in (db, reference, series):
        private_dir(path.parent, uid)
    for path in (reference, series):
        owned_file(path, uid)
    require(len({db, reference, series}) == 3, "distinct input and output files required")
    rank_backup.destination(db)
    require(shutil.disk_usage(db.parent).free >= MIN_FREE + rank_backup.MAX_BYTES,
            "insufficient private filesystem capacity")

    # Never expose a half-initialized local-mode database. The entire
    # initialization/verification is performed in a private temporary directory.
    with TemporaryDirectory(prefix=".managed-bootstrap-", dir=db.parent) as work:
        temp = Path(work) / "ranking.sqlite3"
        fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        store.initialize(temp, reference, reference_sha256, alias,
                         series_path=series, series_sha256=series_sha256)
        members.enable(temp)
        summary = rank_backup.verify(temp)
        require(summary["managed"] is True and
                summary["submissions"] == summary["participants"] == summary["assigned_aliases"] == 0,
                "fresh managed store expected")
        require(summary["reference_bundle_sha256"] == reference_sha256 and
                summary["series_sha256"] == series_sha256,
                "configured reference or policy differs from pinned inputs")
        digest = rank_backup.file_hash(temp)
        # Cooperating administrator only; do not run against an active target.
        rank_backup.destination(db)
        rank_backup.publish(temp, db)
    sync_dir(db.parent)
    return {**summary, "sha256_at_creation": digest, "official": False,
            "network_started": False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--reference-sha256", required=True)
    p.add_argument("--reference-alias", required=True)
    p.add_argument("--series", type=Path, required=True)
    p.add_argument("--series-sha256", required=True)
    args = p.parse_args(argv)
    try:
        if sys.platform != "linux":
            raise ValueError("Linux required")
        report = bootstrap(args.db, args.reference, args.reference_sha256,
                           args.reference_alias, args.series, args.series_sha256, os.geteuid())
    except Exception:
        print("Managed bootstrap failed; inspect private destination and trusted inputs locally. "
              "Do not overwrite or retry against an existing database.", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
