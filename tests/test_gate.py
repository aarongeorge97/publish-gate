import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from publish_gate.__main__ import main
from publish_gate.gate import GateError, load_rules

ME = "me@users.noreply.example"
RULES = json.loads((Path(__file__).resolve().parent.parent / "examples" / "rules.json").read_text())


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()
        self.repo, self.rules = self.top / "repo", self.top / "rules.json"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Me")
        self.git("config", "user.email", ME)
        self.write("README.md", "hello\n")
        self.write_rules()

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.repo, check=True, capture_output=True, text=True).stdout

    def write(self, name, text):
        p = self.repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text) if isinstance(text, bytes) else p.write_text(text, encoding="utf-8")

    def write_rules(self, **changes):
        self.rules.write_text(json.dumps({**RULES, **changes}))

    def commit(self, message="work"):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def gate(self, *extra):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            code = main([str(self.repo), "--rules", str(self.rules), *extra])
        return code, said.getvalue()


class Text(Case):
    def test_clean(self):
        self.assertEqual(self.gate(), (0, "control ok, 1 text files read, 0 to fix\n"))

    def test_a_blocked_word_gives_the_line_and_never_the_word(self):
        self.write("notes.txt", "fine\nship to ACME Foods\n")
        code, said = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("notes.txt:2: blocked word", said)
        self.assertNotIn("acme", said.lower())

    def test_untracked_files_count_and_ignored_ones_do_not(self):
        self.write(".gitignore", "secret.txt\n")
        self.write("secret.txt", "acme foods")
        self.assertEqual(self.gate()[0], 0)
        self.write("new.txt", "acme foods")
        self.assertEqual(self.gate()[0], 1)

    def test_a_blocked_word_in_a_file_name(self):
        self.write("jordan example.txt", "x")
        self.assertIn("file name", self.gate()[1])

    def test_allow_covers_one_phrase_in_one_file(self):
        self.write("docs/history.md", "the acme foods tower")
        self.assertEqual(self.gate()[0], 0)
        self.write("docs/history.md", "the acme foods tower, and acme foods")
        self.assertEqual(self.gate()[0], 1)
        self.write("docs/history.md", "x")
        self.write("other.md", "the acme foods tower")
        self.assertEqual(self.gate()[0], 1)

    def test_shapes(self):
        for kind, text in (("private key", "-----BEGIN RSA " + "PRIVATE KEY-----"), ("GitHub token", "ghp_" + "a1" * 12),
                           ("AWS key", "AKIA" + "ABCD" * 4), ("home folder", "/Use" + "rs/sam/x"), ("home folder", "/ho" + "me/sam/x")):
            self.write("a.txt", text)
            self.assertIn(f"a.txt:1: {kind}", self.gate()[1])

    def test_binary_files_are_skipped(self):
        self.write("a.png", b"\x89PNG\xff\xfe")
        self.assertIn("1 text files read", self.gate()[1])


class Links(Case):
    def test_markdown(self):
        self.write("README.md", "[a](docs/a.md#top) [b](https://example.com) [c](#here) [d](docs) [e](gone.md)\n```\n[x](not-a-link.md)\n```\n")
        self.write("docs/a.md", "[up](../README.md) [root](/docs/a.md)")
        self.assertEqual(self.gate()[1].splitlines()[1:], ["- README.md: dead link: gone.md"])

    def test_html_folder_needs_an_index(self):
        self.write("index.html", '<a href="blog/">b</a><img src="//cdn.example/x.png"><a href="mailto:x">m</a>')
        self.write("blog/post.html", "x")
        self.assertIn("dead link: blog/", self.gate()[1])
        self.write("blog/index.html", "x")
        self.assertEqual(self.gate()[0], 0)

    def test_a_link_to_an_ignored_file_is_dead(self):
        self.write(".gitignore", "local.md\n")
        self.write("local.md", "x")
        self.write("README.md", "[l](local.md)")
        self.assertIn("dead link: local.md", self.gate()[1])


class Commits(Case):
    def test_message_and_address_of_commits_not_pushed(self):
        self.commit("for Acme Foods")
        code, said = self.gate("--email", ME)
        self.assertEqual(code, 1)
        self.assertRegex(said, r"commit \w+:1: blocked word")
        self.assertNotIn("not the address", said)

    def test_the_wrong_address(self):
        self.commit()
        self.assertEqual(self.gate("--email", ME)[0], 0)
        self.git("-c", "user.email=me@laptop.local", "commit", "-q", "--amend", "--no-edit")
        self.assertIn("not the address", self.gate("--email", ME)[1])
        self.assertEqual(self.gate()[0], 0)

    def test_pushed_commits_are_not_reported_again(self):
        self.commit("for Acme Foods")
        subprocess.run(["git", "init", "-q", "--bare", str(self.top / "remote")], check=True)
        self.git("remote", "add", "origin", str(self.top / "remote"))
        self.git("push", "-q", "origin", "HEAD")
        self.assertEqual(self.gate()[0], 0)


class Refusals(Case):
    def refused(self, *extra):
        code, said = self.gate(*extra)
        self.assertEqual(code, 2)
        return said

    def test_a_pattern_the_control_does_not_prove(self):
        self.write_rules(block=[*RULES["block"], "new name"])
        self.assertIn("not known to work", self.refused())

    def test_rules_that_would_check_nothing(self):
        for bad in ({"block": []}, {"control": ""}, {"block": ["("]}):
            self.write_rules(**bad)
            self.refused()
        self.rules.write_text("not json")
        self.refused()
        self.rules.unlink()
        self.refused()

    def test_rules_inside_the_repo(self):
        inside = self.repo / "rules.json"
        inside.write_text(self.rules.read_text())
        with self.assertRaises(GateError):
            load_rules(inside, self.repo)
        self.write(".gitignore", "rules.json\n")
        self.assertTrue(load_rules(inside, self.repo))

    def test_nothing_to_read_is_not_clean(self):
        (self.repo / "README.md").unlink()
        self.assertIn("nothing to vouch for", self.refused())

    def test_not_a_repo_and_bad_arguments(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(self.top), "--rules", str(self.rules)]), 2)
            self.assertEqual(main([]), 2)
            self.assertEqual(main([str(self.repo)]), 2)
        self.refused("--emial", ME)


if __name__ == "__main__":
    unittest.main()
