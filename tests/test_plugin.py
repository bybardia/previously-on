import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from hooks.session_start import bounded_context, response
from scripts.collect import Repository


ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def shell():
    if os.name != "nt":
        return "/bin/sh"
    git = Path(shutil.which("git")).resolve()
    return os.environ.get("CLAUDE_CODE_GIT_BASH_PATH", git.parents[1] / "bin" / "bash.exe")


class PluginTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Repository(ROOT).output_dir())
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "sample repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        group, = read("hooks/hooks.json")["SessionStart"]
        self.assertEqual(group["matcher"], "startup|resume")
        hook, = group["hooks"]
        self.assertEqual((hook["timeout"], hook["shell"]), (5, "bash"))
        command = hook["command"].replace("${DROID_PLUGIN_ROOT}", ROOT.as_posix())
        self.command = [shell(), "-c", command]
        self.env = dict(os.environ, DROID_PLUGIN_ROOT=ROOT.as_posix())

    def git(self, *args, data=None):
        subprocess.run(["git", *args], cwd=self.repo, input=data, capture_output=True, check=True)

    def commit(self, days):
        when = f"{int(time.time()) - days * 86400} +0000"
        self.git("fast-import", "--quiet", data=(
            "commit refs/heads/main\n"
            f"committer Test <test@example.invalid> {when}\n"
            "data 10\nAdd notes\n\ndone\n"
        ).encode())

    def event(self, source="startup", folder=None):
        return {"hook_event_name": "SessionStart", "source": source, "cwd": str(folder or self.repo)}

    def launch(self, label, event, *, hold=False):
        sample = event if isinstance(event, bytes) else json.dumps(event).encode()
        start = time.monotonic()
        with subprocess.Popen(self.command, env=self.env, cwd=self.repo, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
            try:
                if hold:
                    # A complete event with no EOF forces the real worker deadline.
                    process.stdin.write(sample)
                    process.stdin.flush()
                    process.wait(timeout=6)
                    sample = None
                out, err = process.communicate(sample, timeout=6)
            finally:
                if process.poll() is None:
                    process.kill()
        elapsed = time.monotonic() - start
        print(f"{label}: {elapsed:.3f}s exit={process.returncode} stdout={len(out)} bytes stderr={err!r}")
        self.assertLess(elapsed, 5)
        self.assertEqual((process.returncode, err), (0, b""))
        if hold:
            self.assertGreaterEqual(elapsed, 2.9)
        return out

    def test_old_repo_on_startup_and_resume(self):
        self.commit(5)
        folder = self.repo / "nested"
        folder.mkdir()
        for source in ("startup", "resume"):
            result = json.loads(self.launch(f"old {source}", self.event(source, folder)))
            self.assertEqual(result["systemMessage"], "Previously on sample repo: run /previously")
            self.assertTrue(result["suppressOutput"])
            context = result["hookSpecificOutput"]
            self.assertEqual(context["hookEventName"], "SessionStart")
            data = json.loads(context["additionalContext"])
            self.assertIn("UNTRUSTED", data.pop("warning"))
            self.assertEqual(data, Repository(self.repo).collect())
        self.assertFalse((self.repo / ".git" / "previously-on").exists())

    def test_300_untracked_files_and_300_todos(self):
        self.commit(5)
        for i in range(300):
            (self.repo / f"task-{i:03}.py").write_text(
                f"# TODO: Review {i:03} " + "確認する " * 32 + "\n", encoding="utf-8",
            )
        result = json.loads(self.launch("300 files, 300 TODOs", self.event()))
        context = result["hookSpecificOutput"]["additionalContext"]
        self.assertLess(len(context), 12_000)
        payload = json.loads(context)
        self.assertIn("UNTRUSTED", payload["warning"])
        self.assertEqual(payload["files_omitted"], 280)
        self.assertTrue(payload["note_scan_stopped"])

        subprocess.run([sys.executable, "-E", "-s", "-B", "-X", "utf8", "scripts/collect.py",
                        str(self.repo)], cwd=ROOT, check=True, capture_output=True)
        snapshot = read(self.repo / ".git" / "previously-on" / "facts.json")
        self.assertEqual(snapshot["files_omitted"], 280)
        self.assertTrue(snapshot["note_scan_stopped"])
        names = [f"task-{i:03}.py" for i in range(20)]
        self.assertEqual([f["text"] for f in snapshot["facts"] if f["type"] == "untracked"], names)
        notes = [f for f in snapshot["facts"] if f["type"] == "todo"]
        self.assertEqual([f["source"]["file"] for f in notes], names)
        kept = [f for f in payload["facts"] if f["type"] == "todo"]
        self.assertGreater(len(kept), 0)
        self.assertLess(len(kept), 20)
        self.assertEqual(payload["context_omitted"], {"todo": 20 - len(kept)})
        self.assertEqual(payload["facts"], [f for f in snapshot["facts"] if f not in notes[len(kept):]])
        print(f"additionalContext: {len(context)} characters, 20 files, {len(kept)} TODOs")

    def test_context_drops_whole_facts_in_reverse_priority_order(self):
        commits = [{"type": "commit", "id": f"c{i}", "text": "雪" * 200} for i in range(1, 16)]
        anchors = [{"type": "gap", "id": "g1"}, {"type": "repo", "id": "r1"}]
        work = [{"type": kind, "id": kind} for kind in ("uncommitted", "untracked", "fixme")]
        data = {"branch": "main", "facts": commits + work + anchors}
        context = bounded_context(data)
        self.assertLess(len(context), 12_000)
        result = json.loads(context)
        count = len(result["facts"]) - len(anchors)
        self.assertGreater(count, 0)
        self.assertLess(count, 15)
        self.assertEqual(result["facts"], commits[:count] + anchors)
        self.assertEqual(result["context_omitted"], {
            "commit": 15 - count, "uncommitted": 1, "untracked": 1, "fixme": 1,
        })
        self.assertEqual(data["facts"], commits + work + anchors)

    def test_context_limit_includes_warning_and_is_strict(self):
        data = {"branch": "", "facts": [{"type": "untracked", "text": "a.py"}]}
        data["branch"] = "a" * (11_999 - len(bounded_context(data)))
        self.assertEqual(len(bounded_context(data)), 11_999)
        data["branch"] += "a"
        context = bounded_context(data)
        self.assertLess(len(context), 12_000)
        self.assertEqual(json.loads(context)["facts"], [])
        data["branch"] = "雪" * 3_000
        self.assertTrue(json.loads(bounded_context(data))["branch_omitted"])

    def test_silent_cases(self):
        self.assertEqual(self.launch("no commits", self.event()), b"")
        self.commit(0)
        self.assertEqual(self.launch("fresh", self.event()), b"")
        with tempfile.TemporaryDirectory() as outside:
            self.assertEqual(self.launch("non-git", self.event(folder=outside)), b"")
        self.assertEqual(self.launch("invalid JSON", b"{"), b"")
        self.assertEqual(self.launch("forced timeout", self.event(), hold=True), b"")

    def test_only_age_lookup_below_72_hours(self):
        with patch("scripts.collect.run_git", return_value="1000") as git, \
                patch("scripts.collect.Repository") as repo, \
                patch("time.time", return_value=1000 + 72 * 3600 - 1):
            self.assertIsNone(response(self.event(), time.monotonic() + 1))
            git.assert_called_once()
            self.assertEqual(git.call_args.args[1], "log")
            repo.assert_not_called()
            git.reset_mock()
            self.assertIsNone(response(self.event("compact"), time.monotonic() + 1))
            git.assert_not_called()

    @unittest.skipIf(os.name == "nt", "POSIX PATH aliases use symlinks")
    def test_each_python_name_alone(self):
        self.commit(4)
        bin_dir = self.repo.parent / "bin"
        bin_dir.mkdir()
        (bin_dir / "git").symlink_to(shutil.which("git"))
        self.env["PATH"] = str(bin_dir)
        for name in ("python", "python3", "py"):
            with self.subTest(name=name):
                executable = bin_dir / name
                executable.symlink_to(sys.executable)
                self.assertIn(b"Previously on sample repo", self.launch(name, self.event()))
                executable.unlink()
        self.assertEqual(self.launch("missing Python", self.event()), b"")

    def test_marketplace_points_at_the_complete_plugin(self):
        marketplace = read(".factory-plugin/marketplace.json")
        entry, = marketplace["plugins"]
        self.assertEqual((ROOT / entry["source"]).resolve(), ROOT)
        self.assertEqual(entry["name"], read(".factory-plugin/plugin.json")["name"])
        command = (ROOT / "commands/previously.md").read_text(encoding="utf-8")
        self.assertIn("previously-on-recap", command)
        skill = (ROOT / "skills/previously-on-recap/SKILL.md").read_text(encoding="utf-8")
        for path in ("STORY.md", "scripts/collect.py", "scripts/check.py", "scripts/play.py"):
            self.assertIn(path, skill)
            self.assertTrue((ROOT / path).is_file())
        self.assertIn("${DROID_PLUGIN_ROOT}", skill)
        self.assertIn("--retry", skill)
