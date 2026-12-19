"""Validate a recap, build a single offline HTML file and open it locally."""

import argparse
from base64 import b64encode
from html import escape
from pathlib import Path
import tempfile
import webbrowser

if __package__:
    from .check import CARDS, check, read_json
    from .collect import Repository, mask
else:
    from check import CARDS, check, read_json
    from collect import Repository, mask


HERE = Path(__file__).resolve().parent
FONT = HERE.parent / "assets" / "archivo"


def source_label(fact: dict, branch: str) -> str:
    labels = {"repo": f"branch: {branch}", "no_history": "no commits", "no_work": "no open work"}
    if fact["type"] in labels:
        return labels[fact["type"]]
    source = fact["source"]
    if "commit" in source:
        return source["commit"][:7]
    return source["file"] + (f":{source['line']}" if "line" in source else "")


def render(story: dict, data: dict) -> str:
    check(story, data)
    facts = {fact["id"]: fact for fact in data["facts"]}
    cards = []
    for key in CARDS:
        for line in story[key]:
            cited = [facts[i] for i in line["fact_ids"]]
            kind = key
            if key == "happened" and any(f["type"] == "gap" for f in cited):
                kind = "gap"
            sources = dict.fromkeys(source_label(f, data.get("branch", "HEAD")) for f in cited)
            label = " · ".join(f"<bdi>{escape(s)}</bdi>" for s in sources)
            text = line["text"]
            prefix = {"title": "Previously on ", "next": "Next: "}.get(key, "")
            lead = f'<div class="lead">{prefix.rstrip()}</div>' if prefix else ""
            action = ""
            if key == "next":
                action = ('<div class="actions"><button id="copy">Copy next step</button>'
                          '<button id="replay">Replay</button></div>')
            cards.append(
                f'<section class="{kind}" aria-hidden="true">'
                f'<div class="stage"><div class="block">{lead}'
                f'<h1 dir="auto">{escape(text.removeprefix(prefix))}</h1>{action}</div></div>'
                f'<footer><span class="source">{label}</span><span class="folio"></span></footer>'
                '</section>'
            )

    font = b64encode((FONT / "Archivo.ttf").read_bytes()).decode("ascii")
    license_text = (FONT / "OFL.txt").read_text(encoding="utf-8")
    page = (HERE / "player.html").read_text(encoding="utf-8")
    return (page.replace("{{FONT}}", font).replace("{{OFL}}", escape(license_text))
            .replace("{{CARDS}}", "\n".join(cards)))


def build(repo: Path) -> Path:
    directory = Repository(repo).output_dir()
    html = render(read_json(directory / "story.json"), read_json(directory / "facts.json"))
    output = directory / "episode.html"
    stream = tempfile.NamedTemporaryFile(dir=directory, mode="w", encoding="utf-8",
                                         newline="\n", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(html)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("--no-open", action="store_true", help="build without launching a browser")
    args = parser.parse_args()
    try:
        output = build(args.repo)
        print(mask(str(output)))
        if not args.no_open and not webbrowser.open(output.as_uri()):
            parser.exit(1, "No browser opened. Open the HTML file above manually.\n")
    except (OSError, ValueError, KeyError, TypeError, webbrowser.Error) as exc:
        parser.exit(1, f"Cannot play story: {mask(str(exc))}\n")


if __name__ == "__main__":
    main()
