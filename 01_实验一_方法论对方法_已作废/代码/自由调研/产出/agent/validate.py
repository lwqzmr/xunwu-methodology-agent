# -*- coding: utf-8 -*-
"""validate.py —— 交付前的硬校验：必填、选项、数值、DOI、10 个核对面。"""

import re
from schema import (CHOICES, MULTI, NUMERIC, DOC_REQUIRED, DEVICE_REQUIRED,
                    PERF_REQUIRED, HEADERS)


def _s(v):
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return ",".join(str(x) for x in v)
    return str(v).strip()


def _filled(v):
    return _s(v) not in ("", "None", "null")


def _is_number(v):
    if isinstance(v, (int, float)):
        return True
    return bool(re.fullmatch(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", _s(v)))


def check_options(row, table):
    bad = []
    for f in HEADERS[table]:
        v = row.get(f)
        if not _filled(v):
            continue
        s = _s(v).replace("，", ",")
        if "未获取" in s:
            continue
        if f in CHOICES:
            for part in [p.strip() for p in s.split(",")]:
                if part and part not in CHOICES[f]:
                    bad.append(f"{f}={part}")
        if f in MULTI:
            for part in [p.strip() for p in s.split(",")]:
                if part and part not in MULTI[f]:
                    bad.append(f"{f}={part}")
    return bad


def check_required(row, table):
    req = {"doc": DOC_REQUIRED, "device": DEVICE_REQUIRED, "perf": PERF_REQUIRED}[table]
    return [f for f in req if not _filled(row.get(f))]


def check_numeric(row):
    bad = []
    for f in NUMERIC:
        v = row.get(f)
        if not _filled(v) or "未获取" in _s(v):
            continue
        if not _is_number(v):
            bad.append(f"{f}={v}")
    return bad


def ten_faces(doc, devices, perfs):
    """返回 10 个核对面：[(#, 名称, 值, 是否通过, 证据字段)]"""
    d = doc or {}
    dev = devices[0] if devices else {}
    rows = perfs or []

    def p_cond(p):
        conds = []
        for f in ("波长_nm", "偏压Vds_V", "栅压Vg_V", "原文光功率表述"):
            if _filled(p.get(f)):
                conds.append(f"{f}={p.get(f)}")
        return "，".join(conds)

    def find_best():
        for p in rows:
            if _s(p.get("是否文中最优值")) == "文中最优值":
                return p
        best = None
        for p in rows:
            v = p.get("响应度_A/W")
            if isinstance(v, (int, float)) and (best is None or v > best):
                best = v
        for p in rows:
            if p.get("响应度_A/W") == best:
                return p
        return {}

    best = find_best()
    zero = next((p for p in rows if _s(p.get("栅压Vg_V")) in ("0", "0.0") and
                 isinstance(p.get("响应度_A/W"), (int, float))), {})
    switch = next((p for p in rows if (isinstance(p.get("上升时间_μs"), (int, float)) and p["上升时间_μs"] > 0)
                   or (isinstance(p.get("下降时间_μs"), (int, float)) and p["下降时间_μs"] > 0)), {})

    faces = [
        (1, "DOI", d.get("DOI"), bool(re.search(r"10\.\d{4,9}/\S+", _s(d.get("DOI")))), "DOI"),
        (2, "期刊+出版年", f"{_s(d.get('期刊'))} / {_s(d.get('年份'))}",
         _filled(d.get("期刊")) and _filled(d.get("年份")), "期刊,年份"),
        (3, "第一作者+通讯作者", f"{_s(d.get('第一作者'))} / {_s(d.get('通讯作者/课题组'))}",
         _filled(d.get("第一作者")) and _filled(d.get("通讯作者/课题组")), "第一作者,通讯作者/课题组"),
        (4, "吸光层/层数/厚度", f"{_s(dev.get('吸光层材料'))} / {_s(dev.get('层数'))} / {_s(dev.get('厚度_nm'))} nm",
         _filled(dev.get("吸光层材料")) and _filled(dev.get("层数")) and _is_number(dev.get("厚度_nm")),
         "吸光层材料,层数,厚度_nm"),
        (5, "沟道 L/W", f"L={_s(dev.get('沟道长度_μm'))} μm, W={_s(dev.get('沟道宽度_μm'))} μm",
         _is_number(dev.get("沟道长度_μm")) and _is_number(dev.get("沟道宽度_μm")),
         "沟道长度_μm,沟道宽度_μm"),
        (6, "电极/衬底/栅介质", f"{_s(dev.get('电极材料'))} / {_s(dev.get('衬底'))} / {_s(dev.get('栅介质'))} / {_s(dev.get('器件堆叠结构'))}",
         _filled(dev.get("电极材料")) and _filled(dev.get("衬底")) and _filled(dev.get("栅介质")),
         "电极材料,衬底,栅介质,器件堆叠结构"),
        (7, "响应度+条件", f"{_s(best.get('响应度_A/W'))} A/W；{p_cond(best)}",
         isinstance(best.get("响应度_A/W"), (int, float)) and best["响应度_A/W"] > 0
         and all(_filled(best.get(f)) for f in ("波长_nm", "偏压Vds_V", "栅压Vg_V", "原文光功率表述")),
         "响应度_A/W,波长_nm,偏压Vds_V,栅压Vg_V,原文光功率表述"),
        (8, "零栅压响应度", f"{_s(zero.get('响应度_A/W'))} A/W @ Vg={_s(zero.get('栅压Vg_V'))} V",
         isinstance(zero.get("响应度_A/W"), (int, float)) and zero["响应度_A/W"] > 0, "栅压Vg_V,响应度_A/W"),
        (9, "波长+开关时间", f"{_s(best.get('波长_nm'))} nm；上升 {_s(switch.get('上升时间_μs'))} μs / 下降 {_s(switch.get('下降时间_μs'))} μs",
         _is_number(best.get("波长_nm")) and (isinstance(switch.get("上升时间_μs"), (int, float))
         or isinstance(switch.get("下降时间_μs"), (int, float))),
         "波长_nm,上升时间_μs,下降时间_μs"),
        (10, "带隙/类型/器件类型/机制", f"{_s(dev.get('带隙_eV'))} eV, {_s(dev.get('带隙类型'))}, {_s(dev.get('器件类型'))}, {_s(dev.get('工作机制'))}",
         _is_number(dev.get("带隙_eV")) and _filled(dev.get("带隙类型")) and _filled(dev.get("器件类型"))
         and _filled(dev.get("工作机制")), "带隙_eV,带隙类型,器件类型,工作机制"),
    ]
    return faces


def report(doc, devices, perfs):
    out = {"required_missing": {}, "option_violations": {}, "numeric_bad": {},
           "faces": ten_faces(doc, devices, perfs), "fabrication": []}
    out["required_missing"]["doc"] = check_required(doc, "doc")
    for i, d in enumerate(devices, 1):
        m = check_required(d, "device")
        if m:
            out["required_missing"][f"device D{i}"] = m
    for i, p in enumerate(perfs, 1):
        m = check_required(p, "perf")
        if m:
            out["required_missing"][f"perf P{i}"] = m
    out["option_violations"]["doc"] = check_options(doc, "doc")
    for i, d in enumerate(devices, 1):
        v = check_options(d, "device")
        if v:
            out["option_violations"][f"device D{i}"] = v
    for i, p in enumerate(perfs, 1):
        v = check_options(p, "perf")
        if v:
            out["option_violations"][f"perf P{i}"] = v
    for i, d in enumerate(devices, 1):
        n = check_numeric(d)
        if n:
            out["numeric_bad"][f"device D{i}"] = n
    for i, p in enumerate(perfs, 1):
        n = check_numeric(p)
        if n:
            out["numeric_bad"][f"perf P{i}"] = n
    # 编造守卫：有具体值但没出处/来源
    for i, p in enumerate(perfs, 1):
        has_value = any(p.get(f) not in (None, "", "未获取") for f in HEADERS["perf"][2:])
        if has_value and (not _filled(p.get("数据出处")) or not _filled(p.get("数值来源"))):
            out["fabrication"].append(f"perf P{i} 有值但缺 数据出处/数值来源")
    return out


def print_report(rep):
    print("\n========== 抽取结果自检 ==========")
    ok_faces = 0
    for n, name, val, ok, src in rep["faces"]:
        print(f"[{'PASS' if ok else 'FAIL'}] 核对面{n} {name}: {val}")
        ok_faces += 1 if ok else 0
    print(f"[FACES] {ok_faces}/10")
    for k, v in rep["required_missing"].items():
        print(f"[REQUIRED] {k}: {v}")
    for k, v in rep["option_violations"].items():
        print(f"[OPTION] {k}: {v}")
    for k, v in rep["numeric_bad"].items():
        print(f"[NUMERIC] {k}: {v}")
    for x in rep["fabrication"]:
        print(f"[FABRICATION] {x}")
    def has_bad(d):
        return any(bool(v) for v in d.values())
    return ok_faces == 10 and not has_bad(rep["required_missing"]) \
        and not has_bad(rep["option_violations"]) and not has_bad(rep["numeric_bad"]) \
        and not rep["fabrication"]
