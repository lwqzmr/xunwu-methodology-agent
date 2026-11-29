# -*- coding: utf-8 -*-
"""batch_run.py —— 第二轮批量入口：三篇独立跑，合并三表。

架构冻结前提下只做接线：
- 每篇独立 Pipeline，独立 workdir，不跨篇共享证据；
- 只把合并表的编号加篇名前缀，便于归属；
- 不修改 prompt / 预算 / 字段口径。
"""
import argparse
import csv
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import llm
import pipeline
import validate
import writer

GROUP = os.path.dirname(os.path.dirname(HERE))          # …\自由调研
OUT = os.path.join(GROUP, "产出", "第二轮")
WORK = os.path.join(OUT, "_work")
EVAL = os.path.join(GROUP, "调查对象", "评测集")

PAPERS = [
    {"tag": "L13", "name": "2013 Lopez-Sanchez, Nat. Nanotechnol.",
     "pdf": os.path.join(EVAL, "2013_LopezSanchez_NatNano", "论文_正式版.pdf"), "si": None},
    {"tag": "B14", "name": "2014 Buscema, Nano Lett.",
     "pdf": os.path.join(EVAL, "2014_Buscema_NanoLett", "论文_正式版.pdf"),
     "si": os.path.join(EVAL, "2014_Buscema_NanoLett", "补充材料_SI.pdf")},
    {"tag": "D14", "name": "2014 Deng, ACS Nano",
     "pdf": os.path.join(EVAL, "2014_Deng_ACSNano", "论文_正式版.pdf"),
     "si": os.path.join(EVAL, "2014_Deng_ACSNano", "补充材料_SI.pdf")},
]


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="v6")
    ap.add_argument("--only", default="", help="只跑某一篇 tag，用于调试；正式跑留空")
    args = ap.parse_args()

    cfg = load_json(os.path.join(HERE, "config.json"))
    prof = load_json(os.path.join(HERE, "profiles.json"))
    feats = dict(prof["features"])
    feats.update(prof.get("profiles", {}).get(args.profile, {}))
    if "max_tokens" in prof["features"]:
        mt = dict(prof["features"]["max_tokens"])
        mt.update(feats.get("max_tokens", {}))
        feats["max_tokens"] = mt
    feats["budgets"] = dict(cfg["budgets"])

    os.makedirs(OUT, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    docs, devices, perfs, usage_rows = [], [], [], []
    paper_stats = []

    for paper in PAPERS:
        if args.only and paper["tag"] != args.only:
            continue
        tag = paper["tag"]
        wd = os.path.join(WORK, tag)
        os.makedirs(wd, exist_ok=True)
        print("\n" + "=" * 72)
        print("[PAPER] %s %s" % (tag, paper["name"]))
        print("[PDF] %s" % paper["pdf"])
        print("[SI] %s" % (paper["si"] or "无"))
        p = pipeline.Pipeline(cfg, args.profile, feats,
                              {"main": paper["pdf"], "si": paper["si"] or ""}, wd)
        result = p.run()

        # 合并表编号加篇名前缀，避免三篇 D1-P1 冲突
        for i, d in enumerate(result["devices"], 1):
            d["器件编号"] = "%s-D%d" % (tag, i)
        for x in result["perfs"]:
            x["性能编号"] = "%s-%s" % (tag, x.get("性能编号", "P?"))
        result["paper"] = {"tag": tag, "name": paper["name"],
                           "pdf": paper["pdf"], "si": paper["si"]}

        usage_path = os.path.join(WORK, "usage_%s.json" % tag)
        llm.dump_usage(usage_path, p.log, meta=p.meta)
        result_path = os.path.join(WORK, "result_%s.json" % tag)
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump({"paper": result["paper"], "doc": result["doc"],
                       "devices": result["devices"], "perfs": result["perfs"],
                       "warnings": p.warnings, "vision": result.get("vision")},
                      f, ensure_ascii=False, indent=2)

        for rec in p.log:
            usage_rows.append({
                "时间": rec.get("time", ""),
                "篇名": "%s %s" % (tag, paper["name"]),
                "阶段": rec.get("tag", ""),
                "输入tokens": int(rec.get("prompt_tokens", 0)),
                "输出tokens": int(rec.get("completion_tokens", 0)),
                "合计tokens": int(rec.get("prompt_tokens", 0)) + int(rec.get("completion_tokens", 0)),
            })

        rep = validate.report(result["doc"], result["devices"], result["perfs"])
        validate.print_report(rep)
        print("[ROWS] doc=1 device=%d perf=%d" % (len(result["devices"]), len(result["perfs"])))
        for w in p.warnings:
            print("[WARN]", w)
        if result.get("vision"):
            print("[VISION] doi_check:", result["vision"].get("doi_check"))
        paper_stats.append({"tag": tag, "name": paper["name"],
                            "calls": len(p.log),
                            "in": sum(int(x.get("prompt_tokens", 0)) for x in p.log),
                            "out": sum(int(x.get("completion_tokens", 0)) for x in p.log),
                            "devices": len(result["devices"]), "perfs": len(result["perfs"]),
                            "faces": sum(1 for f in rep.get("faces", []) if f[3])})

        docs.append(result["doc"])
        devices.extend(result["devices"])
        perfs.extend(result["perfs"])

    if args.only:
        print("[ONLY] 调试模式，不写合并表")
        return 0

    xlsx = os.path.join(OUT, "01-三篇结果.xlsx")
    writer.write_workbook(xlsx, docs, devices, perfs)
    print("\n[XLSX] %s" % xlsx)

    csv_path = os.path.join(OUT, "02-抽取日志.csv")
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["时间", "篇名", "阶段", "输入tokens", "输出tokens", "合计tokens"])
        w.writeheader()
        w.writerows(usage_rows)
    print("[CSV] %s rows=%d" % (csv_path, len(usage_rows)))

    meta_path = os.path.join(WORK, "batch_meta_%s.json" % stamp)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump({"profile": args.profile, "papers": paper_stats,
                   "total_calls": len(usage_rows),
                   "total_in": sum(x["输入tokens"] for x in usage_rows),
                   "total_out": sum(x["输出tokens"] for x in usage_rows),
                   "total_tokens": sum(x["合计tokens"] for x in usage_rows)},
                  f, ensure_ascii=False, indent=2)
    print("[META] %s" % meta_path)
    total = sum(x["合计tokens"] for x in usage_rows)
    print("[TOTAL] calls=%d tokens=%d (in=%d out=%d)" %
          (len(usage_rows), total,
           sum(x["输入tokens"] for x in usage_rows), sum(x["输出tokens"] for x in usage_rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
