"""Simulated evaluation of the attendance rule.

Generates the detections and heartbeats two nodes would send, then feeds them to
the real decision code in ../server.py on a fake clock. The radio is a model
(a per-scan detection probability), NOT a measurement.

    python3 evaluation/simulate.py              writes evaluation/results.json
    python3 evaluation/simulate.py nodes_radio  reruns one experiment only
"""
import contextlib
import importlib.util
import io
import json
import math
import shutil
import sys
import tempfile
from bisect import bisect_left
from datetime import datetime, timedelta
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
T0 = datetime(2026, 1, 5, 9, 0, 0)
CLASS_SEC = 3600
# (scan seconds, idle seconds per loop) from node_1.ino and node_2.ino
NODES = {"NODE_1": (4.0, 0.5), "NODE_2": (3.0, 0.02)}
# Extra nodes, simulated only, alternate between the same two firmware timings.
FOUR = {**NODES, "NODE_3": NODES["NODE_1"], "NODE_4": NODES["NODE_2"]}
QUORUMS = {"2of2": (2, 2), "2of3": (2, 3), "2of4": (2, 4), "3of4": (3, 4)}  # (agree, nodes)
HEARTBEAT_SEC = 5.0

FULL = [(0, CLASS_SEC)]
SCENARIOS = {  # name: intervals (s) in which the phone is in the room
    "Stays whole class": FULL,
    "Arrives 8 min late": [(480, CLASS_SEC)],
    "3 min break": [(0, 1800), (1980, CLASS_SEC)],
    "Leaves for 8 min": [(0, 1800), (2280, CLASS_SEC)],
    "Checks in, leaves at 5 min": [(0, 300)],
    "Leaves at half time": [(0, 1800)],
    "Never attends": [],
    "Waits outside, near Node 1": [],
}
CORRIDOR = "Waits outside, near Node 1"


def load_server():
    """Import a temporary copy, so the project's data/ folder is never touched."""
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(HERE.parent / "server.py", tmp / "server.py")
    spec = importlib.util.spec_from_file_location("server_under_test", tmp / "server.py")
    s = importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(s)
    s.save_state_locked = lambda: None
    prune, last = s.prune_detections_locked, [None]

    def prune_once(now):  # same result, avoids re-pruning for every student
        if last[0] != now:
            prune(now)
            last[0] = now

    s.prune_detections_locked = prune_once
    return s


S = None


def init():
    global S
    S = load_server()


def link(rng, p, bursty, mean_block=30.0):
    """Return f(t) -> bool, one phone-node link with mean detection probability p."""
    if not bursty or p in (0, 1):
        return lambda t: rng.random() < p
    # Alternating clear/blocked periods with the same long-run mean p.
    edges, t = [], 0.0
    clear = rng.random() < p
    first = clear
    while t < CLASS_SEC:
        t += rng.exponential(mean_block * p / (1 - p) if clear else mean_block)
        edges.append(t)
        clear = not clear
    return lambda t: (bisect_left(edges, t) % 2 == 0) == first


def trace(rng, students, p, rtt, bursty=False, batched=False, outage=None, nodes=NODES):
    """events: (time, node, student index or None for a heartbeat)."""
    events = []
    for node, (scan, idle) in nodes.items():
        links = [link(rng, pr[node] if isinstance(pr, dict) else p, bursty)
                 for _, pr in students]
        t, last_beat = rng.uniform(0, scan), -1e9

        def post():
            return rng.lognormal(math.log(rtt), 0.5)

        def beat(t):
            if t - last_beat < HEARTBEAT_SEC:
                return t, last_beat
            done = t + post()
            events.append((done, node, None))
            return done, t

        while t < CLASS_SEC:
            t, last_beat = beat(t)
            mid = t + scan / 2
            t += scan
            heard = [i for i, (where, pr) in enumerate(students)
                     if (isinstance(pr, dict) or any(a <= mid < b for a, b in where))
                     and links[i](mid)]
            if batched and heard:
                t += post()
            for i in heard:
                if not batched:
                    t += post()
                events.append((t, node, i))
            if (scan, idle) == NODES["NODE_2"]:  # its loop checks the heartbeat again after a scan
                t, last_beat = beat(t)
            t += idle
    if outage:
        node, a, b = outage
        events = [e for e in events if not (e[1] == node and a <= e[0] < b)]
    return sorted(events, key=lambda e: e[0])


