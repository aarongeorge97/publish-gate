"""Plant one bug at a time in a copy of the code and check that the tests fail.

    python tools/planted_bugs.py        (from the repo root)

Each entry is (file, text to find, text to put in its place). A bug the tests do not notice is printed, and the exit code is 1.
"""
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUGS = [
    ("gate.py", "if repo in path.parents and", "if False and"),
    ("gate.py", "if not block or not rules.get(\"control\"):", "if False:"),
    ("gate.py", "    prove(rules)\n", "    pass\n"),
    ("gate.py", "re.compile(p, re.I) for p in rules[\"block\"]", "re.compile(p) for p in rules[\"block\"]"),
    ("gate.py", "enumerate(text.splitlines(), 1)", "enumerate(text.splitlines(), 0)"),
    ("gate.py", "if f == name for m", "for m"),
    ("gate.py", "if any(not any(", "if all(not any("),
    ("gate.py", "(f\"{name}:{n}\", kind)", "(f\"{name}:{n}\", line)"),
    ("gate.py", "re.sub(r\"```.*?```\", \"\", text, flags=re.S)", "text"),
    ("gate.py", "target = target / \"index.html\"", "pass"),
    ("gate.py", "if target not in published and", "if not target.exists() and"),
    ("gate.py", "\"ls-files\", \"-coz\", \"--exclude-standard\"", "\"ls-files\", \"-cz\""),
    ("gate.py", "\"ls-files\", \"-coz\", \"--exclude-standard\"", "\"ls-files\", \"-coz\""),
    ("gate.py", "    if not read:", "    if False:"),
    ("gate.py", "kind == \"blocked word\" and p.search(name)", "False"),
    ("gate.py", "\"--not\", \"--remotes\", ", ""),
    ("gate.py", "{author, committer} != {email}", "{committer} == {\"nobody\"}"),
    ("gate.py", "out += scan_text(f\"commit {sha}\", message, rules)", "pass"),
    ("gate.py", "path.startswith(\"/\")", "path.startswith(\"~\")"),
    ("gate.py", "\"home folder\": r\"/(?:Users|home)", "\"home folder\": r\"/(?:Users)"),
    ("__main__.py", "return 1 if found else 0", "return 0"),
    ("__main__.py", " or set(opts) - {\"--rules\", \"--email\"}", ""),
]


def survives(bug):
    name, find, put = bug
    work = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(ROOT, work / "x", ignore=shutil.ignore_patterns(".git", "__pycache__", ".ruff_cache"))
        target = work / "x" / "publish_gate" / name
        text = target.read_text()
        if find not in text:
            raise SystemExit(f"cannot plant {bug!r}: the text to replace is gone, so update tools/planted_bugs.py")
        target.write_text(text.replace(find, put, 1))
        done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=work / "x", capture_output=True)
        return done.returncode == 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    with ThreadPoolExecutor(6) as pool:
        lived = list(pool.map(survives, BUGS))
    alive = [bug for i, bug in enumerate(BUGS) if lived[i]]
    print(f"{len(BUGS) - len(alive)} of {len(BUGS)} planted bugs caught")
    for bug in alive:
        print("  survived:", bug)
    return 1 if alive else 0


if __name__ == "__main__":
    sys.exit(main())
