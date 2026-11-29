# -*- coding: utf-8 -*-
"""run.py —— 一条命令跑通：PDF -> 三张表 xlsx + token 流水

用法（在 产出\\agent 目录下）：
  python run.py --version 5 --main "..\\..\\调查对象\\调试样本_Yin2012\\论文_正式版.pdf" `
                --si "..\\..\\调查对象\\调试样本_Yin2012\\补充材料_手稿与SI.pdf" `
                --out "..\\03-Yin结果.xlsx"
"""
import argparse
import json
import os
import sys
import time

import config_loader
import llm as llm_mod
import logutil
import pack
import prep
import prompts
import schema
import validate
import writer

HERE = os.path.dirname(os.path.abspath(__file__))


def p(*xs):
    return os.path.join(HERE, *xs)


def ensure_prep(pdf, workdir, dpi, refresh=False):
    meta_path = os.path.join(workdir, "meta.json")
    if not refresh and os.path.exists(meta_path):
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
        pngs = [os.path.join(workdir, m["png"]) for m in meta["rendered"]]
        same_src = (meta.get("source_path") == os.path.abspath(pdf)
                    and meta.get("source_size") == os.path.getsize(pdf)
                    and int(meta.get("source_mtime") or -1) == int(os.path.getmtime(pdf)))
        if same_src and len(pngs) == meta["pages"] and all(os.path.exists(x) for x in pngs):
            return meta
    return prep.render(pdf, workdir, "auto", dpi)


def empty_si_meta():
    """无 SI 的论文：不解析、不渲染，返回 0 页空包。"""
    return {"file": "", "pages": 0, "parser": "none", "chars_total": 0,
            "media_total": 0, "rendered": []}


def call_json(L, prompt, stage, max_tokens, images=None, chars=0):
    raw = L.chat(prompts.SYSTEM, prompt, stage, max_tokens=max_tokens,
                 json_mode=True, images=images, chars=chars)
    try:
        return llm_mod.parse_json(raw), raw
    except Exception as e:
        print("[ERR] %s JSON 解析失败：%s" % (stage, e))
        return None, raw


def as_list(obj, *keys):
    if obj is None:
        return []
    if isinstance(obj, list):
        return obj
    for k in keys:
        if isinstance(obj.get(k), list):
            return obj[k]
    return []


def as_dict(obj, *keys):
    if obj is None:
        return {}
    if isinstance(obj, dict):
        for k in keys:
            if isinstance(obj.get(k), dict):
                return obj[k]
        return obj
    return {}


def build_packs(pages_main, pages_si, caps_main, caps_si, version):
    si_desc = (" + SI p1–p%d" % len(pages_si)) if pages_si else "（无 SI）"
    full = pack.format_pack(
        pages_main, sorted(pages_main), caps=caps_main + caps_si,
        header="【材料范围】主文 p1–p%d%s，全量送入（未做任何裁剪；图注已置顶）"
               % (len(pages_main), si_desc))
    if pages_si:
        full += "\n\n" + pack.format_pack(pages_si, sorted(pages_si), header="【SI 全文】")
    docp = pack.format_pack(
        pages_main, [1, 2], caps=caps_main,
        header="【材料范围】主文 p1–p2（题名/作者/期刊/DOI 页）")
    if pages_si:
        docp += "\n\n" + pack.format_pack(pages_si, [1, 25], header="【SI 题名页】")
    perfp = pack.format_pack(
        pages_main, sorted(pages_main), caps=caps_main + caps_si,
        header="【材料范围】主文全文 + 图注（性能条件的第一落点）")
    return {"full": full, "doc": docp, "perf": perfp}


