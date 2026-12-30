# publish-gate

[![ci](https://github.com/aarongeorge97/publish-gate/actions/workflows/ci.yml/badge.svg)](https://github.com/aarongeorge97/publish-gate/actions/workflows/ci.yml)

**An agent can publish faster than you can read. This is the check that runs before the push.**

It reads a git repo and answers one question: is there anything here that should not be public? It looks for the names you list, secrets, home-folder paths, dead local links, and commits written under the wrong email address.

```console
$ python -m publish_gate ../my-repo --rules ~/private/rules.json --email me@users.noreply.github.com
control ok, 41 text files read, 3 to fix
- docs/notes.md:12: blocked word
- README.md: dead link: docs/setup.md
- commit 4f1c2aa: author or committer is not the address you publish with
```

Exit code 0 means clean, 1 means something to fix, 2 means the gate could not do its job. Push only on 0.

## Four choices that matter

1. **It tests its own patterns on every run.** Your rules file holds a control sentence, and every one of your patterns must match it. A pattern with a typo finds nothing, which looks exactly like a clean repo. Here it stops the gate.
2. **It never prints what it found.** A finding gives the file, the line and the kind. A report that quotes the private name is one more place the name has leaked to.
3. **It refuses a rules file that would be published.** That file is a list of every name you want kept private.
4. **It checks commits, not only files.** A commit carries your email address and a message. Neither shows up when you read the files.

## Your rules

```json
{
  "block": ["acme foods", "\\bjordan example\\b", "@example-corp\\.com"],
  "control": "Jordan Example (jordan@example-corp.com) sent the Acme Foods invoice",
  "allow": [{"file": "docs/history.md", "pattern": "acme foods tower"}]
}
```

Patterns are regular expressions and ignore case. `allow` covers one phrase in one file, not the whole file. Keep the file outside the repo, or ignored by git.

## What it misses

This follows a private version that was used on the author's own repos. That version passed files that a slower read then stopped. So:

- **It finds words you thought of.** It cannot judge meaning. Sample data can be private even when no name in it is on your list. A person, or a second model told to look for that, has to read for meaning.
- **It reads the current files and the commits not yet pushed.** Old history needs its own scan.
- **It skips pictures and other binary files.** A screenshot can show anything.
- **It knows three secret formats** (private keys, GitHub tokens, AWS keys), plus home-folder paths. Use a dedicated secret scanner as well.
- **It checks local links only**, and not `#section` anchors.

## Tests

```bash
python -m unittest discover -s tests -t .
python tools/planted_bugs.py        # plants 22 bugs, one at a time; the tests must catch each
```

18 tests, each on a real temporary git repo. Python 3.9+, standard library only. Built with Claude Code.

MIT licensed.
