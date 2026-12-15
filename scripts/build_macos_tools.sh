#!/bin/bash
# Build a generic arm64 tool bundle; never package private lab configuration.
set -Eeuo pipefail
umask 022
test "$(uname -s)" = Darwin
test "$(uname -m)" = arm64
test "$#" -eq 1
output="$1"
test ! -e "$output"
root="$(cd "$(dirname "$0")/.." && pwd -P)"
repo="$(git -C "$root" remote get-url origin)"
case "$repo" in https://github.com/*.git|https://github.com/*/*) ;; *) echo "Use an HTTPS GitHub checkout"; exit 2;; esac
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
uv_version=0.13.13
asset=uv-aarch64-apple-darwin
tools="$work/tools"
mkdir -p "$tools/git/bin" "$tools/git/wheels" "$tools/uv" "$tools/licenses"
cp "$root/scripts/portable_git/git" "$root/scripts/portable_git/git_adapter.py" "$tools/git/bin/"
cp "$root/scripts/portable_git/requirements.txt" "$root/scripts/portable_git/prepare.sh" "$tools/git/"
# Download only hash-pinned, platform-independent wheels. The original wheel
# archives retain their distribution metadata and license files.
python3 -m pip download --only-binary=:all: --platform any --implementation py --abi none \
    --python-version 3.12 --no-deps --require-hashes -r "$tools/git/requirements.txt" \
    -d "$tools/git/wheels"
python3 - "$tools" <<'PY'
from pathlib import Path
from zipfile import ZipFile
import sys
root=Path(sys.argv[1])
wheels=sorted((root/"git/wheels").glob("*.whl"))
assert len(wheels)==2
for wheel in wheels:
    assert wheel.name.endswith("-py3-none-any.whl") or wheel.name.endswith("-py2.py3-none-any.whl")
    with ZipFile(wheel) as z:
        assert z.testzip() is None
        assert not any(n.lower().endswith((".so",".dylib",".pyd",".dll")) for n in z.namelist())
        licenses=[n for n in z.namelist() if ".dist-info/" in n and
                  ("license" in n.lower() or "copying" in n.lower()) and not n.endswith("/")]
        assert licenses, wheel.name
        for i,n in enumerate(licenses):
            (root/"licenses"/(wheel.name+"-"+str(i)+"-"+Path(n).name)).write_bytes(z.read(n))
PY
# Download a versioned upstream artifact, verify its provenance before extraction.
gh release download "$uv_version" --repo astral-sh/uv \
    --pattern "$asset.tar.gz" --dir "$work"
gh attestation verify "$work/$asset.tar.gz" --repo astral-sh/uv
shasum -a 256 "$work/$asset.tar.gz" | awk '{print $1}' > "$tools/licenses/uv-archive.sha256"
tar -xzf "$work/$asset.tar.gz" -C "$work" "$asset/uv"
cp "$work/$asset/uv" "$tools/uv/uv"
for license in LICENSE-MIT LICENSE-APACHE; do
    curl -q --proto '=https' --tlsv1.2 -fsSL --max-time 60 \
        "https://raw.githubusercontent.com/astral-sh/uv/$uv_version/$license" \
        -o "$tools/licenses/uv-$license"
done
chmod 755 "$tools/git/bin/git" "$tools/uv/uv"
printf 'Pure Python Git adapter; Dulwich and urllib3 (see requirements.txt); uv %s; macOS arm64\n' \
    "$uv_version" > "$tools/licenses/NOTICE"
test "$(lipo -archs "$tools/uv/uv")" = arm64
codesign --verify --strict "$tools/uv/uv"
otool -L "$tools/uv/uv"
# ZIP first, then extract and test exactly the distributed bytes.
relocated="$tools"
# ZIP regular files with their executable modes; no symlinks.
python3 - "$relocated" "$output" <<'PY'
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import sys
root=Path(sys.argv[1])
with ZipFile(sys.argv[2],"x",compression=ZIP_DEFLATED) as archive:
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError("unexpected symlink")
        if p.is_file():
            archive.write(p,p.relative_to(root).as_posix())
PY
shasum -a 256 "$output"

# Verify relocated extracted tools with the same bootstrap used by participants.
python3 - "$output" "$work/relocated tools" <<'PY'
from pathlib import Path
from zipfile import ZipFile
import sys
with ZipFile(sys.argv[1]) as z:
    assert z.testzip() is None
    for member in z.infolist():
        path=Path(z.extract(member,sys.argv[2]))
        path.chmod((member.external_attr>>16)&0o777)
PY
(
    tools_root="$work/relocated tools"
    adapter_tmp="$work/adapter"
    mkdir -m 700 "$adapter_tmp"
    source "$tools_root/git/prepare.sh"
    test "$(command -v git)" = "$tools_root/git/bin/git"
    uv --version | grep -F "uv $uv_version"
    measurement=32c3060201d32130c6cbd47bc143af89efd1868a
    git clone --no-checkout -- "$repo" "$work/measurement"
    git -C "$work/measurement" checkout --detach "$measurement"
    test "$(git -C "$work/measurement" rev-parse HEAD)" = "$measurement"
    test -z "$(git -C "$work/measurement" status --porcelain --untracked-files=all)"
    cd "$work/measurement"
    git show "$measurement:uv.lock" | shasum -a 256 |
        grep -F '442183e9a5329884f16e09b28d01a682de1e588fe5f31b3e770d8d080ba39bb5'
    uv run --locked --python 3.12 python scripts/first_run.py --setup-only
)