def naive_prompt(text):
    fields_doc = "、".join(schema.DOC_FIELDS)
    fields_dev = "、".join(schema.DEVICE_FIELDS)
    fields_perf = "、".join(schema.PERF_FIELDS)
    return (
        "从下面这篇论文里抽三张表，输出 JSON（键：doc / devices / perf）。\n"
        "文献表字段：%s\n器件表字段：%s\n性能表字段：%s\n"
        "材料：\n%s\n" % (fields_doc, fields_dev, fields_perf, text))


def postprocess(rows, table, coverage, source_text):
    return validate.postprocess(rows, table, coverage, source_text)


def repair_table(L, table, rows, issues, max_tokens, stage):
    if not issues:
        return rows, issues
    payload = {"doc": rows} if table == "doc" else ({"devices": rows} if table == "device" else {"perf": rows})
    pr = prompts.repair_prompt(table, payload, issues)
    obj, _ = call_json(L, pr, stage, max_tokens, chars=len(pr))
    if obj is None:
        return rows, issues
    got = as_list(obj, "doc", "devices", "perf") if table != "doc" else [as_dict(obj, "doc")]
    return got or rows, issues


def run(args):
    cfg = config_loader.load(p("config.json"))
    api = cfg["api"]
    print("模型：%s（任务书称 %s）" % (api["model"], api.get("model_alias_in_task")))
    ledger = args.ledger or os.path.join(HERE, cfg["paths"]["ledger"].replace("\\", os.sep))
    ledger = os.path.abspath(ledger)
    work_base = os.path.join(HERE, cfg["paths"]["work"], args.work_sub) if args.work_sub \
        else os.path.join(HERE, cfg["paths"]["work"])
    main_dir = os.path.join(work_base, "main")
    si_dir = os.path.join(work_base, "si")
    work_root = os.path.join(work_base, "v%d" % args.version)
    os.makedirs(work_root, exist_ok=True)
    dpi = cfg["run"]["image_dpi"]

    m_meta = ensure_prep(args.main, main_dir, dpi, args.refresh)
    if args.si:
        s_meta = ensure_prep(args.si, si_dir, dpi, args.refresh)
        pages_si = pack.load_pages(si_dir, "si")
    else:
        s_meta = empty_si_meta()
        os.makedirs(si_dir, exist_ok=True)
        pages_si = {}
    pages_main = pack.load_pages(main_dir, "main")
    caps_main = pack.extract_captions(pages_main)
    caps_si = pack.extract_captions(pages_si)
    print("解析：主文 %d 页 %d 字符 / SI %d 页 %d 字符（解析器 %s）"
          % (m_meta["pages"], m_meta["chars_total"], s_meta["pages"], s_meta["chars_total"],
             m_meta["parser"]))
    print("图注：主文 %d 条 / SI %d 条；PDF 内嵌图 %d + %d 个（不会自动进上下文，需渲染）"
          % (len(caps_main), len(caps_si), m_meta["media_total"], s_meta["media_total"]))

    P = build_packs(pages_main, pages_si, caps_main, caps_si, args.version)
    source_text = "\n".join(pages_main.values()) + "\n" + "\n".join(pages_si.values())
    meta = dict(cfg["run_meta"])
    if args.doc_short:
        meta["doc_short"] = args.doc_short
    if args.group:
        meta["group"] = args.group
    if args.owner:
        meta["owner"] = args.owner
    if args.source:
        meta["literature_source"] = args.source
    L = llm_mod.LLM(cfg, ledger)

    coverage = args.version >= 3  # v1/v2 没送 SI 或严重截断，只能标"未送入"
    miss = validate.MISSING_IN_TEXT if coverage else validate.MISSING_NOT_SENT

    devices = [{"器件编号": "D01", "器件说明": "主器件（未枚举，单对象假设）"}]

    # ---------- v1：单次调用、自然语言字段、截断 ----------
    if args.version == 1:
        text = (pages_main.get(1, "") + "\n" + pages_main.get(2, "") + "\n" + pages_main.get(3, ""))[:8000]
        pr = naive_prompt(text)
        obj, raw = call_json(L, pr, "v1_naive", 8000, chars=len(text))
        with open(os.path.join(work_root, "raw_v1.json"), "w", encoding="utf-8") as f:
            f.write(raw or "")
        doc = as_dict(obj, "doc", "文献表")
        devices = as_list(obj, "devices", "器件表")
        perf = as_list(obj, "perf", "性能表")
        doc_rows = [doc] if doc else []
        dev_rows = devices
        perf_rows = perf
        doc_rows, iss_d = postprocess(doc_rows, "doc", False, source_text) if doc_rows else ([], [])
        dev_rows, iss_v = postprocess(dev_rows, "device", False, source_text) if dev_rows else ([], [])
        perf_rows, iss_p = postprocess(perf_rows, "perf", False, source_text) if perf_rows else ([], [])
        issues = iss_d + iss_v + iss_p + validate.cross_checks(dev_rows, perf_rows)
    else:
        # ---------- 文献 ----------
        print("\n[STAGE] S3-doc：抽文献表（p1–p2 + SI 封面）")
        obj, raw = call_json(L, prompts.doc_prompt(P["doc"], meta, version_hints=args.version >= 2),
                             "v%d_doc" % args.version, cfg["run"]["max_tokens_doc"],
                             chars=len(P["doc"]))
        with open(os.path.join(work_root, "raw_doc.json"), "w", encoding="utf-8") as f:
            f.write(raw or "")
        doc = as_dict(obj, "doc", "文献表")
        doc_rows = [doc] if doc else []
        doc_rows, iss_d = postprocess(doc_rows, "doc", coverage, source_text)

        # ---------- 器件枚举（v3+） ----------
        if args.version >= 3:
            print("\n[STAGE] S3-enum：器件枚举（先枚举、后抽字段）")
            obj, raw = call_json(L, prompts.enum_prompt(P["full"]), "v%d_enum" % args.version,
                                 cfg["run"]["max_tokens_enum"], chars=len(P["full"]))
            with open(os.path.join(work_root, "raw_enum.json"), "w", encoding="utf-8") as f:
                f.write(raw or "")
            devices = as_list(obj, "devices")
            if not devices:
                devices = [{"器件编号": "D01", "器件说明": "枚举为空，退回单对象", "依据": ""}]
        print("器件枚举：%d 个 -> %s" % (len(devices),
              [d.get("器件编号") for d in devices]))

        # ---------- 器件字段 ----------
        print("\n[STAGE] S3-device：逐器件抽字段（全量包 %d 字符）" % len(P["full"]))
        pack_dev = P["full"]
        obj, raw = call_json(L,
                             prompts.device_prompt(pack_dev, devices, version_hints=args.version >= 3),
                             "v%d_device" % args.version, cfg["run"]["max_tokens_device"],
                             chars=len(pack_dev))
        with open(os.path.join(work_root, "raw_device.json"), "w", encoding="utf-8") as f:
            f.write(raw or "")
        dev_rows = as_list(obj, "devices", "器件")
        dev_rows, iss_v = postprocess(dev_rows, "device", coverage, source_text)

        # ---------- 性能 ----------
        print("\n[STAGE] S3-perf：抽性能表（一条条件一行）")
        pack_perf = P["full"] if args.version >= 3 else P["perf"]
        obj, raw = call_json(L,
                             prompts.perf_prompt(pack_perf, devices, version_hints=args.version >= 3),
                             "v%d_perf" % args.version, cfg["run"]["max_tokens_perf"],
                             chars=len(pack_perf))
        with open(os.path.join(work_root, "raw_perf.json"), "w", encoding="utf-8") as f:
            f.write(raw or "")
        perf_rows = as_list(obj, "perf", "性能")
        perf_rows, iss_p = postprocess(perf_rows, "perf", coverage, source_text)
        issues = iss_d + iss_v + iss_p
        cross = validate.cross_checks(dev_rows, perf_rows)
        issues += cross
        if cross:
            print("交叉校验：%d 条（器件重复/性能归属）" % len(cross))

        # ---------- v4+ 回修 ----------
        if args.version >= 4:
            print("\n[STAGE] S4-repair：按校验问题回修（禁止跨行复制）")
            for table, max_rep in (("doc", 1), ("device", 2), ("perf", 2)):
                for r in range(max_rep):
                    pref = "[%s#" % table
                    if table == "doc":
                        cur, cur_issues = doc_rows, [x for x in issues if x.startswith(pref)]
                    elif table == "device":
                        cur, cur_issues = dev_rows, [x for x in issues if x.startswith(pref)]
                    else:
                        cur, cur_issues = perf_rows, [x for x in issues if x.startswith(pref)]
                    if not cur_issues:
                        break
                    got, _ = repair_table(L, table, cur, cur_issues,
                                          cfg["run"]["max_tokens_repair"],
                                          "v%d_repair_%s_r%d" % (args.version, table, r + 1))
                    if table == "doc" and (not got or not got[0]):
                        break
                    got, _ = postprocess(got, table, coverage, source_text)
                    if table == "doc":
                        doc_rows = got
                    elif table == "device":
                        dev_rows = got
                    else:
                        perf_rows = got
                    others = [x for x in issues if not x.startswith(pref)]
                    _, new_iss = postprocess(got, table, coverage, source_text)
                    issues = others + new_iss
            # 回修后重算一遍总账（postprocess 幂等，不会重复追加备注）
            final = []
            _, i1 = postprocess(doc_rows, "doc", coverage, source_text)
            final += i1
            _, i2 = postprocess(dev_rows, "device", coverage, source_text)
            final += i2
            _, i3 = postprocess(perf_rows, "perf", coverage, source_text)
            final += i3
            issues = final + validate.cross_checks(dev_rows, perf_rows)

    # ---------- v5 读图 ----------
    img_report = None
    if args.version >= 5 and args.image != "off":
        print("\n[STAGE] S5-image：按图注页渲染图读图实测（通用轴/标注读取）")
        img_report = read_images_generic(L, work_root, cfg, args.version,
                                         caps=caps_main, main_dir=main_dir,
                                         pages_limit=args.image_pages)

    # ---------- 写表 ----------
    if not doc_rows:
        doc_rows = [{f: miss for f in schema.DOC_FIELDS}]
        issues.append("doc 为空，整行以未获取占位")
    if not dev_rows:
        dev_rows = [{f: miss for f in schema.DEVICE_FIELDS}]
        issues.append("device 为空，整行以未获取占位")
    if not perf_rows:
        perf_rows = [{f: miss for f in schema.PERF_FIELDS}]
        issues.append("perf 为空，整行以未获取占位")

    out_path = os.path.abspath(args.out)
    print("\n[STAGE] S6-write：写 xlsx 三表 -> %s" % out_path)
    writer.write(out_path, doc_rows, dev_rows, perf_rows, missing_token=miss)

    report = {
        "version": args.version,
        "model": api["model"],
        "model_alias": api.get("model_alias_in_task"),
        "parser": m_meta["parser"],
        "chars": {"main": m_meta["chars_total"], "si": s_meta["chars_total"]},
        "pages": {"main": m_meta["pages"], "si": s_meta["pages"]},
        "media_total": {"main": m_meta["media_total"], "si": s_meta["media_total"]},
        "captions": {"main": len(caps_main), "si": len(caps_si)},
        "coverage_complete": coverage,
        "counts": {"doc": len(doc_rows), "device": len(dev_rows), "perf": len(perf_rows)},
        "issue_count": len(issues),
        "issues": issues,
        "usage": L.summary(),
        "output": out_path,
        "image": img_report,
        "key_fields": key_check(doc_rows, dev_rows, perf_rows),
    }
    with open(os.path.join(work_root, "run_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("\n=== v%d 结果 ===" % args.version)
    print("行数：文献 %d / 器件 %d / 性能 %d；校验问题 %d 条"
          % (len(doc_rows), len(dev_rows), len(perf_rows), len(issues)))
    for k, v in report["key_fields"].items():
        print("  %-18s %s" % (k, v))
    print("token：%s" % json.dumps(L.summary(), ensure_ascii=False))
    print("输出：%s" % out_path)
    return report


def key_check(doc_rows, dev_rows, perf_rows):
    d = doc_rows[0] if doc_rows else {}
    v = dev_rows[0] if dev_rows else {}
    k = {}
    k["DOI"] = d.get("DOI")
    k["期刊"] = d.get("期刊")
    k["年份"] = d.get("年份")
    k["第一作者"] = d.get("第一作者")
    k["层数"] = v.get("层数")
    k["厚度_nm"] = v.get("厚度_nm")
    k["沟道L_μm"] = v.get("沟道长度_μm")
    k["沟道W_μm"] = v.get("沟道宽度_μm")
    vals = []
    for r in perf_rows:
        if isinstance(r.get("响应度_A/W"), (int, float)):
            vals.append((r.get("性能编号"), r.get("响应度_A/W"), r.get("栅压Vg_V")))
    k["响应度行"] = vals[:6]
    times = [r.get("上升时间_μs") for r in perf_rows if isinstance(r.get("上升时间_μs"), (int, float))]
    k["上升时间_μs"] = times[:3]
    return k


def read_images_generic(L, work_root, cfg, version=5, caps=None, main_dir=None, pages_limit=4):
    """按本页图注通用读图：取含图注的前 N 页，问轴/标注/关键点，不写死某篇的图号与目标。"""
    base = main_dir or os.path.join(HERE, cfg["paths"]["work"], "main")
    caps = caps or []
    pages = sorted({c["page"] for c in caps})[:pages_limit]
    out = {"pages": [], "consistency": [], "mode": "generic_caption_pages"}
    if not pages:
        print("读图：未找到图注页，跳过（0 页）")
        return out
    for page in pages:
        labels = "；".join(c["label"] for c in caps if c["page"] == page)
        qs = [
            "本页包含哪些图（%s）？逐幅给出图号、横轴与纵轴的物理量、范围、刻度是线性还是对数。" % labels,
            "图上用文字/箭头/虚线直接标注的数值有哪些？逐条给出 target、value、unit。",
            "在图中标称条件下，读出关键数据点（峰值、某偏压/功率/波长处）的近似值，给单位；读不出写读不出。",
        ]
        png = os.path.join(base, "page_%03d.png" % page)
        pr = prompts.image_prompt(page, qs)
        obj, raw = call_json(L, pr, "v%d_image_p%d" % (version, page), 4000,
                             images=[png], chars=0)
        with open(os.path.join(work_root, "raw_image_p%d.json" % page), "w", encoding="utf-8") as f:
            f.write(raw or "")
        readings = as_list(obj, "readings")
        out["pages"].append({"page": page, "readings": readings})
        print("读图 p%d：%s" % (page, json.dumps(readings, ensure_ascii=False)[:600]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", type=int, default=5, choices=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])
    ap.add_argument("--main", required=True)
    ap.add_argument("--si", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--doc-short", default="")
    ap.add_argument("--group", default="")
    ap.add_argument("--owner", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--work-sub", default="")
    ap.add_argument("--ledger", default="")
    ap.add_argument("--image", choices=["auto", "off"], default="auto")
    ap.add_argument("--image-pages", type=int, default=4)
    args = ap.parse_args()
    logpath = logutil.start_run(args.version, os.path.join(HERE, "_logs"), sys.argv)
    try:
        run(args)
    finally:
        print("[LOG] %s" % logpath)
        logutil.close()


if __name__ == "__main__":
    main()
