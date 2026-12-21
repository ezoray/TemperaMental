"""Runs checks of the test plan in the drive build:

    python3 run.py M412 M413            # by the plan's number
    python3 run.py compose-12           # by the draft's id
    python3 run.py mac-compose-drawing  # every scripted check of a section
    python3 run.py --list               # how many checks have scripts, by section

Make the build first with Tests/Drive/build.sh. Each check starts the build afresh (its own settings wiped), so they can
run in any order; one takes a few seconds.
"""

import collections
import glob
import importlib
import os
import sys

import plan

HERE = os.path.dirname(os.path.abspath(__file__))
for path in sorted(glob.glob(os.path.join(HERE, "checks_*.py"))):
    importlib.import_module(os.path.basename(path)[:-3])


def main(names):
    by_draft, checks = plan.plan_ids()
    to_draft = {v: k for k, v in by_draft.items()}
    if names == ["--list"]:
        count = collections.Counter(checks[by_draft[d]]["section"] for d in plan.CHECKS if d in by_draft)
        total = collections.Counter(c["section"] for c in checks.values())
        for section in total:
            if count[section]:
                print("%-32s %4d of %4d" % (section, count[section], total[section]))
        print("scripted: %d of %d" % (sum(count.values()), len(checks)))
        return
    wanted = []
    for n in names:
        if n in checks:
            wanted.append(n)
        elif n in by_draft:
            wanted.append(by_draft[n])
        else:
            wanted += [pid for pid, c in checks.items() if c["section"] == n]
    order = list(checks)
    wanted = sorted(set(wanted), key=order.index)
    tally = collections.Counter()
    for pid in wanted:
        draft = to_draft.get(pid)
        if draft not in plan.CHECKS:
            print("%-6s %-14s no script" % (pid, draft))
            continue
        r = plan.run(draft, pid)
        tally[r["verdict"]] += 1
        print("%-6s %-14s %-8s %5.1fs  %s" % (pid, draft, r["verdict"], r["seconds"], checks[pid]["title"]))
        if r["error"]:
            print("         ERROR: %s" % r["error"])
        for e in r["expectations"]:
            if not e["ok"]:
                print("         NOT MET: %s\n           seen: %s" % (e["expected"], e["seen"]))
        for p in r["forPerson"]:
            print("         for you: %s" % p)
    print(", ".join("%d %s" % (n, v) for v, n in tally.most_common()))


if __name__ == "__main__":
    main(sys.argv[1:] or ["--list"])
