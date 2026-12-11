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
git_commit=03b41523c576f26ad34085378717a0c1b287470f
git_version=2.56.1
uv_version=0.13.13
asset=uv-aarch64-apple-darwin
tools="$work/tools"
mkdir -p "$tools/git/bin" "$tools/git/libexec/git-core" \
    "$tools/git/share/git-core/templates" "$tools/uv" "$tools/licenses"
# Fetch only the reviewed Git commit; no tag movement or latest resolution.
git init -q "$work/git-src"
git -C "$work/git-src" fetch --depth=1 https://github.com/git/git.git "$git_commit"
git -C "$work/git-src" checkout --detach FETCH_HEAD
test "$(git -C "$work/git-src" rev-parse HEAD)" = "$git_commit"
git -C "$work/git-src" archive --format=tar.gz --prefix="git-$git_version/" \
    "$git_commit" > "$tools/licenses/git-source.tar.gz"
cp "$work/git-src/COPYING" "$tools/licenses/git-COPYING"
cp "$root/scripts/build_macos_tools.sh" "$tools/licenses/git-build-recipe.sh"
# Build only Git and its HTTPS transport against the platform SDK.
# Keep Homebrew libraries out of the build and inspect Mach-O dependencies.
# Git 2.56 still supports its upstream C-only implementation (NO_RUST).
(
    cd "$work/git-src"
    export PATH=/usr/bin:/bin:/usr/sbin:/sbin
    export MACOSX_DEPLOYMENT_TARGET=13.0
    export SDKROOT="$(xcrun --sdk macosx --show-sdk-path)"
    /usr/bin/make -j4 NO_RUST=YesPlease NO_GETTEXT=YesPlease NO_TCLTK=YesPlease \
        NO_PERL=YesPlease NO_PYTHON=YesPlease NO_EXPAT=YesPlease \
        NO_OPENSSL=YesPlease NO_UNCOMPRESS2=YesPlease \
        git git-remote-http
)
cp "$work/git-src/git" "$tools/git/bin/git"
for helper in git-remote-http git-remote-https; do
    cp "$work/git-src/git-remote-http" "$tools/git/libexec/git-core/$helper"
done
printf '%s\n' 'LaserBench measurement checkout' > "$tools/git/share/git-core/templates/description"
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
chmod 755 "$tools/git/bin/git" "$tools/git/libexec/git-core/"* "$tools/uv/uv"
printf 'Git %s (%s); uv %s; macOS arm64\n' \
    "$git_version" "$git_commit" "$uv_version" > "$tools/licenses/NOTICE"
for exe in "$tools/git/bin/git" "$tools/git/libexec/git-core/"* "$tools/uv/uv"; do
    test "$(lipo -archs "$exe")" = arm64
    otool -L "$exe"
    otool -L "$exe" | tail -n +2 | awk '{print $1}' | while read -r lib; do
        case "$lib" in /usr/lib/*|/System/Library/*) ;; *) echo "Unexpected dependency: $lib"; exit 1;; esac
    done
done
# Copy to a different path before smoke testing; never call system Git here.
relocated="$work/relocated tools"
mv "$tools" "$relocated"
(
    export PATH="$relocated/git/bin:$relocated/uv:/usr/bin:/bin:/usr/sbin:/sbin"
    export GIT_EXEC_PATH="$relocated/git/libexec/git-core"
    export GIT_TEMPLATE_DIR="$relocated/git/share/git-core/templates"
    export GIT_CONFIG_NOSYSTEM=1
    export GIT_CONFIG_GLOBAL=/dev/null
    test "$(command -v git)" = "$relocated/git/bin/git"
    git --version | grep -F "git version $git_version"
    uv --version | grep -F "uv $uv_version"
    measurement=9ff1cfe019c38050594b3aff990634110ba51448
    git clone --no-checkout -- "$repo" "$work/measurement"
    git -C "$work/measurement" checkout --detach "$measurement"
    test "$(git -C "$work/measurement" rev-parse HEAD)" = "$measurement"
    test -z "$(git -C "$work/measurement" status --porcelain --untracked-files=all)"
    cd "$work/measurement"
    git show "$measurement:uv.lock" | shasum -a 256 |
        grep -F '442183e9a5329884f16e09b28d01a682de1e588fe5f31b3e770d8d080ba39bb5'
    uv run --locked --python 3.12 python scripts/first_run.py --setup-only
)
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
