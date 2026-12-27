"""Reading commits, and laying files out for the project's commands. All with git's plumbing, from objects."""
from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
from pathlib import Path

REGULAR = ("100644", "100755")


class Unknown(Exception):
    """servo could not find out."""


@contextlib.contextmanager
def installed(command: str, env):
    """Says in plain words that a command isn't there."""
    try:
        yield
    except FileNotFoundError as e:
        if shutil.which(command, path=env.get("PATH")):  # it is there: what is missing is something else
            raise
        raise Unknown(f"the command {command} is not installed") from e


class Git:
    def __init__(self, folder: str, **env: str):
        self.folder = folder
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_NO_REPLACE_OBJECTS": "1", **env}

    def __call__(self, *args: str, given: bytes = b"") -> bytes:
        with installed("git", self.env):
            done = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *args],
                                  cwd=self.folder, env=self.env, input=given, capture_output=True)
        if done.returncode:
            raise Unknown(f"git {' '.join(args)[:80]}: {done.stderr.decode(errors='replace').strip() or done.returncode}")
        return done.stdout

    def line(self, *args: str) -> str:
        return os.fsdecode(self(*args)).strip()

    def commit(self, name: str) -> str:
        return self.line("rev-parse", "--verify", "--end-of-options", f"{name}^{{commit}}")

    def files(self, tree: str) -> dict[str, tuple[str, str]]:
        """Path -> (mode, object)."""
        entries = [x.partition(b"\t") for x in self("ls-tree", "-r", "-z", "--full-tree", tree).split(b"\0")[:-1]]
        return {os.fsdecode(path): (about.decode().split()[0], about.decode().split()[2]) for about, _, path in entries}

    def merged(self, base: str, head: str) -> str:
        """The tree of `head` merged into `base`, which is what would be on main."""
        try:
            return self.line("merge-tree", "--write-tree", "--no-messages", base, head).split("\n")[0]
        except Unknown as e:
            raise Unknown(f"what main would be after the merge: there is a conflict, or git is older than 2.41 ({e})") from e

    def texts(self, files: dict[str, tuple[str, str]], paths) -> dict[str, str]:
        """The content of regular files, read as jig reads it: a byte order mark goes, and a lone CR ends a line. A link has none."""
        paths = [p for p in paths if p in files and files[p][0] in REGULAR]
        out, found = self("cat-file", "--batch", given="".join(f"{files[p][1]}\n" for p in paths).encode()), {}
        for p in paths:
            about, _, out = out.partition(b"\n")
            size = int(about.split()[2])
            text, out = out[:size].decode("utf-8-sig", "replace"), out[size + 1:]
            found[p] = text.replace("\r\n", "\n").replace("\r", "\n")
        return found


def over(top: dict, bottom: dict) -> dict:
    """`bottom` with `top` laid over it. Where one has a file and the other a folder of that name, `top` wins."""
    folders = {str(f) for p in top for f in Path(p).parents}
    return {**{p: v for p, v in bottom.items() if p not in folders and not any(str(f) in top for f in Path(p).parents)}, **top}


def lay_out(source: Git, files: dict[str, tuple[str, str]], head: str, folder: str) -> None:
    """Write `files` to `folder` as a repository of its own: it has the history, but no remote, hook, login or attribute."""
    os.makedirs(folder)
    who = {f"GIT_{role}_{what}": "servo@localhost" for role in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
    git = Git(folder, HOME=folder, GIT_CONFIG_NOSYSTEM="1", **who)
    git("init", "-q", "--template=", "-b", "servo", ".")
    Path(folder, ".git/objects/info/alternates").write_bytes(os.fsencode(source.objects) + b"\n")
    git("config", "credential.helper", "")  # an empty one forgets those of the system
    git("update-index", "-z", "--index-info",
        given=b"".join(f"{mode} {sha}\t".encode() + os.fsencode(p) + b"\0" for p, (mode, sha) in files.items()))
    git("update-ref", "HEAD", git.line("commit-tree", "-p", head, "-m", "What servo checks", git.line("write-tree")))
    git(f"--attr-source={git.line('hash-object', '-t', 'tree', '--stdin')}", "checkout-index", "-q", "-a", "-f")
