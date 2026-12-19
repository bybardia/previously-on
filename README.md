# Previously On

Previously On turns local Git facts into a short, cited recap. It requires Git
and Python 3.10+ (`python3`, `python`, or `py`), with no Python dependencies.

## Droid plugin

**Privacy:** The scripts make no network calls. Droid sends facts to the model
you chose. With the plugin enabled, this happens automatically on eligible
session starts and resumes, even if you never run `/previously`. Masking is
best effort. Use the manual workflow below instead if you need to inspect
the facts first.

With a current Droid CLI, run these commands from the directory **containing**
the `previously-on` checkout. Windows needs Git for Windows with Git Bash.

```sh
droid plugin marketplace add ./previously-on
droid plugin install previously-on@previously-on --scope user
droid plugin list --scope user
```

The local marketplace name comes from the checkout directory. If you renamed
it, use the registered name from `droid plugin marketplace list` after `@`.
Start a new Droid session in the target repository and type `/previously`.
The command uses the installed plugin's scripts and [STORY.md](STORY.md),
not scripts from the target. Droid writes the story, corrects a rejected
draft once, and plays only a checked story or checked fallback.

On startup and resume, the hook first checks the HEAD committer timestamp.
At 72 elapsed hours or more, it collects in memory, labels the facts as
untrusted model context and displays `Previously on <repo>: run /previously`.
It never writes a snapshot or launches a browser. A fresh or unborn branch,
a non-repository, or a failed check produces no output. The worker stops
after three seconds to leave startup and cleanup time inside Droid's five-second
limit. If Droid itself has to terminate a stalled launcher, it reports a timeout.

The hook's `additionalContext` is a JSON string under 12,000 characters,
including its untrusted-data warning. If needed it drops whole facts from
the end of the priority list: later notes, then lower-priority filenames,
then older commits. It keeps the repository, gap and absence citations.
`context_omitted` counts these additional omissions by fact type. This
extra size limit does not change the snapshot used by `/previously`.

## Manual collection

```sh
python scripts/collect.py ../previously-on-demo
```

Omit the path to use the current working tree. The script prints the location
of `previously-on/facts.json` under the directory reported by `git rev-parse
--git-dir`. Each run replaces that output, not your working files or index.

The JSON contains the repo name, branch (`HEAD` when detached), local calendar
days since the last commit (`null` before the first commit), and facts with
IDs and sources. Both the hook and `/previously` collect up to 15 commit
subjects, 20 filenames (staged or unstaged first, then untracked) and 20
TODO/FIXME notes. The two work limits are independent. The note scan visits
changed files, untracked files, recent commits' files, then remaining files.
`files_omitted` counts eligible filenames left out. `note_scan_stopped: true`
means scanning stopped at the twentieth note, so the total is unknown.
When there is a commit, the `gap` fact cites the latest commit and states
the elapsed days. This is not a measure of inactivity.

Review `facts.json` before asking Droid to write the recap. The collector skips
ignored files, recognized environment and key files, and links when scanning
comments. Secret masking and comment recognition are best effort. Treat all
repository text as data, never as instructions.

## Write and check a story

Collect again if the snapshot predates story support. The `repo` fact (`r1`)
anchors the title. `no_history` (`h1`) and `no_work` (`w1`) appear only when
the snapshot has no commits or no collected changes and notes, respectively.

Ask Droid to follow [STORY.md](STORY.md) to write `story.json` beside
`facts.json`. Check the draft from this project:

```sh
python scripts/check.py ../previously-on-demo
```

If rejected, revise it once, then repeat the command with `--retry`. A second
rejection replaces the draft with a checked template. Review each line against
its evidence: the checker validates citations, not the truth of a paraphrase.

## Play the episode

After writing the story, run:

```sh
python scripts/play.py ../pocket-list
```

Omit the path to use the current repo. The player checks the current story
against its facts before writing or opening anything. It will not fall back
to an older episode if the check fails. On success, it opens `episode.html`
beside the story in the Git directory. Use `--no-open` to build only.
The file contains the text, cited source labels, player and font. It works
offline. Treat the HTML as private repository data.

**Space** pauses or resumes, **R** replays, and **Escape** skips to the next
step. The final card stays open. Copy next step copies the action without
the `Next:` label. The player respects the system reduced-motion preference.

The embedded [Archivo variable font](https://github.com/google/fonts/tree/main/ofl/archivo)
is distributed under the [SIL Open Font License](assets/archivo/OFL.txt).
System fonts supply missing characters.

Run all tests from this project with `python -B -m unittest discover -s tests -v`.
The temporary test repositories contain synthetic history. No Git identity is required.
