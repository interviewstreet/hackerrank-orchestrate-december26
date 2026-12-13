"""Checks cited times in output.csv against the footage. No model calls; needs ffmpeg.

    python code/evaluation/timestamps.py [output.csv]

1. Each recorded interval in agent/observations.json must begin and end on a visible frame change or at the end of the
   file.
2. No creative recommendation may overrun the interval of the element it describes (a failure).
3. Ranges with a hard cut inside them are listed for a person to check. A cut alone does not show that they are wrong.
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
from agent import config, timing  # noqa: E402
from agent.data import Store  # noqa: E402


def probe(path: Path) -> tuple[int, list[int]]:
    """Length of the video and the times of its hard cuts, in ms."""
    length = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                            capture_output=True, text=True, check=True).stdout
    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-vf", "select='gt(scene,0.2)',showinfo",
                          "-an", "-f", "null", "-"], capture_output=True, text=True, errors="replace", check=True).stderr
    return int(float(length) * 1000), [int(float(t) * 1000) for t in re.findall(r"pts_time:([0-9.]+)", log)]


def check(output: Path) -> dict:
    store, cache = Store(), {}

    def footage(ad_id):
        if ad_id not in cache:
            paths = [p.strip() for p in (store.ads[ad_id]["media_path"] or "").split("\n") if p.strip().endswith(".mp4")]
            cache[ad_id] = probe(config.DATASET / paths[0]) if paths else None
        return cache[ad_id]

    failures, review, checked = [], [], 0
    for seen in timing.OBSERVATIONS:
        length, cuts = footage(seen["ad_id"])
        for edge in seen["visible_ms"]:
            if min(abs(edge - t) for t in cuts + [0, length]) > 100:
                failures.append(f"{seen['ad_id']}: no frame change at {timing.clock(edge)} ({seen['element']})")
    csv.field_size_limit(10**8)
    for row in csv.DictReader(open(output, encoding="utf-8")):
        for item in json.loads(row["creative_recommendations_json"]):
            ad_id = item.get("ad_variant_id")
            if not ad_id:
                continue
            whole = " ".join(str(item.get(f) or "") for f in timing.FIELDS)
            for field in timing.FIELDS:
                for match, a, b in timing.ranges(str(item.get(field) or "")):
                    if not footage(ad_id):
                        continue
                    checked += 1
                    where = f"{row['case_id']} {ad_id} {field} {match[0]}"
                    failures += [f"{where}: outside {o['element']}" for o in timing.covering(ad_id, whole)
                                 if timing.overruns(a, b, o["visible_ms"])]
                    if any(a + 250 < t < b - 250 for t in footage(ad_id)[1]):
                        review.append(where)
    return {"observations": len(timing.OBSERVATIONS), "ranges_checked": checked, "failures": failures,
            "spans_a_cut": sorted(set(review))}


def main() -> int:
    found = check(Path(sys.argv[1]) if len(sys.argv) > 1 else CODE.parent / "output.csv")
    if len(sys.argv) == 1:
        (CODE / "evaluation" / "results" / "timestamps.json").write_text(json.dumps(found, indent=1), encoding="utf-8",
                                                                       newline="\n")
    print(json.dumps(found, indent=1))
    return 1 if found["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
