# -*- coding: utf-8 -*-
"""batch_round2.py —— 第二轮三篇批量入口（同一 v11，不改抽取策略）

只做接线：逐篇独立 run、独立 work/ledger、篇名注入、ID 加篇前缀、三份结果合并。
用法（在 产出\\agent 下）：
  python batch_round2.py
"""
import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import time

import openpyxl
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

import schema
import writer

HERE = os.path.dirname(os.path.abspath(__file__))
GROUP = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(GROUP, "产出", "第二轮")
PARTS = os.path.join(OUT, "_parts")
WORK_SUB = "round2"

PAPERS = [
    {
        "id": "lopez2013",
        "name": "2013 Lopez-Sanchez, Nat. Nanotechnol.",
        "short": "Lopez2013_NatNano",
        "prefix": "L13",
        "group": "G1 MoS₂",
        "folder": "2013_LopezSanchez_NatNano",
        "si": False,
    },
    {
        "id": "buscema2014",
        "name": "2014 Buscema, Nano Lett.",
        "short": "Buscema2014_NanoLett",
        "prefix": "B14",
        "group": "G3 窄带隙与半金属",
        "folder": "2014_Buscema_NanoLett",
        "si": True,
    },
    {
        "id": "deng2014",
        "name": "2014 Deng, ACS Nano",
        "short": "Deng2014_ACSNano",
        "prefix": "D14",
        "group": "G3 窄带隙与半金属",
        "folder": "2014_Deng_ACSNano",
        "si": True,
    },
]


def paper_paths(p):
    folder = os.path.join(GROUP, "调查对象", "评测集", p["folder"])
    main = os.path.join(folder, "论文_正式版.pdf")
    si = os.path.join(folder, "补充材料_SI.pdf") if p["si"] else ""
    return main, si


def ensure_dirs():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(PARTS, exist_ok=True)


def run_paper(p, refresh=False):
    main, si = paper_paths(p)
    if not os.path.exists(main):
        raise RuntimeError("缺主文：%s" % main)
    if si and not os.path.exists(si):
        raise RuntimeError("缺 SI：%s" % si)
    part = os.path.join(PARTS, "%s.xlsx" % p["id"])
    ledger = os.path.join(PARTS, "%s_ledger.csv" % p["id"])
    console = os.path.join(PARTS, "%s_console.log" % p["id"])
    for f in (part, ledger):
        if os.path.exists(f):
            os.remove(f)
    cmd = [sys.executable, "run.py", "--version", "11", "--main", main,
           "--out", part, "--doc-short", p["short"], "--group", p["group"],
           "--owner", "冉心定", "--source", "种子清单",
           "--work-sub", os.path.join(WORK_SUB, p["id"]),
           "--ledger", ledger, "--image", "auto", "--image-pages", "4"]
    if si:
        cmd += ["--si", si]
    if refresh:
        cmd.append("--refresh")
    print("\n" + "=" * 90)
    print("[PAPER] %s" % p["name"])
    print("[CMD] %s" % " ".join('"%s"' % x if " " in x else x for x in cmd))
    print("=" * 90)
    t0 = time.time()
    with open(console, "w", encoding="utf-8") as f:
        proc = subprocess.Popen(cmd, cwd=HERE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", bufsize=1)
        for line in proc.stdout:
            print(line, end="")
            f.write(line)
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError("%s 运行失败，退出码 %d，见 %s" % (p["id"], rc, console))
    if not os.path.exists(part):
        raise RuntimeError("%s 未写出 %s" % (p["id"], part))
    print("[PAPER] %s done %.1fs -> %s" % (p["id"], time.time() - t0, part))
    return part, ledger, console


def read_ledger(path, pname):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            pin, pout = int(r["输入tokens"]), int(r["输出tokens"])
            rows.append([r["时间"], pname, r["阶段"], pin, pout, pin + pout])
    return rows


def prefix_ids(part, prefix):
    wb = openpyxl.load_workbook(part)
    for sheet in ("器件表", "性能表"):
        ws = wb[sheet]
        for row in ws.iter_rows(min_row=2):
            c = row[0]
            if c.value is None:
                continue
            s = str(c.value)
            if not s.startswith(prefix + "-"):
                c.value = prefix + "-" + s
    wb.save(part)


def sheet_rows(part, sheet):
    wb = openpyxl.load_workbook(part, data_only=True)
    ws = wb[sheet]
    return [[c.value for c in row] for row in ws.iter_rows(min_row=2)]


def merge(parts):
    wb = openpyxl.Workbook()
    groups = [("文献表", schema.DOC_FIELDS), ("器件表", schema.DEVICE_FIELDS),
              ("性能表", schema.PERF_FIELDS)]
    for gi, (name, fields) in enumerate(groups):
        ws = wb.active if gi == 0 else wb.create_sheet()
        ws.title = name
        ws.append(fields)
        for c in ws[1]:
            c.font = Font(bold=True)
            c.alignment = Alignment(horizontal="center")
        for part in parts:
            for r in sheet_rows(part, name):
                ws.append(r)
        for ci, f in enumerate(fields, 1):
            ws.column_dimensions[get_column_letter(ci)].width = min(42, max(8, len(f) * 2 + 4))
        ws.freeze_panes = "A2"
        ws.row_dimensions[1].height = 28
    out = os.path.join(OUT, "01-三篇结果.xlsx")
    wb.save(out)
    writer._normalize_workbook_xml(out)
    return out


def missing_stats(part):
    wb = openpyxl.load_workbook(part, data_only=True)
    out = {"文中没有": 0, "未送入": 0, "fields": {}}
    for ws in wb:
        header = [c.value for c in ws[1]]
        for row in ws.iter_rows(min_row=2, values_only=True):
            for f, v in zip(header, row):
                if not isinstance(v, str) or not v.startswith("未获取"):
                    continue
                if "未送入" in v:
                    out["未送入"] += 1
                else:
                    out["文中没有"] += 1
                key = "%s.%s" % (ws.title, f)
                out["fields"][key] = out["fields"].get(key, 0) + 1
    return out


def perf_notes(part):
    wb = openpyxl.load_workbook(part, data_only=True)
    ws = wb["性能表"]
    header = [c.value for c in ws[1]]
    idx = {h: i for i, h in enumerate(header)}
    derived, uncertain, from_img = [], [], []
    for row in ws.iter_rows(min_row=2, values_only=True):
        pid = row[idx["性能编号"]]
        if row[idx["数值来源"]] == "自行计算":
            derived.append(pid)
        if row[idx["数值来源"]] == "从图中读取":
            from_img.append(pid)
        if row[idx["置信度"]] in ("中", "低"):
            uncertain.append("%s(%s)" % (pid, row[idx["置信度"]]))
    return {"derived": derived, "from_image": from_img, "uncertain": uncertain}


def write_log(all_rows):
    path = os.path.join(OUT, "02-抽取日志.csv")
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["时间", "篇名", "阶段", "输入tokens", "输出tokens", "合计tokens"])
        for r in all_rows:
            w.writerow(r)
    return path


