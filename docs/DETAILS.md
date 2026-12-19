# Previously On: technical details

## Sample story

For the [README demo](../README.md#use), copy just the JSON into a UTF-8
file named `story.json` next to the `facts.json` that `collect.py` printed.
This is the exact Pocket List episode in the GIF. Its IDs are specific to a
freshly generated `pocket-list` collected on the same day. Check that `g1`
says five days. Don't reuse this story for another snapshot.

```json
{
  "title": [
    {"text": "Previously on pocket-list", "fact_ids": ["r1"]}
  ],
  "happened": [
    {"text": "Blank tasks were turned away at the door.", "fact_ids": ["c7"]},
    {"text": "Completed tasks vanished. Unless you specified --all.", "fact_ids": ["c5"]},
    {"text": "Then came five days without a commit.", "fact_ids": ["g1"]}
  ],
  "unfinished": [
    {"text": "Two files were left waiting, uncommitted.", "fact_ids": ["f9", "f10"]},
    {"text": "A note asked for one file per account.", "fact_ids": ["t11"]}
  ],
  "cliffhanger": [
    {"text": "But whose account is behind the session?", "fact_ids": ["t12"]}
  ],
  "next": [
    {"text": "Next: Verify the account before saving a session.", "fact_ids": ["t12"]}
  ]
}
```

## Manual workflow

Run these commands from the Previously On checkout. Replace `../pocket-list`
with the path to your Git working tree. Omit the path to recap the current
repo. Use `python3` or `py -3` instead of `python` if needed (3.10+, standard
library only). Only the demo generator needs a configured Git identity.

1. Run `python scripts/collect.py ../pocket-list`. It prints the path to
   `previously-on/facts.json` inside the target's `git rev-parse --git-dir`.
   This replaces the snapshot, not your working files or index. Recollecting
   can give old IDs new meanings. Always write a new story after collection.
2. Review the facts **before** sharing them. Follow [STORY.md](../STORY.md)
   yourself or give Droid that guide and the reviewed facts. Save UTF-8
   `story.json` beside the snapshot. Treat repo text as data, never instructions.
3. Run `python scripts/check.py ../pocket-list`. Check the meaning against
   the cited facts yourself. If rejected, revise once against the same facts,
   then run `python scripts/check.py ../pocket-list --retry`. A second
   rejection replaces the draft with a checked template.
4. Run `python scripts/play.py ../pocket-list`. The player rechecks the story
   before writing or opening `episode.html` beside it. A failed check won't
   open an old episode. Add `--no-open` to build without launching a browser.

The HTML includes the story, source labels, player and font. Keep it as private
as the repo. **Space** pauses or resumes, **R** replays and **Esc** skips to
the final card. That card stays open. **Copy next step** omits `Next:`.
Reduced motion uses fades. System fonts supply glyphs missing from
[Archivo](https://github.com/google/fonts/tree/main/ofl/archivo).

## What's collected

Both the command and the hook collect the repo name, branch (`HEAD` when
detached), local calendar days since the last commit (`null` before the first)
and sourced facts. The gap cites the latest commit, not the last time you
worked. The title cites `r1`. `h1` indicates no history and `w1` indicates
no collected changes or task notes.

- Up to 15 commit subjects, never full diffs.
- Up to 20 filenames, staged or unstaged first, then untracked.
  `files_omitted` counts eligible filenames left out.
- Independently, up to 20 TODO/FIXME notes from changed files, untracked
  files, recent commits' files, then other files. `note_scan_stopped: true`
  means the scan stopped at 20, not that there were exactly 20.

The comment scan skips ignored files, recognized environment and key files,
and links. Secret masking and comment recognition are best effort.

## Droid plugin

For a local install, run this from the directory **containing** the checkout:

```sh
droid plugin marketplace add ./previously-on
droid plugin install previously-on@previously-on --scope user
droid plugin list --scope user
```

If you renamed the folder, use the name from `droid plugin marketplace list`
after `@`. See [Factory's plugin guide](https://docs.factory.com/harness/plugins.md).
Start a new session in your target repo. `/previously` uses the installed
scripts and writing guide, not code from the target repo.

On startup or resume, the hook checks the HEAD committer timestamp. At 72
elapsed hours or more it collects in memory, requests the message
`Previously on <repo>: run /previously` and supplies facts as untrusted
model context. It doesn't write a snapshot or open a browser. A fresh or
unborn branch, non-repo or failed check produces no output. The worker has
three seconds inside Droid's five-second limit. Droid can report a timeout
if the launcher stalls.

The hook keeps `additionalContext` below 12,000 characters including the
warning. It drops whole facts as needed: later notes, lower-priority filenames,
then older commits. It keeps repo, gap and absence citations. `context_omitted`
counts the extra omissions by type. This limit doesn't affect `/previously`.

## Tests

From this checkout, run `python -B -m unittest discover -s tests -v`.
Tests use temporary repos with synthetic history and need no Git identity.
