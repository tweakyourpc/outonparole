#!/usr/bin/env python3
"""Hospital escape plus deterministic weather/clock controls in the native game."""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
STATE = re.compile(r"state ([\w-]+): car=(-?\d+) x=([-\d.]+) z=([-\d.]+) speed=([-\d.]+)")
ENV = re.compile(r"environment ([\w-]+): weather=(\w+) hour=([\d.]+) day=(-?\d+) rate=([\d.]+) wet=([\d.]+) grip=([\d.]+)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=ROOT / "build/oop-test")
    parser.add_argument("--output", type=Path, default=ROOT / "runs/environment-tests")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    def run(name, script, extra=()):
        shots = output / name
        shots.mkdir(exist_ok=True)
        command = [str(args.binary.resolve()), "--fast", "--seed", "1", "--hours", "23.99", "--size", "1280x720",
                   "--script", str(script), "--shots", str(shots), *map(str, extra)]
        with (shots / "game.log").open("w") as log:
            subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
        text = (shots / "game.log").read_text()
        states = {m[0]: tuple(map(float, m[1:])) for m in STATE.findall(text)}
        environments = {m[0]: (m[1], *map(float, m[2:])) for m in ENV.findall(text)}
        return states, environments

    states, _ = run("hospital", ROOT / "tools/hospital_escape.txt")
    before, after = states["hospital"], states["escaped"]
    distance = math.dist(before[1:3], after[1:3])
    assert abs(before[1]) > 650 and abs(before[2]) > 650, states
    assert 6 < distance < 20, states
    print(f"hospital-escape-ok: spawned at {before[1]:.1f},{before[2]:.1f}; ran {distance:.1f} m without the old map clamp", flush=True)

    replay = output / "controls.inp"
    _, expected = run("controls", ROOT / "tools/environment_controls.txt", ("--save-inputs", replay))
    assert replay.stat().st_size % 20 == 0
    snapshots = output / "snapshots.txt"
    snapshots.write_text("\n".join(line for line in (ROOT / "tools/environment_controls.txt").read_text().splitlines()
                                   if len(line.split()) > 1 and line.split()[1] == "shot") + "\n")
    _, actual = run("replay", snapshots, ("--replay", replay))
    assert actual == expected, (expected, actual)
    assert expected["frozen-a"][1:4] == expected["frozen-b"][1:4]
    assert expected["frozen-a"][2] == 1 and expected["frozen-a"][3] == 0
    assert expected["real-time"][3] == 1 and expected["fast"][3] == 60
    assert expected["shifted"][1] - expected["fast"][1] > 1
    assert expected["rain"][0] == "rain" and expected["rain"][5] < 1
    assert expected["fog"][0] == "fog"
    print("environment-replay-ok: midnight, freeze, 1x/60x/600x, hour shift, rain and fog", flush=True)
    _, visuals = run("visuals", ROOT / "tools/environment_review.txt")
    assert visuals["rain"][4:] == (1, 0.72)
    assert visuals["fog-day"][0] == "fog" and visuals["rain-night"][1] == 22
    print(f"environment-captures-ok: {output / 'visuals'} (review images separately)", flush=True)


if __name__ == "__main__":
    main()
