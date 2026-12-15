#!/usr/bin/env bash
# Destructive setup is restricted to a fresh, disposable GitHub-hosted runner.
# Never execute this CI fixture on a laboratory computer.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
[[ "$(ps -p 1 -o comm=)" == systemd ]]
app=/opt/laserbench
state=/var/lib/laserbench
config=/etc/laserbench
unit=laserbench-staging
for path in "$app" "$state" "$config" "/etc/systemd/system/$unit.service" \
    "/etc/systemd/system/$unit-backup.service" "/etc/systemd/system/$unit-backup.timer" \
    "/etc/systemd/system/$unit-backup.timer.d"; do
    [[ ! -e "$path" && ! -L "$path" ]]
done
if getent passwd laserbench || getent group laserbench; then
    echo "Staging identity already exists; refusing fixture setup" >&2
    exit 1
fi
python="$(command -v python)"
sudo install -d -m 0755 -o "$(id -u)" -g "$(id -g)" "$app"
git archive HEAD | tar -x -C "$app"
(
    cd "$app"
    uv sync --locked --no-python-downloads --python "$python"
    uv pip install --require-hashes --only-binary :all: --python .venv/bin/python -r deployment/requirements-staging.txt
    uv pip check --python .venv/bin/python
)
sudo chown -R root:root "$app"
sudo useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin laserbench
sudo install -d -m 0700 -o laserbench -g laserbench "$state" "$state/backups"
sudo install -d -m 0700 "$config"
sudo -u laserbench env PYTHONPATH="$app/tests" "$app/.venv/bin/python" - <<'PY'
import os
from pathlib import Path
from test_leaderboard import make_bundle
from laserbench import ranking_store, participant_store
os.umask(0o077)
root = Path("/var/lib/laserbench")
ref = root / "synthetic.zip"
digest = make_bundle(ref)
db = root / "ranking.sqlite3"
ranking_store.initialize(db, ref, digest, "Reference")
participant_store.enable(db)
PY
sudo -u laserbench bash -c 'umask 077; openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=127.0.0.1 -addext subjectAltName=IP:127.0.0.1 -keyout /var/lib/laserbench/key.pem -out /var/lib/laserbench/cert.pem' >/dev/null 2>&1
port=18443
printf '%s\n' "LASERBENCH_RANKING_DB=$state/ranking.sqlite3" \
    "LASERBENCH_STAGING_CERT=$state/cert.pem" "LASERBENCH_STAGING_KEY=$state/key.pem" \
    "LASERBENCH_STAGING_PORT=$port" "LASERBENCH_RANKING_HOST=127.0.0.1:$port" |
    sudo tee "$config/staging.env" >/dev/null
sudo chmod 0600 "$config/staging.env"
for suffix in .service -backup.service -backup.timer; do
    sudo install -m 0644 "$app/deployment/systemd/$unit$suffix" "/etc/systemd/system/$unit$suffix"
done
cleanup() {
    sudo systemctl stop "$unit-backup.timer" "$unit-backup.service" "$unit.service" || true
}
trap cleanup EXIT
sudo systemctl daemon-reload
sudo systemd-analyze verify "/etc/systemd/system/$unit.service" "/etc/systemd/system/$unit-backup.service" "/etc/systemd/system/$unit-backup.timer"
sudo systemctl start "$unit.service"
probe() {
    for attempt in $(seq 1 30); do
        status="$(sudo curl --silent --max-time 2 --cacert "$state/cert.pem" -o /dev/null -w '%{http_code}' "https://127.0.0.1:$port/v1/board" || true)"
        [[ "$status" == 401 ]] && return 0
        sleep 1
    done
    return 1
}
probe
sudo systemctl is-active --quiet "$unit.service"
echo "Unmodified service unit, real readiness preflight and verified TLS response passed."
# Test timer activation with a CI-only short trigger; production schedule is unchanged.
sudo install -d -m 0755 "/etc/systemd/system/$unit-backup.timer.d"
printf '%s\n' '[Timer]' 'OnCalendar=' 'OnActiveSec=2s' 'RandomizedDelaySec=0' 'Persistent=false' |
    sudo tee "/etc/systemd/system/$unit-backup.timer.d/ci-trigger.conf" >/dev/null
sudo systemctl daemon-reload
sudo systemctl start "$unit-backup.timer"
for attempt in $(seq 1 30); do
    if sudo test -n "$(sudo find "$state/backups" -mindepth 2 -maxdepth 2 -name manifest.json -print -quit)"; then
        break
    fi
    sleep 1
done
sudo systemctl stop "$unit-backup.timer"
# Wait for any in-flight backup oneshot, without triggering a second backup.
for attempt in $(seq 1 30); do
    [[ "$(systemctl show "$unit-backup.service" -p ActiveState --value)" != activating ]] && break
    sleep 1
done
sudo -u laserbench "$app/.venv/bin/python" - <<'PY'
from pathlib import Path
import json
from laserbench import rank_backup, ranking_store
root = Path("/var/lib/laserbench")
manifests = list((root / "backups").glob("snapshot-*/manifest.json"))
assert len(manifests) == 1
manifest = json.loads(manifests[0].read_text())
target = root / "restore-test.sqlite3"
summary = rank_backup.restore(manifests[0].parent / "snapshot.sqlite3", target, manifest["sha256"])
assert summary["managed"] is True
assert ranking_store.board(target) == ranking_store.board(root / "ranking.sqlite3")
PY
echo "Timer-triggered backup and separate verified restoration passed."
sudo systemctl stop "$unit.service"
if sudo systemctl is-active --quiet "$unit.service"; then
    echo "Service remained active after stop" >&2
    exit 1
fi
sudo chmod 0644 "$state/key.pem"
if sudo systemctl start "$unit.service"; then
    echo "Unsafe key permissions unexpectedly accepted" >&2
    exit 1
fi
sudo systemctl stop "$unit.service"
sudo chmod 0600 "$state/key.pem"
sudo systemctl reset-failed "$unit.service" || true
sudo systemctl start "$unit.service"
probe
sudo systemctl restart "$unit.service"
probe
echo "Stop, unsafe-key startup rejection, recovery and restart passed."
