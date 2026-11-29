# -*- coding: utf-8 -*-
"""run.py —— 一条命令重跑。

用法示例：
  python run.py --profile v6 --out ..\\03-Yin结果.xlsx
"""

import argparse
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

GROUP_DIR = os.path.dirname(os.path.dirname(HERE))   # …\自由调研
DEFAULT_PDF = os.path.join(GROUP_DIR, "调查对象", "调试样本_Yin2012", "论文_正式版.pdf")
DEFAULT_SI = os.path.join(GROUP_DIR, "调查对象", "调试样本_Yin2012", "补充材料_手稿与SI.pdf")
DEFAULT_WORK = os.path.join(os.path.dirname(HERE), "_work")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="v6")
    ap.add_argument("--pdf", default=DEFAULT_PDF)
    ap.add_argument("--si", default=DEFAULT_SI)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "03-Yin结果.xlsx"))
    ap.add_argument("--workdir", default=DEFAULT_WORK)
    ap.add_argument("--no-xlsx", action="store_true")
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

    os.makedirs(args.workdir, exist_ok=True)
    print(f"[RUN] profile={args.profile} model_label={cfg['api']['model_label']} "
          f"api_model={cfg['api']['model']} features={feats['mode']}")
    print(f"[RUN] pdf={args.pdf}")

    p = pipeline.Pipeline(cfg, args.profile, feats,
                          {"main": args.pdf, "si": args.si}, args.workdir)
    result = p.run()

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    usage_path = os.path.join(args.workdir, f"usage_{args.profile}_{stamp}.json")
    llm.dump_usage(usage_path, p.log, meta=p.meta)
    print(f"[USAGE] {llm.usage_summary(p.log)} -> {usage_path}")

    res_path = os.path.join(args.workdir, f"result_{args.profile}_{stamp}.json")
    with open(res_path, "w", encoding="utf-8") as f:
        json.dump({"doc": result["doc"], "devices": result["devices"],
                   "perfs": result["perfs"], "vision": result["vision"],
                   "warnings": p.warnings}, f, ensure_ascii=False, indent=2)

    rep = validate.report(result["doc"], result["devices"], result["perfs"])
    all_ok = validate.print_report(rep)
    for w in p.warnings:
        print("[WARN]", w)
    if "vision" in result and result["vision"]:
        print("[VISION] doi_check:", result["vision"].get("doi_check"))

    if not args.no_xlsx:
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        writer.write_workbook(args.out, result["doc"], result["devices"], result["perfs"])
        print(f"[XLSX] {args.out}")

    print(f"[RESULT] {'ALL OK' if all_ok else 'NEEDS FIX'} | {res_path}")
    return 0 if all_ok else 2


if __name__ == "__main__":
    sys.exit(main())
