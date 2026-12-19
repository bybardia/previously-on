"""Collect local Git facts without running project code or requesting diffs."""

import argparse
from datetime import date, datetime
from itertools import islice
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time


SECRET = re.compile(
    r"""(?ix)
    (?:\b|_)(?:api[-_ ]?key|access[-_ ]?key|(?:access[-_ ]?|auth[-_ ]?)?token|
         password|passwd|(?:client[-_ ]?)?secret|authorization|bearer)
        \b["']?\s*[:=]\s*(?:(?:bearer|basic|token)\s+)?(?:"[^"]*"|'[^']*'|[^\s,;]+)
    | \bbearer\s+(?:<[^>]+>|[a-z0-9_.+/=-]{16,})
    | \b[a-z][a-z0-9+.-]*://[^/\s@]+:[^/\s@]+@
    | (?<![a-z0-9])(?:sk[-_]|pk_(?:live|test)_|gh[pousr]_|github_pat_|xox[baprs]-|
         AKIA|ASIA|AIza|glpat-|eyJ)[a-z0-9_.+/=-]{6,}
    | (?P<long_token>[a-z0-9_+=-]{32,})
    """
)
# Consume quoted strings before checking inline comments on the same line.
COMMENT = re.compile(
    r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|'''
    r"(?:^(?=(?:TODO|FIXME):)|(?://|#|/\*|^\*+|--|;|<!--)\s*)"
    r"(?P<kind>TODO|FIXME)\b(?P<body>.*)", re.IGNORECASE
)
KEY_SUFFIXES = {
    ".key", ".pem", ".p12", ".pfx", ".jks", ".keystore", ".ppk", ".gpg",
    ".asc", ".kdbx", ".der", ".crt", ".cer", ".pub", ".p8", ".pk8",
}
DIFF_OPTIONS = ("--name-only", "-z", "--no-renames", "--no-ext-diff", "--no-textconv")
WORK_TYPES = {"uncommitted", "untracked", "todo", "fixme"}
FILE_LIMIT = 20
NOTE_LIMIT = 20


def mask(value: str) -> str:
    def redact(match: re.Match) -> str:
        token = match["long_token"]
        if token and re.fullmatch(r"[a-z]+(?:[_-][a-z]+)+", token):
            return token
        return "[REDACTED]"

    return SECRET.sub(redact, value)


def sensitive(name: str) -> bool:
    for part in Path(name.lower()).parts:
        if (part.startswith((".env", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"))
                or part in {".ssh", ".gnupg", ".aws", ".netrc", ".npmrc", ".git"}
                or Path(part).suffix in KEY_SUFFIXES
                or re.search(r"(?:^|[._-])(?:env|keys?|secrets?|credentials?)(?:$|[._-])", part)):
            return True
    return False


def is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def readable(root: Path, name: str) -> bool:
    path = root
    try:
        for part in Path(name).parts:
            path = path / part
            info = path.lstat()
            if is_link(info):
                return False
        return stat.S_ISREG(info.st_mode)
    except OSError:
        return False


def comments(path: Path):
    try:
        with path.open("rb") as stream:
            if b"\0" in stream.read(8192):
                return
            stream.seek(0)
            for number, raw in enumerate(stream, 1):
                line = raw.decode("utf-8", errors="replace").strip()
                if not re.search(r"TODO|FIXME", line, re.IGNORECASE):
                    continue
                for match in COMMENT.finditer(line):
                    if not match["kind"]:
                        continue
                    kind = match["kind"].lower()
                    body = match["body"].partition("*/")[0].partition("-->")[0]
                    yield kind, number, mask(body.lstrip(" :\t-").strip())[:200] or kind.upper()
    except OSError:
        return


def write_json(output: Path, data: dict) -> Path:
    temp = tempfile.NamedTemporaryFile(
        dir=output.parent, mode="w", encoding="utf-8", errors="replace", newline="\n", delete=False,
    )
    temporary = Path(temp.name)
    try:
        with temp:
            json.dump(data, temp, indent=2, ensure_ascii=False)
            temp.write("\n")
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return output


def run_git(folder: Path, *args: str, allow_missing: bool = False,
            options=(), deadline: float | None = None) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *options, *args],
        cwd=folder, env=env, capture_output=True, stdin=subprocess.DEVNULL,
        timeout=None if deadline is None else max(0, deadline - time.monotonic()),
    )
    if result.returncode and not (allow_missing and result.returncode == 1):
        raise ValueError(f"Git {args[0]} failed. Check the repository and working tree.")
    return result.stdout.decode("utf-8", errors="surrogateescape")


class Repository:
    def __init__(self, folder: Path, *, deadline: float | None = None):
        self.root = folder.resolve()
        self.deadline = deadline
        self.options = []
        self.root = Path(self.git("rev-parse", "--show-toplevel").removesuffix("\n"))
        self.git_dir = self.root / self.git("rev-parse", "--git-dir").removesuffix("\n")

        # Git may invoke clean filters even for a name-only worktree comparison.
        filters = self.git("config", "--name-only", "-z", "--get-regexp",
                           r"^filter\..*\.(clean|process|required)$", allow_missing=True)
        for key in set(filters.split("\0")) - {""}:
            self.options.extend(["-c", key + ("=false" if key.endswith(".required") else "=")])

    def git(self, *args: str, allow_missing: bool = False) -> str:
        return run_git(self.root, *args, allow_missing=allow_missing,
                       options=self.options, deadline=self.deadline)

    def names(self, *args: str) -> list[str]:
        return [item for item in self.git(*args).split("\0") if item]

    def history(self) -> tuple[list[dict], list[str], int | None]:
        head = self.git("rev-parse", "--verify", "--quiet", "HEAD", allow_missing=True).strip()
        if not head:
            return [], [], None
        log = ("log", "-15", "--no-notes", "--no-show-signature")
        fields = self.git(*log, "-z", "--format=%H%x00%ct%x00%s", head, "--").split("\0")
        age = (date.today() - datetime.fromtimestamp(int(fields[1])).date()).days
        commits = []
        for offset in range(0, len(fields) - 1, 3):
            sha, _, subject = fields[offset:offset + 3]
            commits.append({
                "id": f"c{len(commits) + 1}", "type": "commit",
                "text": mask(subject)[:200], "source": {"commit": sha},
            })
        recent = self.names(*log, "--format=", *DIFF_OPTIONS, head, "--")
        return commits, recent, max(0, age)

    def collect(self) -> dict:
        branch = self.git("symbolic-ref", "--quiet", "--short", "HEAD", allow_missing=True)
        facts, recent, age = self.history()
        tracked = set(self.names("ls-files", "-z", "--cached"))
        ignored = set(self.names("ls-files", "-z", "--cached", "--ignored", "--exclude-standard"))
        others = set(self.names("ls-files", "-z", "--others", "--exclude-standard"))
        blocked = ignored | {name for name in tracked | others if sensitive(name)}
        # Exclude protected paths in Git too, before it can compare working files.
        exclusions = [f":(exclude,literal){name}" for name in sorted(tracked & blocked)]
        diff = ("diff", *DIFF_OPTIONS, "--ignore-submodules=all")
        staged = set(self.names(*diff, "--cached", "--"))
        unstaged = set(self.names(*diff, "--", *exclusions))
        changed = sorted(name for name in staged | unstaged if name not in blocked and not sensitive(name))
        untracked = sorted(others - blocked)
        remaining = FILE_LIMIT
        for kind, names in (("uncommitted", changed), ("untracked", untracked)):
            for name in names[:remaining]:
                clean = mask(name)
                facts.append({"id": f"f{len(facts) + 1}", "type": kind,
                              "text": clean, "source": {"file": clean}})
                remaining -= 1

        candidates = (tracked | others) - blocked
        priority = dict.fromkeys([*changed, *untracked, *recent, *sorted(candidates)])
        notes = (
            (name, kind, number, text)
            for name in priority if name in candidates and readable(self.root, name)
            for kind, number, text in comments(self.root / name)
        )
        note_count = 0
        for name, kind, number, text in islice(notes, NOTE_LIMIT):
            facts.append({"id": f"t{len(facts) + 1}", "type": kind, "text": text,
                          "source": {"file": mask(name), "line": number}})
            note_count += 1
        if age is not None:
            unit = "day" if age == 1 else "days"
            facts.append({"id": "g1", "type": "gap", "text": f"{age} {unit} since the last commit",
                          "source": facts[0]["source"]})
        repo = mask(self.root.name) or self.root.anchor
        # Cite the snapshot itself for metadata and absences, even on an unborn branch.
        facts.append({"id": "r1", "type": "repo", "text": repo,
                      "source": {"file": "facts.json", "line": 2}})
        if age is None:
            facts.append({"id": "h1", "type": "no_history", "text": "No commits yet",
                          "source": {"file": "facts.json", "line": 4}})
        if not any(f["type"] in WORK_TYPES for f in facts):
            facts.append({"id": "w1", "type": "no_work",
                          "text": "No changed files or task notes collected",
                          "source": {"file": "facts.json", "line": 5}})
        data = {
            "repo": repo,
            "branch": mask(branch.removesuffix("\n")) or "HEAD",
            "days_since_last_commit": age,
            "facts": facts,
        }
        omitted = len(changed) + len(untracked) - FILE_LIMIT
        if omitted > 0:
            data["files_omitted"] = omitted
        # Don't scan for a 21st note just to distinguish exactly 20 from more.
        if note_count == NOTE_LIMIT:
            data["note_scan_stopped"] = True
        return data

    def output_dir(self) -> Path:
        directory = self.git_dir / "previously-on"
        directory.mkdir(exist_ok=True)
        if is_link(directory.lstat()):
            raise ValueError("Refusing to use a linked output folder.")
        return directory

    def write(self) -> Path:
        return write_json(self.output_dir() / "facts.json", self.collect())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        output = Repository(args.repo).write()
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Cannot collect facts: {mask(str(exc))}\n")
    print(mask(str(output)))


if __name__ == "__main__":
    main()
