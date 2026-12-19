# Previously On build log

## 2026-12-19 · Phase 1

Model: GPT-6.3 Astra

Initialized the project repository and added the supplied spec, MIT license and ignore rules.
Built `scripts/make_demo.py` and generated Pocket List in `.git/previously-on/tmp/pocket-list`.
Only the demo repository received commits.

Verified on Windows with Python 3.12.10:

- Git reported eight commits dated December 5 through December 14, 2026.
- `storage.py` and `todo.py` had unstaged login work with two TODO comments.
- In a disposable copy, add, list, done, list --all and remove passed. Login exited
  with `Login is not available yet` as intended. The generator refused a nonempty folder.

Failures: none unexpected. Git warned about LF-to-CRLF conversion on Windows.
macOS and Linux were not tested.

After approval: added LF rules for both repositories and generated the sibling
`previously-on-demo`. Git showed LF in the index and working tree for all five
demo files, eight commits and two modified files. The conversion warnings stopped.

## 2026-12-19 · Phase 2: collect

Model: GPT-6.3 Astra

Committed approved Phase 1 locally as 9247a17. Built `scripts/collect.py`,
`tests/test_collect.py` and collector documentation in `README.md`. The collector
writes repo metadata, up to 15 commit subjects, changed and untracked filenames,
and prioritized TODO/FIXME comments to the Git directory's `previously-on/facts.json`.

Checks on Windows with Python 3.12.10 and Git 2.56.1:

- `python -B -m unittest discover -s tests -v`: 11 tests passed in 15.562s.
  Two CLI runs preserved file contents and modification times, including the Git index.
- `python scripts/collect.py ../previously-on-demo`: main, five days since the
  last commit, eight commits, two modified files and two TODOs. The demo's Git
  status still showed only `storage.py` and `todo.py` modified.

What failed: manual checks found false positives for a variable named `todo`,
a quoted comment and an ordinary long path. Fixed these and added regression
coverage. Secret masking and comment detection remain heuristic. macOS and
Linux were not tested.

### Phase 2 review · 2026-12-19

Model: GPT-6.3 Astra

Preserved ordinary security terminology and test names while masking credentials.
Added a `gap` fact sourced to the latest commit and guarded `Path.open` directly
as well as `io.open` for Python 3.10 compatibility.

External check (outside Droid): the user reported 13/13 passing on Linux with
Python 3.10.12 and a fake identity supplied through environment variables before
the fixture change. Droid's initial Ubuntu run failed in seven fixture setups
because Git had no identity. Test history now imports synthetic authors and
committers without changing the machine's Git configuration.

The fixture helper supplies `Test <test@example.invalid>` for both fields via
`git fast-import`, not environment overrides. The filter test now uses a
command-scoped filter instead of writing a config file. Removed the README
requirement for a configured identity.

Reran `python -B -m unittest discover -s tests -v` (`python3` on Ubuntu):

- Windows, Python 3.12.10: 13/13 passed in 16.817s.
- Ubuntu (WSL), Python 3.14.4: 13/13 passed in 14.481s.

Both runs checked the author and committer stored in the fixture. No failures
on rerun. macOS was not tested.

## 2026-12-19 · Phase 3: write and check

Model: GPT-6.3 Astra

Committed Phase 2 locally as 41179c6. Added the five-card story format and
writing instructions in `STORY.md`, the checker and checked retry template in
`scripts/check.py`, and tests. The collector now supplies a repo citation and
conditional no-history and no-work citations so even an empty snapshot can
support every line. Older snapshots need to be collected again.

`python -B -m unittest discover -s tests -v` (`python3` on Ubuntu):

- Windows, Python 3.12.10: 22/22 passed in 22.771s.
- Ubuntu (WSL), Python 3.14.4: 22/22 passed in 16.736s.

Checked valid stories, missing and unknown IDs, nine versus ten words, card
counts, invalid JSON, and valid and failed retries. Verified template output
on empty, uncommitted, clean and dirty repositories. No unexpected failures.
macOS was not tested.

Wrote the demo story by hand next to the refreshed facts. The checker printed
`Story OK` on the first draft. Reviewed all eight lines against their cited
facts; the longest had eight words. The checker does not establish whether
prose follows from a source. Demo status still listed only `storage.py` and
`todo.py` as modified.

### Phase 3 review · 2026-12-19

Model: GPT-6.3 Astra

External check (outside Droid): the user reported 22/22 passing on Linux
with Python 3.10.12 before these revisions.

Generalized the narrator's voice and put gaps of three days or more last in
`happened`, including in the checker and template. Generated the new sibling
`pocket-list` without changing `previously-on-demo`. All eight requested lines
matched the fresh snapshot, including `g1` (five days).

`python -B -m unittest discover -s tests -v`: 23/23 passed on Windows
(Python 3.12.10, 20.252s) and Ubuntu WSL (`python3` 3.14.4, 18.153s).
`python -B scripts/check.py ../pocket-list` printed `Story OK`. No failures.
