# -*- coding: utf-8 -*-
"""汇总 _work/usage_v*.json 为 05-token流水.csv（每次调用一行）。"""
import csv
import glob
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(BASE, "_work")
OUT = os.path.join(BASE, "05-token流水.csv")


def main():
    rows = []
    for path in sorted(glob.glob(os.path.join(WORK, "usage_v*.json"))):
        name = os.path.basename(path)
        m = re.search(r"usage_(v\d+)_", name)
        if not m:
            continue
        version = m.group(1)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for i, rec in enumerate(data.get("per_call", []), 1):
            tin = int(rec.get("prompt_tokens", 0))
            tout = int(rec.get("completion_tokens", 0))
            rows.append({
                "run": name[:-5],
                "version": version,
                "time": rec.get("time", ""),
                "stage": rec.get("tag", ""),
                "in": tin,
                "out": tout,
                "reason": int(rec.get("reasoning_tokens", 0)),
                "cache": int(rec.get("cached_tokens", 0)),
                "total": tin + tout,
                "_ord": (name, i),
            })
        s = sum(int(x.get("prompt_tokens", 0)) + int(x.get("completion_tokens", 0))
                for x in data.get("per_call", []))
        meta_total = int((data.get("summary") or {}).get("total_tokens", 0))
        if meta_total and s != meta_total:
            print("[WARN] summary 不一致", name, s, meta_total)

    rows.sort(key=lambda r: (r["time"], r["_ord"]))
    cum = 0
    with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["序号", "运行ID", "版本", "时间", "阶段",
                    "输入tokens", "输出tokens", "推理tokens", "缓存tokens", "合计tokens", "累计"])
        for i, r in enumerate(rows, 1):
            cum += r["total"]
            w.writerow([i, r["run"], r["version"], r["time"], r["stage"],
                        r["in"], r["out"], r["reason"], r["cache"], r["total"], cum])
    print("[CSV]", OUT)
    print("[ROWS]", len(rows), "calls;", len({r['run'] for r in rows}), "runs")
    print("[TOKENS] in=%d out=%d total=%d" %
          (sum(r["in"] for r in rows), sum(r["out"] for r in rows), cum))


if __name__ == "__main__":
    main()
