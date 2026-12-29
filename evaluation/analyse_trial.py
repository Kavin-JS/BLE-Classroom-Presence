"""Compare a real class, recorded in data/trace.csv, with a manual log.

    python3 evaluation/analyse_trial.py data/trace.csv truth.csv START END

START and END are local times such as 2027-01-12T09:00:00. truth.csv has one row
per stay in the room: device_name,entered,left (same time format). A registered
phone that never came gets one row with both times empty. See FIELD_TRIAL.md.
"""
import csv
import sys
from datetime import datetime

import simulate


def seconds(text, start):
    return (datetime.fromisoformat(text) - start).total_seconds()


def should_be_present(stays, length):
    """The policy applied to the manual log: 75% of class, no gap of 5 minutes."""
    stays = sorted((max(a, 0), min(b, length)) for a, b in stays if b > 0 and a < length)
    if not stays:
        return False
    ends = [b for _, b in stays]
    gaps = [a - b for b, (a, _) in zip(ends, stays[1:])] + [length - ends[-1]]
    return sum(b - a for a, b in stays) >= 0.75 * length and max(gaps) < 300


def main(trace_path, truth_path, start, end):
    start = datetime.fromisoformat(start)
    length = int(seconds(end, start))
    if length <= 0:
        sys.exit("END must be after START")
    truth = {}
    with open(truth_path, newline="") as f:
        for r in csv.DictReader(f):
            stays = truth.setdefault(r["device_name"], [])
            if r["entered"]:
                stays.append((seconds(r["entered"], start), seconds(r["left"], start)))
    index = {d: i for i, d in enumerate(truth)}
    events = []
    with open(trace_path, newline="") as f:
        for r in csv.DictReader(f):
            t = seconds(r["time"], start)
            if 0 <= t < length and (r["kind"] == "heartbeat" or r["device_name"] in index):
                events.append((t, r["node_id"], index.get(r["device_name"])))
    if not events:
        sys.exit("No observations in the trace between START and END")
    events.sort(key=lambda e: e[0])

    simulate.init()
    simulate.T0, simulate.CLASS_SEC = start, length
    want = [should_be_present(s, length) for s in truth.values()]
    for policy in ("full", "single", "either"):
        got = simulate.decide(events, len(truth), policy)
        fa = sum(w and not g["present"] for w, g in zip(want, got))
        fp = sum(g["present"] and not w for w, g in zip(want, got))
        print(f"{policy:7} false ABSENT {fa}/{sum(want)}   false PRESENT {fp}/{len(want) - sum(want)}")
        if policy == "full":
            for device, w, g in zip(truth, want, got):
                print(f"   {device:20} should be {'PRESENT' if w else 'ABSENT':8}"
                      f"got {'PRESENT' if g['present'] else 'ABSENT':8}{g['pct']}% in range,"
                      f" longest gap {g['gap']} s, {g['skipped']} checks skipped")
    for node in simulate.NODES:
        beats = [t for t, n, i in events if n == node and i is None]
        steps = sorted(b - a for a, b in zip(beats, beats[1:]))
        if steps:
            print(f"{node}: median {steps[len(steps) // 2]:.1f} s between heartbeats, longest {steps[-1]:.1f} s")


def self_check():
    assert should_be_present([(0, 3600)], 3600)
    assert not should_be_present([(0, 1800), (2280, 3600)], 3600)  # 8 min gap
    assert not should_be_present([(0, 300)], 3600)
    assert not should_be_present([], 3600)


if __name__ == "__main__":
    self_check()
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
