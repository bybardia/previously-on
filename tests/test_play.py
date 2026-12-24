from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.check import template
from scripts.collect import Repository, write_json
from scripts.play import main, render


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.text = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)

    def handle_data(self, data):
        self.text.append(data)


class PlayTests(unittest.TestCase):
    def setUp(self):
        self.data = {"repo": "notes", "days_since_last_commit": 5, "facts": [
            {"id": "r1", "type": "repo", "source": {"file": "facts.json", "line": 2}},
            {"id": "c1", "type": "commit", "source": {"commit": "abcdef0123456789"}},
            {"id": "g1", "type": "gap", "source": {"commit": "abcdef0123456789"}},
            {"id": "t2", "type": "todo", "source": {"file": "notes.py", "line": 42}},
        ]}
        self.story = {
            "title": [{"text": "Previously on notes", "fact_ids": ["r1"]}],
            "happened": [{"text": "Add notes.", "fact_ids": ["c1"]},
                         {"text": "Five days since the last commit.", "fact_ids": ["g1"]}],
            "unfinished": [{"text": "A note asks for sorting.", "fact_ids": ["t2"]}],
            "cliffhanger": [{"text": "What comes first?", "fact_ids": ["t2"]}],
            "next": [{"text": "Next: Review sorting.", "fact_ids": ["t2"]}],
        }

    def test_script_in_repository_story_and_source_is_literal_text(self):
        attack = '</h1><script>alert("bad")</script>&'
        self.data["repo"] = attack
        self.story["title"][0]["text"] = "Previously on " + attack
        self.story["happened"][0]["text"] = attack
        self.data["facts"][-1]["source"]["file"] = attack
        html = render(self.story, self.data)
        self.assertNotIn(attack, html)
        page = Page(html)
        self.assertEqual(page.tags.count("script"), 1)
        self.assertEqual(page.text.count(attack), 2)
        self.assertIn(attack + ":42", page.text)

    def test_long_word_and_non_english_text_survive_intact(self):
        word = "W" * 512
        self.story["happened"][0]["text"] = word
        self.story["unfinished"][0]["text"] = "東京の予定を確認する。 Привіт café नमस्ते"
        page = Page(render(self.story, self.data))
        self.assertIn(word, page.text)
        self.assertIn("東京の予定を確認する。 Привіт café नमस्ते", page.text)

    def test_offline_font_gap_and_sources_come_from_facts(self):
        self.story["happened"][1]["text"] = "Time passed."
        html = render(self.story, self.data)
        self.assertIn("data:font/ttf;base64,AAEA", html)
        self.assertIn("SIL OPEN FONT LICENSE", html)
        self.assertIn("default-src 'none'", html)
        self.assertIn('<section class="gap"', html)
        page = Page(html)
        self.assertEqual(page.text.count("abcdef0"), 2)
        self.assertEqual(page.text.count("notes.py:42"), 3)
        self.assertNotIn("link", page.tags)

    def test_snapshot_labels_are_plain_text_even_for_an_empty_repo(self):
        data = {"repo": "notes", "branch": "a<&b", "facts": [
            self.data["facts"][0],
            {"id": "h1", "type": "no_history", "source": {"file": "facts.json"}},
            {"id": "w1", "type": "no_work", "text": "No work", "source": {"file": "facts.json"}},
        ]}
        page = Page(render(template(data), data))
        self.assertIn("branch: a<&b", page.text)
        self.assertEqual(page.text.count("no commits"), 2)
        self.assertEqual(page.text.count("no open work"), 3)
        self.assertNotIn("facts.json", "".join(page.text))

    def test_rejected_draft_neither_replaces_nor_reopens_previous_episode(self):
        scratch = Repository(Path(__file__).resolve().parents[1]).output_dir()
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=folder, check=True)
            directory = Repository(Path(folder)).output_dir()
            write_json(directory / "facts.json", self.data)
            write_json(directory / "story.json", self.story)
            with patch.object(sys, "argv", ["play.py", folder]), \
                    patch("webbrowser.open", return_value=True) as browser, \
                    patch("sys.stdout"), patch("sys.stderr"):
                main()
                output = directory / "episode.html"
                browser.assert_called_once_with(output.as_uri())
                before = output.read_bytes()
                self.story["next"][0]["fact_ids"] = ["missing"]
                write_json(directory / "story.json", self.story)
                with self.assertRaises(SystemExit) as rejected:
                    main()
                self.assertEqual(rejected.exception.code, 1)
                self.assertEqual(output.read_bytes(), before)
                self.assertEqual(browser.call_count, 1)


if __name__ == "__main__":
    unittest.main()
