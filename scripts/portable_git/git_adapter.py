"""Candidate narrow Git interface for the participant launcher, not general Git.

Use a separate Python 3.12 environment with the reviewed pure Python wheels.
No measurement dependency or metadata format change. Unsupported operations
fail closed; no fallback to a native Git executable.
"""
import hashlib
import os
from pathlib import Path
import re
import stat
import sys
from urllib.parse import urlsplit

from dulwich import porcelain
from dulwich.config import ConfigFile
from dulwich.objects import Blob, Commit, Tree
from dulwich.repo import Repo

HEX = re.compile(r"[0-9a-f]{40}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified_object(repo, oid, kind):
    obj = repo[oid]
    require(isinstance(obj, kind), "unexpected Git object type")
    raw = obj.as_raw_string()
    digest = hashlib.sha1(obj.type_name + b" " + str(len(raw)).encode() + b"\0" + raw).hexdigest().encode()
    require(digest == oid, "Git object content does not match its ID")
    return obj


def checked_repo(path):
    root = Path(path).resolve()
    control = root / ".git"
    require(control.is_dir() and not control.is_symlink(), "dedicated Git checkout required")
    require(not (control / "objects/info/alternates").exists(), "alternate object store unsupported")
    repo = Repo(str(root))
    if any(k.startswith(b"refs/replace/") for k in repo.get_refs()):
        repo.close()
        raise ValueError("replacement objects unsupported")
    return repo


def tracked_files(repo, tree_id, prefix=()):
    tree = verified_object(repo, tree_id, Tree)
    for entry in tree.items():
        name = entry.path.decode("utf-8", errors="strict")
        require(name not in ("", ".", "..") and name.casefold() != ".git"
                and "/" not in name and "\\" not in name, "unsupported tree path")
        parts = (*prefix, name)
        if entry.mode == 0o040000:
            yield from tracked_files(repo, entry.sha, parts)
        else:
            require(entry.mode in (0o100644, 0o100755), "only regular tracked files supported")
            yield parts, entry.mode, entry.sha


def clean(repo, root, commit):
    # Use Dulwich's index/ignore-aware status, then independently verify
    # all tracked bytes against the committed tree (including stat-cache hits).
    result = porcelain.status(repo, untracked_files="all")
    if any(result.staged.values()) or result.unstaged or result.untracked:
        return False
    for parts, mode, oid in tracked_files(repo, commit.tree):
        path = root.joinpath(*parts)
        if any(root.joinpath(*parts[:i]).is_symlink() for i in range(1, len(parts)+1)):
            return False
        if not path.is_file():
            return False
        raw = path.read_bytes()
        digest = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest().encode()
        if digest != oid or bool(path.stat().st_mode & stat.S_IXUSR) != (mode == 0o100755):
            return False
    return True


def main(args):
    cwd = Path.cwd()
    # Only the global switches used by the pinned participant code.
    while args and args[0].startswith("-"):
        if args[0] == "--no-replace-objects":
            args = args[1:]
        elif args[0] == "-C" and len(args) >= 2:
            cwd = (cwd / args[1]).resolve()
            args = args[2:]
        else:
            raise ValueError("unsupported Git option")
    if args == ["--version"]:
        print("LaserBench Git adapter (Dulwich)")
        return 0
    if len(args) == 5 and args[:3] == ["clone", "--no-checkout", "--"]:
        url = urlsplit(args[3])
        require(url.scheme == "https" and url.hostname and not url.username
                and url.password is None and not url.query and not url.fragment,
                "HTTPS clone required")
        target = cwd / args[4]
        require(not target.exists() and not target.is_symlink(), "clone target already exists")
        with porcelain.clone(args[3], str(target), checkout=False, config=ConfigFile(),
                             recurse_submodules=False):
            pass
        return 0
    with checked_repo(cwd) as repo:
        if len(args) == 3 and args[:2] == ["checkout", "--detach"] and HEX.fullmatch(args[2]):
            require({p.name for p in cwd.iterdir()} == {".git"}, "checkout only into fresh empty worktree")
            oid = args[2].encode()
            commit = verified_object(repo, oid, Commit)
            # Validate the entire tree shape before materializing anything.
            list(tracked_files(repo, commit.tree))
            porcelain.update_head(repo, oid, detached=True)
            repo.get_worktree().reset_index(commit.tree)
            require(repo.head() == oid and clean(repo, cwd, commit), "checkout verification failed")
            return 0
        head = repo.head()
        commit = verified_object(repo, head, Commit)
        if args == ["rev-parse", "HEAD"]:
            print(head.decode())
        elif args in (["status", "--porcelain"], ["status", "--porcelain", "--untracked-files=all"]):
            if not clean(repo, cwd, commit):
                # Callers only test empty/nonempty; do not claim general Git porcelain output.
                print(" M participant-worktree")
        elif len(args) == 2 and args[0] == "show" and args[1] == head.decode() + ":uv.lock":
            entries = [oid for parts, _, oid in tracked_files(repo, commit.tree) if parts == ("uv.lock",)]
            require(len(entries) == 1, "committed lock missing")
            sys.stdout.buffer.write(verified_object(repo, entries[0], Blob).as_raw_string())
        else:
            raise ValueError("unsupported Git operation")
    return 0


if __name__ == "__main__":
    try:
        # The adapter does not use native Git or arbitrary user Git config.
        os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
        os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
        if sys.argv[1:] == ["--version"]:
            print("LaserBench Git adapter (Dulwich)")
        else:
            sys.exit(main(sys.argv[1:]))
    except Exception as exc:
        print("Git adapter: " + str(exc), file=sys.stderr)
        sys.exit(2)