def write_cost(stats):
    path = os.path.join(OUT, "03-成本与token.md")
    total = stats["total_tokens"]
    calls = stats["total_calls"]
    lines = [
        "# 03 成本与 token",
        "",
        "| 项目 | 值 |",
        "|---|---|",
        "| token 合计 | %s |" % format(total, ","),
        "| 调用次数 | %d |" % calls,
        "| 单篇均值（token） | %s |" % format(round(total / 3), ","),
        "| 单篇均值（调用次数） | %.1f |" % (calls / 3.0),
        "",
        "## 分篇",
        "",
        "| 篇名 | 调用次数 | 输入 tokens | 输出 tokens | 合计 tokens |",
        "|---|---|---|---|---|",
    ]
    for p in stats["papers"]:
        lines.append("| %s | %d | %s | %s | %s |" % (
            p["name"], p["calls"], format(p["prompt_tokens"], ","),
            format(p["completion_tokens"], ","), format(p["total_tokens"], ",")))
    lines += [
        "",
        "## 余额",
        "",
        "| 账户余额（元） |  |",
        "|---|---|",
        "",
        "> 余额留空，由委托方填写；本文件不做金额换算。",
    ]
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return path


def write_deviations(stats):
    path = os.path.join(OUT, "04-偏差说明.md")
    lines = ["# 04 偏差说明", "",
             "按篇列出：`文中没有`、`未送入`、推断（自行计算）、拿不准（置信度中/低或图读）。", ""]
    for p in stats["papers"]:
        m = p["missing"]
        fields = sorted(m["fields"].items(), key=lambda kv: (-kv[1], kv[0]))
        lines += [
            "## %s" % p["name"],
            "",
            "- 行数：文献 %d / 器件 %d / 性能 %d；校验问题 %d 条。" % (
                p["doc"], p["device"], p["perf"], p["issue_count"]),
            "- 未获取：`文中没有` %d 处；`未送入` %d 处。" % (m["文中没有"], m["未送入"]),
        ]
        if fields:
            lines.append("- `文中没有` 字段分布：" + "；".join("%s=%d" % kv for kv in fields))
        else:
            lines.append("- `文中没有`：0 处。")
        lines.append("- 推断（数值来源=自行计算）：%s。" %
                     ("、".join(p["notes"]["derived"]) if p["notes"]["derived"] else "无"))
        lines.append("- 从图中读取：%s。" %
                     ("、".join(p["notes"]["from_image"]) if p["notes"]["from_image"] else "无"))
        lines.append("- 拿不准（置信度中/低）：%s。" %
                     ("、".join(p["notes"]["uncertain"]) if p["notes"]["uncertain"] else "无"))
        lines.append("- 读图：%d 页、%d 条读数（见 run_report.json 的 image）。" %
                     (p["image"]["pages"], p["image"]["readings"]))
        lines.append("")
    lines += ["## 跨篇与读图待复核", "",
              "（人工复核后补充：图读数与正文冲突、不同篇之间不可比的数值、以及仍拿不准的条件。）", ""]
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return path


