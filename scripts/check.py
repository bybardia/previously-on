"""Check story.json against facts.json. On a failed retry, use a plain recap."""

import argparse
import json
from pathlib import Path

if __package__:
    from .collect import Repository, WORK_TYPES, is_link, mask, write_json
else:
    from collect import Repository, WORK_TYPES, is_link, mask, write_json


CARDS = {
    "title": (1, 1),
    "happened": (2, 3),
    "unfinished": (1, 2),
    "cliffhanger": (1, 1),
    "next": (1, 1),
}


def brief(text: str, limit: int) -> str:
    words = text.split()
    return " ".join(words[:limit]) + ("…" if len(words) > limit else "")


def title(repo: str) -> str:
    return "Previously on " + (brief(repo, 7) or "this repository")


def check(story: dict, data: dict) -> None:
    if not isinstance(story, dict) or story.keys() != CARDS.keys():
        raise ValueError("Expected exactly these cards: " + ", ".join(CARDS))
    kinds = {f["id"]: f["type"] for f in data["facts"]}
    for card, (low, high) in CARDS.items():
        lines = story[card]
        if not isinstance(lines, list) or not low <= len(lines) <= high:
            raise ValueError(f"{card}: expected {low} to {high} lines")
        for number, line in enumerate(lines, 1):
            where = f"{card}[{number}]"
            if not isinstance(line, dict) or set(line) != {"text", "fact_ids"}:
                raise ValueError(f"{where}: expected text and fact_ids")
            text, ids = line["text"], line["fact_ids"]
            if not isinstance(text, str) or not text.strip() or len(text.splitlines()) != 1:
                raise ValueError(f"{where}: expected one nonempty line")
            if len(text.split()) > 9:
                raise ValueError(f"{where}: more than 9 words")
            if not isinstance(ids, list) or not ids:
                raise ValueError(f"{where}: cite at least one fact id")
            if any(not isinstance(i, str) or i not in kinds for i in ids):
                raise ValueError(f"{where}: unknown fact id")
            cited = {kinds[i] for i in ids}
            if card == "title":
                if cited != {"repo"} or text != title(data["repo"]):
                    raise ValueError("title: cite the repository and use its name")
            elif card == "happened":
                if not cited <= {"commit", "gap", "no_history"}:
                    raise ValueError(f"{where}: cite history only")
                if (data.get("days_since_last_commit") or 0) >= 3:
                    if ("gap" in cited) != (number == len(lines)):
                        raise ValueError("happened: cite the gap on the last line only")
            elif not cited.intersection(WORK_TYPES | {"no_work"}):
                raise ValueError(f"{where}: cite the work or its absence")
            if card == "next" and not (text.startswith("Next: ") and text[6:].strip()):
                raise ValueError("next: expected 'Next: ' followed by an action")


def template(data: dict) -> dict:
    def line(text, fact):
        return {"text": text, "fact_ids": [fact["id"]]}

    facts = data["facts"]
    by_type = {f["type"]: f for f in facts}
    commits = [f for f in facts if f["type"] == "commit"]
    happened = [line("Commit: " + (brief(f["text"], 8) or "[untitled]"), f)
                for f in reversed(commits[:2])]
    if not commits:
        empty = by_type["no_history"]
        happened = [line("No commits yet.", empty), line("The first commit awaits.", empty)]
    elif len(commits) == 1 or (data.get("days_since_last_commit") or 0) >= 3:
        gap = by_type["gap"]
        happened.append(line(gap["text"] + ".", gap))

    notes = [f for f in facts if f["type"] in {"todo", "fixme"}]
    files = [f for f in facts if f["type"] in {"uncommitted", "untracked"}]
    if notes or files:
        labels = {"todo": "TODO", "fixme": "FIXME", "untracked": "Untracked",
                  "uncommitted": "Uncommitted"}
        work = (notes + files)[:2]
        unfinished = [line(f"{labels[f['type']]}: {brief(f['text'], 8)}", f) for f in work]
        focus = work[0]
        source = focus["source"]
        location = brief(source["file"], 6) or "the file"
        if notes:
            location += f":{source['line']}"
        question = "What becomes of this note?" if notes else "What becomes of this file?"
        action = f"Next: Review {location}"
    else:
        focus = by_type["no_work"]
        unfinished = [line(focus["text"] + ".", focus)]
        question = "What comes next?"
        action = "Next: Choose a task for the next commit."
    return {
        "title": [line(title(data["repo"]), by_type["repo"])],
        "happened": happened,
        "unfinished": unfinished,
        "cliffhanger": [line(question, focus)],
        "next": [line(action, focus)],
    }


def read_json(path: Path) -> dict:
    if is_link(path.lstat()) or not path.is_file():
        raise OSError("Expected a regular JSON file")
    return json.loads(path.read_text(encoding="utf-8"))


def run(repo: Path, retry: bool) -> str:
    directory = Repository(repo).output_dir()
    data = read_json(directory / "facts.json")
    path = directory / "story.json"
    try:
        check(read_json(path), data)
    except ValueError as error:
        if not retry:
            raise
        story = template(data)
        check(story, data)
        write_json(path, story)
        return f"Retry rejected ({error}). Wrote checked template: {path}"
    return f"Story OK: {path}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("--retry", action="store_true",
                        help="Second draft only: replace a rejected draft with a checked template")
    args = parser.parse_args()
    try:
        print(mask(run(args.repo, args.retry)))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Cannot check story: {mask(str(exc))}\n")


if __name__ == "__main__":
    main()
