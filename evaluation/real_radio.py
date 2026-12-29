"""Replays REAL BLE receptions through the attendance rule.

Data: Baronti et al., "Indoor Bluetooth Low Energy Dataset for Localization,
Tracking, Occupancy, and Social Interaction", Sensors 18(12):4462, 2018.
Download https://wnlab.isti.cnr.it/fileadmin/assets/resources/dataset.zip, unzip:

    python3 evaluation/real_radio.py PATH/TO/dataset     writes evaluation/real_results.json

Eight receivers, about one per room, logged a chest-worn 10 Hz tag at 277 marked
positions (8 s each). The rooms north and south of the corridor are treated as two
monitored zones. A scan is a random window of the receptions logged at the
student's position; packets are thinned to mimic a slower phone and the ESP32's
80% scan window. This is office data, NOT a classroom trial.
"""
import itertools
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import simulate as sim

ZONES = {"north": ([1069, 1070, 1079, 1071], range(88, 169)),
         "south": ([1062, 1063, 1064], range(169, 278))}
CORRIDOR = range(25, 65)
TIMING = [sim.NODES["NODE_1"], sim.NODES["NODE_2"]] * 2
POWERS, RATES = ("-18", "-6", "3"), (10, 1)      # dBm, advertisements per second
GATES = [None] + list(range(-95, -59, 5))        # weakest RSSI that counts, dBm
CHECKS = np.arange(10, sim.CLASS_SEC + 1, 10)
ROOT = None


def load(power, scene):
    gt = np.loadtxt(ROOT / f"Ground Truth/TxPower_{power}dBm/{scene}.csv", delimiter=",", dtype=np.int64)
    rx = np.loadtxt(ROOT / f"Remote-Positioning/TxPower_{power}dBm/{scene}.csv", delimiter=",", dtype=np.int64)
    return gt, rx


def survey(power):
    """{position: (seconds recorded, {receiver: (times, rssi)})} with pauses cut out."""
    gt, rx = load(power, "survey")
    rx = rx[rx[:, 2] == 1]
    out = {}
    for pos in np.unique(gt[:, 3]):
        length, parts = 0.0, []
        for a, b in gt[gt[:, 3] == pos][:, :2]:
            r = rx[(rx[:, 0] >= a) & (rx[:, 0] < b)]
            parts.append(np.column_stack([(r[:, 0] - a) / 1000 + length, r[:, 1], r[:, 3]]))
            length += (b - a) / 1000
        r = np.vstack(parts)
        r = r[np.argsort(r[:, 0])]
        out[int(pos)] = (length, {int(k): (r[r[:, 1] == k, 0], r[r[:, 1] == k, 2])
                                  for k in np.unique(r[:, 1])})
    return out


def scan_rssi(rng, record, receiver, seconds, keep):
    """RSSI of the first packet a scan hears, or None."""
    length, by_rx = record
    if receiver not in by_rx:
        return None
    times, rssi = by_rx[receiver]
    after = (times - rng.random() * length) % length
    heard = np.flatnonzero((after < seconds) & (rng.random(len(times)) < keep))
    return float(rssi[heard[after[heard].argmin()]]) if len(heard) else None


def class_events(rng, records, receivers, rate):
    """One 60 min class of still people: (time, node index, student or None, rssi)."""
    events = []
    for j, receiver in enumerate(receivers):
        scan, idle = TIMING[j]
        t, last = rng.uniform(0, scan), -1e9

        def post():
            return rng.lognormal(np.log(0.05), 0.5)
        while t < sim.CLASS_SEC:
            if t - last >= sim.HEARTBEAT_SEC:
                last, t = t, t + post()
                events.append((t, j, None, 0))
            t += scan
            for i, rec in enumerate(records):
                r = scan_rssi(rng, rec, receiver, scan, 0.8 * rate / 10)
                if r is not None:
                    t += post()
                    events.append((t, j, i, r))
            t += idle
    return sorted(events, key=lambda e: e[0])


def fast_rule(per_node, agree):
    """Vectorised rule for one student; self_check() compares it with server.py."""
    votes = sum((np.searchsorted(ts, CHECKS, "right") - np.searchsorted(ts, CHECKS - 30, "left")) >= 3
                for ts in per_node)
    ok = votes >= agree
    if not ok.any():
        return False, 0
    # An absence is 10 s per failed check after the first passed one.
    hits = np.append(CHECKS[ok], sim.CLASS_SEC + 10)
    return bool(ok.mean() >= 0.75 and np.diff(hits).max() - 10 < 300), int(ok.sum())


def combos(count):
    """Every choice of receivers for each quorum, so no placement is picked by hand."""
    for name, (agree, m) in sim.QUORUMS.items():
        for subset in itertools.combinations(range(count), m):
            yield name, agree, subset


