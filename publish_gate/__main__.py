"""Usage: python -m publish_gate REPO --rules RULES.json [--email ADDRESS]

Exit code: 0 clean, 1 something to fix, 2 the gate could not do its job. Push only on 0.
"""
import sys

from .gate import GateError, check, load_rules


def main(argv):
    opts = {argv[i]: argv[i + 1] for i in range(1, len(argv) - 1, 2)}
    if len(argv) % 2 == 0 or "--rules" not in opts or set(opts) - {"--rules", "--email"}:
        print(__doc__)
        return 2
    try:
        read, found = check(argv[0], load_rules(opts["--rules"], argv[0]), opts.get("--email"))
    except (GateError, OSError) as e:
        print(f"GATE FAILED, publish nothing: {e}")
        return 2
    print(f"control ok, {read} text files read, {len(found)} to fix")
    for where, what in found:
        print(f"- {where}: {what}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
