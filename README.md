# Previously On

Pick up where you left off with a 20-second TV recap of your Git repo.

![Pocket List recap, from blank tasks to a question about account ownership](docs/demo.gif)

## What it does

- Turns recent commits into a short, animated story.
- Puts unfinished changes and TODOs on screen with their sources.
- Ends on a cliffhanger and one next step you can copy.

## Install

You need Droid CLI, Git and Python 3.10+. On Windows, install Git for Windows with Git Bash.

**Before installing:** the plugin can send repo facts to your chosen model automatically. See [Privacy](#privacy).

[Install from GitHub](https://docs.factory.com/harness/plugins.md):

```sh
droid plugin marketplace add bybardia/previously-on
droid plugin install previously-on@previously-on --scope user
```

Tested from GitHub at [7a72c3e](https://github.com/bybardia/previously-on/commit/7a72c3e) on Windows with Droid CLI 1.38.0. The startup message appeared, and `/previously` wrote, checked and played an episode in the browser.

The desktop app didn't show the startup message.

## Use

Start a new Droid CLI session in your repo and type `/previously`. The episode opens in your browser. **Space** pauses, **R** replays and **Esc** skips to the next step.

**Try it without the plugin.** From a clone of this repo, create a sample project in a new sibling folder. This writes eight commits there using your configured Git identity.

```sh
python scripts/make_demo.py ../pocket-list
python scripts/collect.py ../pocket-list
```

Save the [sample story](docs/DETAILS.md#sample-story) as `story.json` beside the printed `facts.json`, then run:

```sh
python scripts/check.py ../pocket-list
python scripts/play.py ../pocket-list --no-open
```

Open the resulting `episode.html` in your browser. Use `python3` or `py -3` if needed.

## Privacy

The scripts make no network calls. Droid sends facts to the model you chose when you run `/previously` and automatically on startup or resume if the last commit is at least 72 hours old. Masking can miss secrets. To review facts first, use the [manual workflow](docs/DETAILS.md#manual-workflow) without the plugin.

## Limits

The recap samples up to 15 commit subjects, 20 changed or untracked filenames and 20 TODO/FIXME notes. It can't tell whether a fix worked or whether you worked between commits.

## How it works

Python collects facts. Droid writes a story with citations. A checker validates the format and references, not the prose. The player builds one offline HTML file in the Git directory. [Technical details](docs/DETAILS.md)

## How it was built

Droid wrote the code with GPT-6.3 Astra through a ChatGPT account. The idea, prompts and outside review were done with Claude.

## License

[MIT](LICENSE). The bundled Archivo font uses the [SIL Open Font License](assets/archivo/OFL.txt).
