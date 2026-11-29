# -*- coding: utf-8 -*-
"""交付整理：只做标题回填、L13 互补时间行合并、重写 01；不改抽取数值。"""
import json
import os
import re

import prep
import writer

HERE = os.path.dirname(os.path.abspath(__file__))
GROUP = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(GROUP, "产出", "第二轮")
WORK = os.path.join(OUT, "_work")
EVAL = os.path.join(GROUP, "调查对象", "评测集")

PAPERS = {
    "L13": os.path.join(EVAL, "2013_LopezSanchez_NatNano", "论文_正式版.pdf"),
    "B14": os.path.join(EVAL, "2014_Buscema_NanoLett", "论文_正式版.pdf"),
    "D14": os.path.join(EVAL, "2014_Deng_ACSNano", "论文_正式版.pdf"),
}


def title_from_p1(pdf):
    pages = prep.load_documents(pdf, None)
    p1 = next((p for p in pages if p["doc"] == "main" and p["no"] == 1), None)
    if not p1:
        return ""
    h = p1["height"]
    for b in p1["blocks"]:
        t = b["text"].strip()
        if b["kind"] != "text" or not t:
            continue
        if b["bbox"][1] > h * 0.25:
            continue
        if len(t) < 15 or "@" in t or "University" in t or "ABSTRACT" in t.upper():
            continue
        if "*" in t or "," in t:
            continue
        return t
    return ""


def merge_l13_times(perfs):
    """同一句原文给出 rise=4s/fall=9s，模型拆成两行；合并为一行，不改变数值。"""
    if len(perfs) < 3:
        return perfs

    def filled(v):
        return v is not None and v != "" and "未获取" not in str(v)

    p2, p3 = perfs[1], perfs[2]
    if (filled(p2.get("上升时间_μs")) and not filled(p2.get("下降时间_μs"))
            and filled(p3.get("下降时间_μs")) and not filled(p3.get("上升时间_μs"))
            and p2.get("偏压Vds_V") == p3.get("偏压Vds_V")
            and p2.get("栅压Vg_V") == p3.get("栅压Vg_V")):
        p2["下降时间_μs"] = p3["下降时间_μs"]
        p2["数据出处"] = "正文 p4（同一句同时给出 rise 4 s / decay 9 s）"
        p2["备注"] = (str(p2.get("备注", "")) +
                      "；原文同一句同时给出 fall=9 s，模型拆成两行，交付前合并；数值未改")
        perfs = [perfs[0], p2] + perfs[3:]
    return perfs


def main():
    docs, devices, perfs = [], [], []
    for tag in ("L13", "B14", "D14"):
        r = json.load(open(os.path.join(WORK, "result_%s.json" % tag), encoding="utf-8"))
        doc = r["doc"]
        if not doc.get("标题") or "未获取" in str(doc.get("标题")):
            t = title_from_p1(PAPERS[tag])
            if t:
                doc["标题"] = t
        ds = r["devices"]
        ps = r["perfs"]
        if tag == "L13":
            ps = merge_l13_times(ps)
            for i, p in enumerate(ps, 1):
                p["性能编号"] = "L13-D1-P%d" % i
        docs.append(doc)
        devices.extend(ds)
        perfs.extend(ps)

    writer.write_workbook(os.path.join(OUT, "01-三篇结果.xlsx"), docs, devices, perfs)
    print("[01] rows doc=%d device=%d perf=%d" % (len(docs), len(devices), len(perfs)))
    for d in docs:
        print("  ", d.get("文献简称"), "|", d.get("标题"))


if __name__ == "__main__":
    main()