def decide(events, n, policy="full", gmax=300):
    """Run one class through server.py. Returns the per-student records.

    policy: full (both nodes), noskip, single (Node 1), either, or a QUORUMS key."""
    agree, count = QUORUMS.get(policy, {"single": (1, 1), "either": (1, 2)}.get(policy, (2, 2)))
    S.REGISTERED_DEVICES = {f"D{i}": {"roll_no": str(i), "name": f"S{i}"} for i in range(n)}
    S.NODE_IDS, S.MIN_NODES_AGREE = tuple(FOUR)[:count], agree
    S.nodes = {node: {"online": False, "last_heartbeat": None} for node in S.NODE_IDS}
    S.NODE_STALE_FOR_CHECKS_SEC = 1e9 if policy == "noskip" else 30
    S.MAX_CONTINUOUS_ABSENCE_SEC = gmax
    S.start_new_class_locked(T0)
    k = 0
    for c in range(1, CLASS_SEC // S.CHECK_INTERVAL_SEC + 1):
        t = c * S.CHECK_INTERVAL_SEC
        while k < len(events) and events[k][0] <= t:
            when, node, i = events[k]
            k += 1
            if node not in S.nodes:
                continue
            stamp = T0 + timedelta(seconds=when)
            if i is None:
                S.nodes[node]["last_heartbeat"] = S.to_iso(stamp)
            else:
                S.detections.setdefault(f"D{i}", {}).setdefault(node, []).append(stamp)
        now = T0 + timedelta(seconds=t)
        S.current_time = lambda: now
        S.run_presence_check()
    out = []
    for i in range(n):
        st = S.students[f"D{i}"]
        status, _, pct, longest = S.evaluate_student(st)
        out.append({"present": status == "PRESENT", "ever": st["first_present"] is not None,
                    "pct": pct, "gap": longest, "skipped": st["skipped_checks"],
                    "passed": st["present_checks"],
                    "counted": st["present_checks"] + st["absent_checks"]})
    return out


def analytic_pass(p, cycle, need=3, window=30):
    """P(at least `need` detections in the window) with independent scans."""
    x = window / cycle
    lo, frac = int(x), x - int(x)

    def tail(k):
        return sum(math.comb(k, j) * p**j * (1 - p)**(k - j) for j in range(need, k + 1))

    return (1 - frac) * tail(lo) + frac * tail(lo + 1)


# ---------------------------------------------------------------- experiments

def job(args):
    kind, seed, kw = args
    rng = np.random.default_rng([seed, sum(map(ord, kind + json.dumps(kw, sort_keys=True)))])
    if kind == "scenarios":
        names = [n for n in SCENARIOS for _ in range(4)]
        students = [(SCENARIOS[n], {"NODE_1": 0.9, "NODE_2": kw["far"]} if n == CORRIDOR else None)
                    for n in names]
        ev = trace(rng, students, 0.9, 0.05)
        both = decide(ev, len(names))
        res = {"both": [r["present"] for r in both], "oneshot": [r["ever"] for r in both]}
        for pol in ("single", "either"):
            res[pol] = [r["present"] for r in decide(ev, len(names), pol)]
        return kind, kw, {pol: [(n, bool(v)) for n, v in zip(names, vals)] for pol, vals in res.items()}
    if kind == "radio":
        n = 20
        ev = trace(rng, [(FULL, None)] * n, kw["p"], 0.05, bursty=kw["bursty"])
        out = {}
        for pol in ("full", "single", "either"):
            for gmax in ((300, 30) if pol == "full" else (300,)):
                r = decide(ev, n, pol, gmax)
                out[f"{pol}_{gmax}"] = [sum(not x["present"] for x in r), n,
                                        sum(x["passed"] for x in r), sum(x["counted"] for x in r)]
        return kind, kw, out
    if kind == "scale":
        n = kw["n"]
        r = decide(trace(rng, [(FULL, None)] * n, 0.95, kw["rtt"], batched=kw["batched"]), n)
        return kind, kw, {"x": [sum(not x["present"] for x in r), n,
                                sum(x["skipped"] for x in r), 360 * n]}
    if kind == "outage":
        away = [(0, 1200), (1680, CLASS_SEC)]
        students = [(FULL, None)] * 10 + [(away, None)] * 10
        d = kw["minutes"] * 60
        ev = trace(rng, students, 0.95, 0.05, outage=("NODE_2", 1200, 1200 + d))
        out = {}
        for pol in ("full", "noskip"):
            r = decide(ev, 20, pol)
            out[pol] = [sum(not x["present"] for x in r[:10]), sum(x["present"] for x in r[10:]), 10,
                        sum(x["counted"] - x["passed"] for x in r[:10])]
        return kind, kw, out


    if kind == "nodes_radio":
        n = 20
        ev = trace(rng, [(FULL, None)] * n, kw["p"], 0.05, bursty=True, nodes=FOUR)
        return kind, kw, {q: [sum(not x["present"] for x in decide(ev, n, q)), n] for q in QUORUMS}
    if kind == "nodes_outside":
        near = {node: 0.9 if node == "NODE_1" else kw["far"] for node in FOUR}
        ev = trace(rng, [([], near)] * 20, 0.9, 0.05, nodes=FOUR)
        return kind, kw, {q: [sum(x["present"] for x in decide(ev, 20, q)), 20] for q in QUORUMS}
    if kind == "nodes_outage":
        students = [(FULL, None)] * 10 + [([(0, 1200), (1680, CLASS_SEC)], None)] * 10
        ev = trace(rng, students, 0.95, 0.05, nodes=FOUR,
                   outage=("NODE_2", 1200, 1200 + kw["minutes"] * 60))
        out = {}
        for q in QUORUMS:
            r = decide(ev, 20, q)
            out[q] = [sum(not x["present"] for x in r[:10]), sum(x["present"] for x in r[10:]), 10]
        return kind, kw, out


def self_check():
    """With a perfect radio every scenario must match the policy's own definition."""
    init()
    names = list(SCENARIOS)
    students = [(SCENARIOS[n], {"NODE_1": 1, "NODE_2": 0} if n == CORRIDOR else None) for n in names]
    got = [r["present"] for r in decide(trace(np.random.default_rng(0), students, 1, 0.05), len(names))]
    assert got == [True, True, True, False, False, False, False, False], dict(zip(names, got))
    assert abs(analytic_pass(1, 5) - 1) < 1e-12 and analytic_pass(1, 20) == 0


def main():
    self_check()
    jobs = [("scenarios", s, {"far": f}) for f in (0.1, 0.3, 0.6) for s in range(75)]
    jobs += [("radio", s, {"p": p, "bursty": b}) for b in (False, True)
             for p in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95) for s in range(15)]
    jobs += [("scale", s, {"n": n, "rtt": r, "batched": b}) for b in (False, True) for n in (10, 30, 60)
             for r in (0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0) for s in range(5)]
    jobs += [("outage", s, {"minutes": m}) for m in (0, 1, 2, 5, 10, 15, 20) for s in range(20)]
    jobs += [("nodes_radio", s, {"p": p}) for p in (0.5, 0.6, 0.7, 0.8, 0.9, 0.95) for s in range(15)]
    jobs += [("nodes_outside", s, {"far": f}) for f in (0.1, 0.3, 0.6) for s in range(10)]
    jobs += [("nodes_outage", s, {"minutes": m}) for m in (5, 10, 20) for s in range(10)]
    only = sys.argv[1:]
    jobs = [j for j in jobs if not only or j[0] in only]
    merged = {}
    with Pool(4, init) as pool:
        for kind, kw, out in pool.imap_unordered(job, jobs, chunksize=4):
            cell = merged.setdefault(kind, {}).setdefault(json.dumps(kw, sort_keys=True), {})
            for key, val in out.items():
                if kind == "scenarios":
                    tally = cell.setdefault(key, {n: [0, 0] for n in SCENARIOS})
                    for name, present in val:
                        tally[name][0] += present
                        tally[name][1] += 1
                else:
                    cell[key] = [a + b for a, b in zip(cell.get(key, [0] * len(val)), val)]
    path = HERE / "results.json"
    result = json.loads(path.read_text()) if only else {}
    result |= {k: [{**json.loads(kw), **v} for kw, v in sorted(c.items())] for k, c in sorted(merged.items())}
    path.write_text(json.dumps(dict(sorted(result.items())), indent=1) + "\n")


if __name__ == "__main__":
    main()