def job(args):
    power, rate, zone, seed = args
    data = survey(power)
    receivers, inside = ZONES[zone]
    rng = np.random.default_rng([seed, rate, POWERS.index(power), list(ZONES).index(zone)])
    people = [("inside", p) for p in inside] + [("corridor", p) for p in CORRIDOR]
    rng.shuffle(people)
    tally = {}
    for k in range(0, len(people), 20):
        group = [(where, int(p)) for where, p in people[k:k + 20]]
        ev = class_events(rng, [data[p] for _, p in group], receivers, rate)
        for i, (where, _) in enumerate(group):
            mine = np.array([(e[0], e[1], e[3]) for e in ev if e[2] == i]).reshape(-1, 3)
            for gate in GATES:
                kept = mine if gate is None else mine[mine[:, 2] >= gate]
                times = [kept[kept[:, 1] == j, 0]
                         for j in range(len(receivers))]
                for name, agree, subset in combos(len(receivers)):
                    here, _ = fast_rule([times[j] for j in subset], agree)
                    c = tally.setdefault(f"{name}|{gate}|{where}", [0, 0])
                    c[0] += here
                    c[1] += 1
    return [power, rate, zone], tally


def self_check():
    """fast_rule must match server.py student by student on replayed classes."""
    sim.init()
    n = 0
    for power, zone in (("-18", "north"), ("-6", "south"), ("3", "north")):
        data, (receivers, inside) = survey(power), ZONES[zone]
        rng = np.random.default_rng(7)
        pos = list(rng.choice(list(inside) + list(CORRIDOR), 20, replace=False))
        ev = class_events(rng, [data[int(p)] for p in pos], receivers, 1)
        # Half of them go away for 270 to 340 s, to test the 300 s limit.
        ev = [e for e in ev if e[2] is None or e[2] % 2 or not 1000 < e[0] < 1270 + 7 * (e[2] // 2)]
        for name, (agree, m) in sim.QUORUMS.items():
            if m > len(receivers):
                continue
            real = sim.decide([(t, f"NODE_{j + 1}", i) for t, j, i, _ in ev], 20, name)
            for i, r in enumerate(real):
                times = [np.array([e[0] for e in ev if e[2] == i and e[1] == j]) for j in range(m)]
                assert r["skipped"] == 0
                assert (r["present"], r["passed"]) == fast_rule(times, agree), (power, name, i, r)
                n += 1
    print("self-check passed:", n, "students match server.py")


def continuous():
    """Longest unbroken recordings: people who stayed put for minutes. No resampling.

    Returns, per link, the share of 4 s scans that heard the tag at 1 Hz and the
    lengths (s) of runs of missed scans."""
    out = []
    rng = np.random.default_rng(3)
    for power in POWERS:
        for scene in ("social_scenario1", "social_scenario2", "social_scenario3", "social_scenario4"):
            gt, rx = load(power, scene)
            for tag in np.unique(gt[:, 1]):
                g = gt[gt[:, 1] == tag]
                stay = np.diff(g[:, 0]) / 1000
                if not len(stay) or stay.max() < 60:
                    continue
                k = int(stay.argmax())
                pos, a, b = int(g[k, 2]), g[k, 0], g[k + 1, 0]
                for zone, (receivers, inside) in ZONES.items():
                    if pos not in inside:
                        continue
                    for rcv in receivers:
                        t = rx[(rx[:, 1] == rcv) & (rx[:, 2] == tag) & (rx[:, 0] >= a) & (rx[:, 0] < b), 0]
                        t = (t[rng.random(len(t)) < 0.08] - a) / 1000
                        bins = int((b - a) / 4000)
                        hit = np.histogram(t, bins, (0, bins * 4))[0] > 0
                        runs = [4 * len(list(g2)) for v, g2 in itertools.groupby(hit) if not v]
                        out.append({"power": power, "scene": scene, "tag": int(tag), "pos": pos,
                                    "receiver": rcv, "seconds": int((b - a) / 1000),
                                    "p": round(float(hit.mean()), 3), "miss_runs": runs})
    return out


def main():
    self_check()
    jobs = [(p, r, z, 1) for p in POWERS for r in RATES for z in ZONES]
    with Pool(4) as pool:
        res = pool.map(job, jobs, chunksize=1)
    out = {"survey": [{"power": k[0], "rate": k[1], "zone": k[2], "cells": v} for k, v in res],
           "continuous": continuous()}
    (sim.HERE / "real_results.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    ROOT = Path(sys.argv[1])
    main()
elif len(sys.argv) == 2:   # worker processes started by "spawn"/"forkserver"
    ROOT = Path(sys.argv[1])
