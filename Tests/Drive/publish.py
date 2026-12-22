"""Gathers the driver's results (Builds/Drive/results/<plan id>.json) into the file the plan's page reads beside
index.html, claude-results.json: {"checks": {"M12": {verdict, when, build, checks: [{ok, expected, seen}], forPerson,
error, notes}}}.

    python3 publish.py            # writes Builds/Drive/claude-results.json and prints the tally

Then publish that file with the page (the claude-artifacts publish_files tool, as claude-results.json).
"""

import collections
import glob
import json
import os

from drive import PROJECT

RESULTS = os.path.join(PROJECT, "Builds", "Drive", "results")
OUT = os.path.join(PROJECT, "Builds", "Drive", "claude-results.json")


def main():
    checks = {}
    for path in glob.glob(os.path.join(RESULTS, "*.json")):
        r = json.load(open(path))
        checks[r["id"]] = {
            "verdict": r["verdict"],
            "when": r["when"],
            "build": r["build"],
            "checks": [{"ok": e["ok"], "expected": e["expected"], "seen": e["seen"]} for e in r["expectations"]],
            "forPerson": r["forPerson"],
            "error": r["error"],
            "notes": [n for n in r.get("notes", []) if not n.startswith("Traceback")],
        }
    # a path under the home folder names its owner
    text = json.dumps({"checks": checks}, ensure_ascii=False, separators=(",", ":")).replace(os.path.expanduser("~"), "~")
    with open(OUT, "w") as f:
        f.write(text)
    tally = collections.Counter(c["verdict"] for c in checks.values())
    print("%d results: %s -> %s" % (len(checks), ", ".join("%d %s" % (n, v) for v, n in tally.most_common()), OUT))


if __name__ == "__main__":
    main()
