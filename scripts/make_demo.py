"""Create a standalone Python to-do repository with a short Git history."""

import argparse
from datetime import date, datetime, time, timedelta
import os
from pathlib import Path
import subprocess


STORAGE = '''import json
from pathlib import Path


TASKS = Path(__file__).with_name("tasks.json")


def load():
    if not TASKS.exists():
        return []
    return json.loads(TASKS.read_text(encoding="utf-8"))


def save(tasks):
    TASKS.write_text(json.dumps(tasks, indent=2), encoding="utf-8")
'''

CLI = '''import argparse

from storage import load, save


def main():
    parser = argparse.ArgumentParser(description="Manage your to-do list")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("title")
    commands.add_parser("list")
    args = parser.parse_args()

    tasks = load()
    if args.command == "add":
        tasks.append({"title": args.title, "done": False})
        save(tasks)
        return

    for number, task in enumerate(tasks, start=1):
        mark = "x" if task["done"] else " "
        print(f"{number}. [{mark}] {task['title']}")


if __name__ == "__main__":
    main()
'''

README = '''# Pocket List

A local to-do list for Python 3.10+. No dependencies.

```sh
python todo.py add "Book a dentist appointment"
python todo.py list
python todo.py done 1
python todo.py list --all
python todo.py remove 1
```

Tasks live in `tasks.json` beside the script. Listing hides completed tasks
by default. Use the numbers shown in the list to finish or remove tasks.
'''


def make_demo(folder: Path) -> None:
    if any(key in os.environ for key in (
        "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
    )):
        raise ValueError("Run outside a Git hook or redirected Git environment.")
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise ValueError(f"Choose a new or empty directory: {folder}")

    def git(*args: str, **env: str) -> str:
        result = subprocess.run(
            ["git", *args], cwd=folder, env={**os.environ, **env},
            check=True, stdout=subprocess.PIPE, encoding="utf-8",
        )
        return result.stdout

    git("init", "-b", "main")
    today = date.today()

    def commit(days_ago: int, hour: int, subject: str, files: dict[str, str]) -> None:
        for name, content in files.items():
            (folder / name).write_text(content, encoding="utf-8", newline="\n")
        git("add", "--", *files)
        status = git("status", "--porcelain").splitlines()
        if any(line[:3] not in ("A  ", "M  ") for line in status):
            raise RuntimeError(f"Unexpected demo status before: {subject}")
        if {line[3:] for line in status} != set(files):
            raise RuntimeError(f"Unexpected demo changes before: {subject}")
        for name, content in files.items():
            if git("show", f":{name}") != content:
                raise RuntimeError(f"Unexpected staged content: {name}")

        local = datetime.combine(today - timedelta(days=days_ago), time(hour))
        stamp = local.astimezone().isoformat()
        git(
            "commit", "-m", subject, "-m",
            "Co-authored-by: factory-droid[bot] <138933559+factory-droid[bot]@users.noreply.github.com>",
            GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp,
        )

    cli, storage = CLI, STORAGE
    commit(14, 10, "Add a command-line to-do list with JSON storage", {
        ".gitattributes": "* text=auto eol=lf\n",
        "todo.py": cli, "storage.py": storage, ".gitignore": "tasks.json\n__pycache__/\n",
    })

    cli = cli.replace('        tasks.append', '''        args.title = args.title.strip()
        if not args.title:
            parser.error("A task needs a title")
        tasks.append''')
    commit(13, 16, "Reject blank task titles", {"todo.py": cli})

    cli = cli.replace('    args = parser.parse_args()', '''    done = commands.add_parser("done")
    done.add_argument("number", type=int)
    args = parser.parse_args()''').replace('    for number, task', '''    if args.command == "done":
        if not 1 <= args.number <= len(tasks):
            parser.error("No task with that number")
        tasks[args.number - 1]["done"] = True
        save(tasks)
        return

    for number, task''')
    commit(11, 11, "Mark tasks complete by number", {"todo.py": cli})

    cli = cli.replace('    commands.add_parser("list")', '''    listing = commands.add_parser("list")
    listing.add_argument("--all", action="store_true")''').replace(
        '        mark =', '''        if task["done"] and not args.all:
            continue
        mark =''')
    commit(10, 14, "Hide completed tasks unless --all is set", {"todo.py": cli})

    cli = cli.replace('    args = parser.parse_args()', '''    remove = commands.add_parser("remove")
    remove.add_argument("number", type=int)
    args = parser.parse_args()''').replace(
        'if args.command == "done":', 'if args.command in ("done", "remove"):'
    ).replace('        tasks[args.number - 1]["done"] = True', '''        if args.command == "remove":
            tasks.pop(args.number - 1)
        else:
            tasks[args.number - 1]["done"] = True''')
    commit(9, 17, "Remove tasks by their displayed number", {"todo.py": cli})

    storage = storage.replace('    return json.loads(TASKS.read_text(encoding="utf-8"))', '''    try:
        return json.loads(TASKS.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise SystemExit("Cannot read tasks.json: invalid JSON")''')
    commit(7, 9, "Explain malformed task files without a traceback", {"storage.py": storage})

    cli = cli.replace('    for number, task', '''    if not any(args.all or not task["done"] for task in tasks):
        print("No tasks to show.")
        return

    for number, task''')
    commit(6, 15, "Show a message when the list is empty", {"todo.py": cli})
    commit(5, 11, "Document the add-to-done workflow", {"README.md": README})

    cli = cli.replace('    args = parser.parse_args()', '''    login = commands.add_parser("login")
    login.add_argument("username")
    args = parser.parse_args()

    if args.command == "login":
        username = args.username.strip()
        if not username:
            parser.error("Enter a username")
        # TODO: Verify the account before saving a session.
        parser.error("Login is not available yet")''')
    storage = storage.replace('TASKS =', '''# TODO: Keep a separate task file for each signed-in account.
TASKS =''')
    (folder / "todo.py").write_text(cli, encoding="utf-8", newline="\n")
    (folder / "storage.py").write_text(storage, encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="New or empty demo directory")
    args = parser.parse_args()
    folder = args.folder.expanduser().resolve()
    try:
        make_demo(folder)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Cannot create demo: {exc}\n")
    print(f"Created demo repository: {folder}")


if __name__ == "__main__":
    main()
