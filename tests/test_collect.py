from datetime import date, datetime, time, timedelta
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.check import check, template
from scripts.collect import Repository, comments, mask


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "scripts" / "collect.py"
REPO = {"id": "r1", "type": "repo", "text": "tiny tasks",
        "source": {"file": "facts.json", "line": 2}}
NO_HISTORY = {"id": "h1", "type": "no_history", "text": "No commits yet",
              "source": {"file": "facts.json", "line": 4}}
NO_WORK = {"id": "w1", "type": "no_work", "text": "No changed files or task notes collected",
           "source": {"file": "facts.json", "line": 5}}


class CollectTests(unittest.TestCase):
    # These are fields in the fixture history, not process environment overrides.
    GIT_AUTHOR_NAME = GIT_COMMITTER_NAME = "Test"
    GIT_AUTHOR_EMAIL = GIT_COMMITTER_EMAIL = "test@example.invalid"

    def setUp(self):
        git_dir = subprocess.check_output(
            ["git", "rev-parse", "--git-dir"], cwd=PROJECT, text=True,
        ).strip()
        scratch = PROJECT / git_dir / "previously-on" / "tmp"
        scratch.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "tiny tasks"
        self.repo.mkdir()
        self.git("init", "-b", "main")
        self.output = self.repo / ".git" / "previously-on" / "facts.json"

    def git(self, *args, data=None):
        return subprocess.run(
            ["git", *args], cwd=self.repo, check=True, capture_output=True,
            input=data,
        ).stdout.decode("utf-8").strip()

    def write(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        return path

    def commit(self, subject="Add tasks", days=0, body=""):
        self.git("add", "-A")
        tree = self.git("write-tree")
        parent = self.git("rev-list", "-1", "--all")
        stamp = datetime.combine(date.today() - timedelta(days=days), time(12))
        when = f"{int(stamp.timestamp())} +0000"
        message = f"{subject}\n\n{body}\n"
        history = (
            "commit refs/heads/main\n"
            f"author {self.GIT_AUTHOR_NAME} <{self.GIT_AUTHOR_EMAIL}> {when}\n"
            f"committer {self.GIT_COMMITTER_NAME} <{self.GIT_COMMITTER_EMAIL}> {when}\n"
            f"data {len(message.encode('utf-8'))}\n{message}\n"
            + (f"from {parent}\n" if parent else "")
            + f'M 040000 {tree} ""\n\ndone\n'
        )
        self.git("fast-import", "--quiet", data=history.encode("utf-8"))

    def collect(self):
        path = Repository(self.repo).write()
        self.assertEqual(path, self.output)
        data = json.loads(path.read_text(encoding="utf-8"))
        facts = data["facts"]
        self.assertEqual(len({f["id"] for f in facts}), len(facts))
        for fact in facts:
            self.assertEqual(set(fact), {"id", "type", "text", "source"})
        return data

    def test_empty_repo(self):
        self.assertEqual(self.collect(), {
            "repo": "tiny tasks", "branch": "main", "days_since_last_commit": None,
            "facts": [REPO, NO_HISTORY, NO_WORK],
        })

    def test_no_commits_with_staged_and_untracked_files(self):
        self.write("tasks.py", "# TODO: Add storage\n")
        self.git("add", "tasks.py")
        self.write("notes.txt", "FIXME: explain usage\n")
        data = self.collect()
        self.assertIsNone(data["days_since_last_commit"])
        self.assertEqual(data["facts"][-2:], [REPO, NO_HISTORY])
        self.assertEqual([(f["type"], f["text"]) for f in data["facts"][:-2]], [
            ("uncommitted", "tasks.py"), ("untracked", "notes.txt"),
            ("todo", "Add storage"), ("fixme", "explain usage"),
        ])

    def test_clean_repo_and_commit_age(self):
        self.write("tasks.py", "print('not collected')\n")
        self.commit("Create the task list", days=5, body="Do not collect this body")
        self.assertEqual(self.git("log", "-1", "--format=%an <%ae>|%cn <%ce>"),
                         "Test <test@example.invalid>|Test <test@example.invalid>")
        data = self.collect()
        self.assertEqual(data["days_since_last_commit"], 5)
        self.assertEqual(data["facts"], [{
            "id": "c1", "type": "commit", "text": "Create the task list",
            "source": {"commit": self.git("rev-parse", "HEAD")},
        }, {
            "id": "g1", "type": "gap", "text": "5 days since the last commit",
            "source": {"commit": self.git("rev-parse", "HEAD")},
        }, REPO, NO_WORK])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_spaces_and_unicode_in_file_names(self):
        self.write("café notes/mañana.py", "pass\n")
        self.commit()
        self.write("café notes/mañana.py", "pass\n# TODO: 修正する\n")
        self.write("new files/東京 plan.js", "run(); // FIXME: Décrire\n")
        facts = self.collect()["facts"]
        self.assertEqual([f["text"] for f in facts[1:-2]], [
            "café notes/mañana.py", "new files/東京 plan.js", "修正する", "Décrire",
        ])
        self.assertEqual(facts[3]["source"], {"file": "café notes/mañana.py", "line": 2})
        self.assertEqual(facts[4]["source"], {"file": "new files/東京 plan.js", "line": 1})

    def test_preserve_ordinary_security_terms_and_test_names(self):
        for text in (
            "Fix token refresh", "Reset password flow", "Add bearer support",
            "Rotate api key handling", "update test_login_fails_when_session_has_expired",
        ):
            with self.subTest(text=text):
                self.assertEqual(mask(text), text)

    def test_mask_assignments_bearer_credentials_prefixes_and_random_tokens(self):
        for secret in (
            "password=hunter2", "API_KEY: abc123", "Authorization: Bearer <token>",
            "Authorization: Bearer test.value.123", "Bearer xY5F7c8A1tKr3Qv9",
            "Authorization: Basic YWJjOmRlZg==", "Authorization: Token abc123",
            "sk-test-12345678", "ghp_1234567890", "github_pat_demo123",
            "AKIAEXAMPLE000000000", "glpat-example123", "xoxb-demo1234",
            "Tj8vQm26E9az7LgR53C4tUB0xwAHWk9u", "f7c891a22b6ab0944f15dd30bc341548",
        ):
            with self.subTest(prefix=secret[:4]):
                self.assertEqual(mask(f"Remove {secret} now"), "Remove [REDACTED] now")

    def test_fake_api_key_is_masked_in_commit_and_comments(self):
        fake = "sk-test-1234567890abcdef"
        self.write("app.py", f"# TODO: rotate {fake}\n# FIXME: API_KEY=demo1234\n")
        self.commit(f"Remove {fake} from settings")
        data = self.collect()
        self.assertNotIn(fake, json.dumps(data))
        self.assertNotIn("demo1234", json.dumps(data))
        self.assertEqual(data["facts"][0]["text"], "Remove [REDACTED] from settings")
        self.assertEqual(data["facts"][1]["text"], "rotate [REDACTED]")

    def test_env_and_key_files_are_never_opened(self):
        self.write(".env", "# TODO: tracked secret\n")
        self.commit()
        protected = {
            self.write(name, "# TODO: never read this\n")
            for name in (".env", "dev/.env.local", "server.key", "id_ed25519", "private.pem",
                         "AuthKey_ABC123.p8", "signing.pk8")
        }
        self.write("safe.py", "# TODO: visible\n")
        original_io = io.open
        original_path = Path.open
        opened = []

        def guarded_open(file, *args, **kwargs):
            if not isinstance(file, int):
                path = Path(file)
                opened.append(path)
                self.assertNotIn(path, protected)
            return original_io(file, *args, **kwargs)

        # Python 3.10 can bypass io.open when pathlib opens a file.
        def guarded_path_open(path, *args, **kwargs):
            opened.append(path)
            self.assertNotIn(path, protected)
            return original_path(path, *args, **kwargs)

        with patch.object(Path, "open", guarded_path_open), patch("io.open", guarded_open):
            facts = self.collect()["facts"]
        self.assertIn(self.repo / "safe.py", opened)
        self.assertEqual([f["text"] for f in facts if f["type"] not in {"gap", "repo"}],
                         ["Add tasks", "safe.py", "visible"])

    def test_ignored_files_binary_data_and_non_comment_text(self):
        self.write(".gitignore", "ignored/\n*.log\n")
        self.write("ignored/config.py", "# TODO: invisible\n")
        self.write("debug.log", "FIXME: invisible\n")
        self.write("image.bin", "\0\n# TODO: invisible\n")
        self.write("safe.py", 'todo = []\nprint("# TODO: sample string")\n'
                   'print("TODO: not a comment")  # FIXME: real comment\n')
        facts = self.collect()["facts"]
        self.assertEqual([f["text"] for f in facts[:-2]], [
            ".gitignore", "image.bin", "safe.py", "real comment",
        ])

    def test_nested_paths_and_task_names_survive_redaction(self):
        name = "documentation/architecture/decisions/overview.md"
        self.write(name, "<!-- TODO: Document task-handlers -->\n")
        file, comment, repo, history = self.collect()["facts"]
        self.assertEqual((repo, history), (REPO, NO_HISTORY))
        self.assertEqual(file["text"], name)
        self.assertEqual(comment["source"], {"file": name, "line": 1})
        self.assertEqual(comment["text"], "Document task-handlers")

    def test_block_tasks_stop_before_the_following_code(self):
        self.write("app.js", '/* TODO: simplify */ const after = 123;\n')
        self.write("index.html", '<!-- FIXME: heading --> <div>private</div>\n')
        notes = [f["text"] for f in self.collect()["facts"] if f["type"] in {"todo", "fixme"}]
        self.assertEqual(notes, ["simplify", "heading"])

    def test_recent_files_first_and_fifteen_commit_limit(self):
        self.write("a.py", "# TODO: older\n")
        self.write("b.py", "pass\n")
        self.commit("Oldest")
        for n in range(14):
            self.commit(f"Milestone {n}")
        self.write("z.py", "# TODO: recent\n")
        self.commit("Newest")
        self.write("b.py", "# FIXME: working tree\n")
        self.write("x.py", "# TODO: untracked\n")
        facts = self.collect()["facts"]
        self.assertEqual([f["text"] for f in facts if f["type"] == "commit"],
                         ["Newest"] + [f"Milestone {n}" for n in reversed(range(14))])
        self.assertEqual([f["source"] for f in facts if f["type"] == "gap"],
                         [{"commit": self.git("rev-parse", "HEAD")}])
        self.assertEqual([f["text"] for f in facts if f["type"] in {"todo", "fixme"}],
                         ["working tree", "untracked", "recent", "older"])

    def test_file_and_note_limits_are_independent_and_stop_mid_file(self):
        self.write("z.py", "# FIXME: staged\n")
        self.git("add", "z.py")
        for i in range(19):
            self.write(f"a{i:02}.py", "pass\n")
        exact = self.collect()
        self.assertNotIn("files_omitted", exact)
        self.assertNotIn("note_scan_stopped", exact)

        self.write("b.py", "".join(f"# TODO: note {i}\n" for i in range(30)))
        self.write("c.py", "# FIXME: never scanned\n")

        def guarded(path):
            self.assertNotEqual(path.name, "c.py")
            for note in comments(path):
                self.assertLess(note[1], 20, "read beyond the twentieth combined note")
                yield note

        with patch("scripts.collect.comments", guarded):
            data = self.collect()
        files = [f["text"] for f in data["facts"] if f["type"] in {"uncommitted", "untracked"}]
        notes = [f["text"] for f in data["facts"] if f["type"] in {"todo", "fixme"}]
        self.assertEqual(files, ["z.py"] + [f"a{i:02}.py" for i in range(19)])
        self.assertEqual(notes, ["staged"] + [f"note {i}" for i in range(19)])
        self.assertEqual(data["files_omitted"], 2)
        self.assertTrue(data["note_scan_stopped"])
        check(template(data), data)

    def test_user_files_and_index_unchanged_across_repeated_cli_runs(self):
        self.write("src/one.py", "pass\n")
        self.write("two.py", "pass\n")
        self.write(".gitignore", "*.log\n")
        self.commit()
        self.write("src/one.py", "# TODO: staged\n")
        self.git("add", "src/one.py")
        self.write("src/one.py", "# TODO: unstaged\n")
        (self.repo / "two.py").unlink()
        self.write("note.txt", "unchanged\n")
        self.write("debug.log", "ignored\n")

        def snapshot():
            return {
                path.relative_to(self.repo): (path.read_bytes(), path.stat().st_mtime_ns)
                for path in self.repo.rglob("*") if path.is_file()
                and self.output.parent not in path.parents
            }

        before = snapshot()
        for _ in range(2):
            subprocess.run([sys.executable, "-B", str(SCRIPT)], check=True,
                           cwd=self.repo / "src", capture_output=True)
            self.assertEqual(snapshot(), before)
            facts = json.loads(self.output.read_text(encoding="utf-8"))["facts"]
            self.assertEqual([f["text"] for f in facts[1:-2]],
                             ["src/one.py", "two.py", "note.txt", "unstaged"])

    def test_detached_head_and_configured_filter(self):
        self.write("tasks.txt", "before\n")
        self.commit()
        self.git("switch", "--detach")
        self.write(".gitattributes", "*.txt filter=probe\n")
        self.write("tasks.txt", "after!\n")
        run = subprocess.run

        def with_filter(command, **kwargs):
            if kwargs.get("cwd") == self.repo and command[0] == "git":
                command = ["git", "-c", "filter.probe.clean=echo invoked > filter-ran; cat",
                           *command[1:]]
            return run(command, **kwargs)

        with patch("subprocess.run", with_filter):
            data = self.collect()
        self.assertFalse((self.repo / "filter-ran").exists())
        self.assertEqual(data["branch"], "HEAD")
        self.assertIn("tasks.txt", [f["text"] for f in data["facts"]])

    def test_template_on_empty_unborn_clean_and_dirty_snapshots(self):
        def verify():
            data = self.collect()
            story = template(data)
            check(story, data)
            ids = {fact["id"] for fact in data["facts"]}
            for lines in story.values():
                for line in lines:
                    self.assertTrue(line["fact_ids"])
                    self.assertTrue(set(line["fact_ids"]) <= ids)
                    self.assertLessEqual(len(line["text"].split()), 9)
            return story

        self.assertEqual(verify()["happened"][0]["fact_ids"], ["h1"])
        self.write("tasks.py", "pass\n")
        self.assertIn("Untracked: tasks.py", verify()["unfinished"][0]["text"])
        self.commit()
        clean = verify()
        self.assertEqual(clean["happened"][1]["fact_ids"], ["g1"])
        self.assertEqual(clean["unfinished"][0]["fact_ids"], ["w1"])
        self.write("tasks.py", "# FIXME: Review ordering\n")
        self.assertIn("tasks.py:1", verify()["next"][0]["text"])

    def test_invalid_json_then_failed_retry_uses_checked_template(self):
        data = self.collect()
        path = self.output.with_name("story.json")
        command = [sys.executable, "-B", str(PROJECT / "scripts" / "check.py")]

        def run(*args):
            return subprocess.run([*command, *args], cwd=self.repo, capture_output=True, text=True)

        path.write_text("{", encoding="utf-8")
        first = run()
        self.assertEqual(first.returncode, 1)
        self.assertIn("line 1 column 2", first.stderr)
        self.assertEqual(path.read_text(encoding="utf-8"), "{")
        path.write_text("{}", encoding="utf-8")
        second = run("--retry")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("Wrote checked template", second.stdout)
        checked = path.read_bytes()
        check(json.loads(checked), data)
        for args in ((), ("--retry",)):
            valid = run(*args)
            self.assertEqual(valid.returncode, 0, valid.stderr)
            self.assertIn("Story OK", valid.stdout)
            self.assertEqual(path.read_bytes(), checked)


if __name__ == "__main__":
    unittest.main()
