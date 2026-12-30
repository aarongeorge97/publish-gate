"""The gate. It reads a git repo and a rules file, and changes neither."""
import json
import re
import subprocess
from pathlib import Path

# Shapes that are private in any repo. Your own names go in the rules file, which stays out of the repo.
SHAPES = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "GitHub token": r"\bgh[pousr]_[A-Za-z0-9]{20,}",
    "AWS key": r"\bAKIA[0-9A-Z]{16}\b",
    "home folder": r"/(?:Users|home)/[a-z][\w.-]*",
}


class GateError(Exception):
    """The gate could not do its job, so nothing may be published."""


def git(repo, *args):
    r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    if r.returncode:
        raise GateError(f"git {args[0]} failed: {r.stderr.strip()}")
    return r.stdout


def load_rules(path, repo):
    path, repo = Path(path).resolve(), Path(repo).resolve()
    if repo in path.parents and path.name in {Path(n).name for n in git(repo, "ls-files", "-co", "--exclude-standard").splitlines()}:
        raise GateError(f"{path.name} lists your private names and would be published with the repo. Move it outside or ignore it")
    try:
        rules = json.loads(path.read_text())
        block = [re.compile(p, re.I) for p in rules["block"]]
        rules["allow"] = [(a["file"], re.compile(a["pattern"], re.I)) for a in rules.get("allow", [])]
    except (OSError, ValueError, KeyError, TypeError, re.error) as e:
        raise GateError(f"cannot read the rules: {type(e).__name__}: {e}") from None
    if not block or not rules.get("control"):
        raise GateError("the rules need at least one block pattern and a control sentence")
    rules["block"] = [("blocked word", p) for p in block] + [(k, re.compile(v)) for k, v in SHAPES.items()]
    prove(rules)
    return rules


def prove(rules):
    """Every one of your patterns must find itself in the control sentence. A scanner that finds nothing may be broken."""
    for kind, p in rules["block"]:
        if kind == "blocked word" and not p.search(rules["control"]):
            raise GateError(f"pattern {p.pattern!r} did not match the control sentence, so it is not known to work")


def scan_text(name, text, rules):
    """Findings name the file, line and kind, never the text, so the report is safe to paste."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        for kind, p in rules["block"]:
            hits = [m.span() for m in p.finditer(line)]
            ok = [m.span() for f, a in rules["allow"] if f == name for m in a.finditer(line)]
            if any(not any(a <= x and y <= b for a, b in ok) for x, y in hits):
                out.append((f"{name}:{n}", kind))
    return out


def dead_links(repo, name, text, published):
    found = re.findall(r'(?:href|src)="([^"]+)"', text) if name.endswith((".html", ".htm")) else []
    if name.endswith(".md"):
        found = re.findall(r"\]\(([^)\s]+)\)", re.sub(r"```.*?```", "", text, flags=re.S)) + re.findall(r'(?:href|src)="([^"]+)"', text)
    out = []
    for link in found:
        path = re.split(r"[?#]", link)[0]
        if not path or re.match(r"[a-z][a-z0-9+.-]*:|//", link, re.I) or "{{" in link or "${" in link:
            continue
        target = repo / path.lstrip("/") if path.startswith("/") else (repo / name).parent / path
        target = target.resolve()
        if target.is_dir() and name.endswith((".html", ".htm")):
            target = target / "index.html"
        if target not in published and not any(target in p.parents for p in published):
            out.append((name, f"dead link: {link}"))
    return out


def check(repo, rules, email=None):
    """Returns (files read, findings). A finding is (where, what)."""
    repo = Path(repo).resolve()
    names = [n for n in git(repo, "ls-files", "-coz", "--exclude-standard").split("\0") if n and (repo / n).is_file()]
    published = {(repo / n).resolve() for n in names}
    read, found = 0, []
    for name in names:
        found += [(name, "blocked word in the file name") for kind, p in rules["block"] if kind == "blocked word" and p.search(name)][:1]
        try:
            text = (repo / name).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        read += 1
        found += scan_text(name, text, rules) + dead_links(repo, name, text, published)
    if not read:
        raise GateError("no text file was read, so there is nothing to vouch for")
    found += outgoing(repo, rules, email)
    return read, found


def outgoing(repo, rules, email):
    """Commits not on any remote yet: their messages, and who they say wrote them."""
    if not subprocess.run(["git", "rev-parse", "-q", "--verify", "HEAD"], cwd=repo, capture_output=True).stdout:
        return []
    out = []
    log = git(repo, "log", "HEAD", "--not", "--remotes", "--format=%h%x1f%ae%x1f%ce%x1f%B%x00")
    for entry in filter(None, (e.strip("\n") for e in log.split("\0"))):
        sha, author, committer, message = entry.split("\x1f", 3)
        out += scan_text(f"commit {sha}", message, rules)
        if email and {author, committer} != {email}:
            out.append((f"commit {sha}", "author or committer is not the address you publish with"))
    return out