def code_hashes():
    out = {}
    for fn in ("run.py", "prep.py", "pack.py", "prompts.py", "validate.py",
               "llm.py", "writer.py", "schema.py", "batch_round2.py"):
        p = os.path.join(HERE, fn)
        if os.path.exists(p):
            out[fn] = hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--merge-only", action="store_true")
    args = ap.parse_args()
    ensure_dirs()
    chosen = [p for p in PAPERS if not args.only or p["id"] in args.only.split(",")]
    if len(chosen) != 3 and not args.merge_only:
        raise SystemExit("--only 只用于补跑；正式交付必须一次跑完三篇")

    parts = []
    if not args.merge_only:
        for p in chosen:
            part, ledger, _ = run_paper(p, refresh=args.refresh)
            prefix_ids(part, p["prefix"])
            parts.append(part)
    else:
        parts = [os.path.join(PARTS, "%s.xlsx" % p["id"]) for p in PAPERS]
        if not all(os.path.exists(x) for x in parts):
            raise SystemExit("merge-only 缺 part xlsx")

    merged = merge(parts)
    all_rows = []
    stats = {"papers": [], "total_tokens": 0, "total_calls": 0}
    # 逐篇统计（run_report 路径固定：_work/round2/<id>/v11/run_report.json）
    for p, part in zip(PAPERS, parts):
        ledger = os.path.join(PARTS, "%s_ledger.csv" % p["id"])
        rows = read_ledger(ledger, p["name"])
        all_rows += rows
        pin = sum(r[3] for r in rows)
        pout = sum(r[4] for r in rows)
        rep_path = os.path.join(HERE, "_work", WORK_SUB, p["id"], "v11", "run_report.json")
        with open(rep_path, encoding="utf-8") as f:
            rep = json.load(f)
        if rep["usage"]["total_tokens"] != pin + pout:
            raise RuntimeError("%s token 对不上：report=%s ledger=%s" % (
                p["id"], rep["usage"]["total_tokens"], pin + pout))
        img = rep.get("image") or {}
        readings = sum(len(pg.get("readings", [])) for pg in img.get("pages", []))
        stats["papers"].append({
            "id": p["id"], "name": p["name"], "calls": len(rows),
            "prompt_tokens": pin, "completion_tokens": pout, "total_tokens": pin + pout,
            "doc": len(sheet_rows(part, "文献表")),
            "device": len(sheet_rows(part, "器件表")),
            "perf": len(sheet_rows(part, "性能表")),
            "issue_count": rep.get("issue_count", 0),
            "missing": missing_stats(part),
            "notes": perf_notes(part),
            "image": {"pages": len(img.get("pages", [])), "readings": readings},
            "chars": rep.get("chars"), "pages": rep.get("pages"),
            "captions": rep.get("captions"),
        })
        stats["total_tokens"] += pin + pout
        stats["total_calls"] += len(rows)

    log = write_log(all_rows)
    cost = write_cost(stats)
    dev = write_deviations(stats)
    manifest = {
        "version": 11, "model": "deepseek-flash", "model_alias": "deepseek-flash-1017",
        "papers": [p["id"] for p in PAPERS], "code_sha256": code_hashes(),
        "out": merged, "log": log, "cost": cost, "deviations": dev,
        "written_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "stats": stats,
    }
    with open(os.path.join(PARTS, "batch_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("\n=== BATCH DONE ===")
    print("xlsx：%s" % merged)
    print("日志：%d 行；token 合计 %s；调用 %d 次" % (
        len(all_rows), format(stats["total_tokens"], ","), stats["total_calls"]))
    for p in stats["papers"]:
        print("  %-38s %d 行调用 %s tokens（文献%d/器件%d/性能%d，问题%d）" % (
            p["name"], p["calls"], format(p["total_tokens"], ","),
            p["doc"], p["device"], p["perf"], p["issue_count"]))


if __name__ == "__main__":
    main()
