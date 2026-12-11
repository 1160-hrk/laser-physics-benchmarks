"""Real checkout parity test, invoked only by the adapter integration workflow."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

COMMIT = "32c3060201d32130c6cbd47bc143af89efd1868a"
LOCK = "442183e9a5329884f16e09b28d01a682de1e588fe5f31b3e770d8d080ba39bb5"
REPO = "https://github.com/1160-hrk/laser-physics-benchmarks.git"
TOOLS = Path(__file__).resolve().parent


def main():
    native = shutil.which("git")
    uv = shutil.which("uv")
    assert native and uv
    with TemporaryDirectory(prefix="portable adapter ") as tmp:
        root = Path(tmp)
        bin_dir = root / "tools with spaces"
        shutil.copytree(TOOLS, bin_dir)
        shim = bin_dir / "git"
        shim.chmod(0o755)
        env = os.environ.copy()
        for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON", "PYTHONHOME", "PYTHONPATH",
                    "GIT_EXEC_PATH", "GIT_TEMPLATE_DIR", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            env.pop(key, None)
        env["PATH"] = str(bin_dir) + os.pathsep + env["PATH"]
        env["LASERBENCH_GIT_PYTHON"] = sys.executable
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_CONFIG_GLOBAL"] = os.devnull
        checkout = root / "measurement checkout"

        def cmd(exe, *args, cwd=root, ok=True, timeout=120):
            p = subprocess.run([str(exe), *args], cwd=cwd, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=timeout)
            if ok and p.returncode:
                raise RuntimeError(p.stderr.decode(errors="replace"))
            return p

        def adapter(*args, ok=True):
            return cmd(shim, "--no-replace-objects", "-C", str(checkout), *args, ok=ok, timeout=15)

        def native_git(*args):
            return cmd(native, "--no-replace-objects", "-C", str(checkout), *args)

        def dirty(expected):
            for exe in (adapter, native_git):
                assert bool(exe("status", "--porcelain", "--untracked-files=all").stdout.strip()) == expected
            assert bool(adapter("status", "--porcelain").stdout.strip()) == expected

        assert cmd(shim, "--version").stdout.startswith(b"LaserBench Git adapter")
        cmd(shim, "clone", "--no-checkout", "--", REPO, str(checkout))
        adapter("checkout", "--detach", COMMIT)
        assert adapter("rev-parse", "HEAD").stdout == native_git("rev-parse", "HEAD").stdout
        assert adapter("rev-parse", "HEAD").stdout.strip() == COMMIT.encode()
        assert native_git("rev-parse", "--verify", "HEAD").stdout.strip() == COMMIT.encode()
        lock = adapter("show", COMMIT + ":uv.lock").stdout
        assert lock == native_git("show", COMMIT + ":uv.lock").stdout == (checkout / "uv.lock").read_bytes()
        assert hashlib.sha256(lock).hexdigest() == LOCK
        dirty(False)
        target = checkout / "README.md"
        original = target.read_bytes()
        target.write_bytes(original + b"\nmodified\n")
        dirty(True)
        native_git("add", "README.md")
        dirty(True)
        native_git("reset", "HEAD", "--", "README.md")
        target.write_bytes(original)
        dirty(False)
        target.unlink()
        dirty(True)
        target.write_bytes(original)
        dirty(False)
        unknown = checkout / "not-tracked.txt"
        unknown.write_text("untracked")
        dirty(True)
        unknown.unlink()
        results = checkout / "results"
        results.mkdir(exist_ok=True)
        (results / "ignored.json").write_text("{}")
        dirty(False)
        assert adapter("checkout", "--detach", COMMIT, ok=False).returncode != 0
        assert adapter("push", ok=False).returncode != 0
        result = cmd(uv, "run", "--locked", "--python", "3.12", "python",
                     "scripts/first_run.py", "--setup-only", cwd=checkout, timeout=300)
        print(result.stdout.decode())
        dirty(False)
        print(json.dumps({"commit": COMMIT, "lock": LOCK, "git_adapter_parity": "passed",
                          "actual_pinned_preflight": "passed", "hardware_timing": False}))


if __name__ == "__main__":
    main()
