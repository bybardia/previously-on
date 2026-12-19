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
