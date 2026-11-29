# -*- coding: utf-8 -*-
"""validate.py —— 独立校验层：单位换算、上标还原、选项白名单、必填兜底、数字落地

对应手册 13.5：单位换算、上标还原、选项白名单、编号链、必填兜底全部由程序做，
不靠模型"下次注意"。模型只做判断，不做格式。

对应前轮发现：
  F07 指标五元组 -> check_conditions() 检查每条性能的 波长/光功率/偏压/栅压
  F08 上标与单位高频陷阱 -> UNIT_TABLE + repair_superscript()
  F04 答案落在文本层 -> value_grounded() 把每个数值回到原文找一次
"""
import math
import re

import schema

EMPTY_TOKENS = {"", None, "未获取", "未获取（文中没有）", "未获取（未送入）", "N/A", "无数据"}
MISSING_IN_TEXT = "未获取（文中没有）"
MISSING_NOT_SENT = "未获取（未送入）"

# 单位换算表：field -> {unit: factor to canonical}
UNIT_TABLE = {
    "响应度_A/W": {"A/W": 1, "A W-1": 1, "mA/W": 1e-3, "mA W-1": 1e-3, "μA/W": 1e-6, "nA/W": 1e-9},
    "电压响应度_V/W": {"V/W": 1, "mV/W": 1e-3},
    "EQE_%": {"%": 1},
    "上升时间_μs": {"μs": 1, "us": 1, "ms": 1e3, "s": 1e6, "ns": 1e-3},
    "下降时间_μs": {"μs": 1, "us": 1, "ms": 1e3, "s": 1e6, "ns": 1e-3},
    "3dB带宽_Hz": {"Hz": 1, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9},
    "波长_nm": {"nm": 1, "μm": 1e3, "um": 1e3},
    "光谱响应下限_nm": {"nm": 1, "μm": 1e3},
    "光谱响应上限_nm": {"nm": 1, "μm": 1e3},
    "沟道长度_μm": {"μm": 1, "um": 1, "nm": 1e-3},
    "沟道宽度_μm": {"μm": 1, "um": 1, "nm": 1e-3},
    "有效面积_μm²": {"μm²": 1, "μm2": 1, "um2": 1, "cm²": 1e8},
    "厚度_nm": {"nm": 1, "Å": 0.1, "A": 0.1},
    "光功率密度_mW/cm²": {"mW/cm²": 1, "mW/cm2": 1, "W/cm²": 1e3, "W/cm2": 1e3,
                        "μW/cm²": 1e-3, "uW/cm2": 1e-3},
    "偏压Vds_V": {"V": 1, "mV": 1e-3},
    "栅压Vg_V": {"V": 1, "mV": 1e-3},
    "温度_K": {"K": 1},
    "带隙_eV": {"eV": 1, "meV": 1e-3},
    "光电导增益": {"": 1},
    "偏振各向异性比": {"": 1},
    "光暗电流比": {"": 1},
    "线性动态范围_dB": {"dB": 1},
    "年份": {"": 1},
}

SUB_ALIAS = {
    "SiO2": "SiO₂", "MoS2": "MoS₂", "WS2": "WS₂", "WSe2": "WSe₂", "MoSe2": "MoSe₂",
    "MoTe2": "MoTe₂", "ReS2": "ReS₂", "ReSe2": "ReSe₂", "PtS2": "PtS₂", "PtSe2": "PtSe₂",
    "PdSe2": "PdSe₂", "In2Se3": "In₂Se₃", "SnS2": "SnS₂", "Bi2O2Se": "Bi₂O₂Se",
    "Bi2Se3": "Bi₂Se₃", "HfO2": "HfO₂", "Al2O3": "Al₂O₃", "SiO₂/Si": "SiO₂/Si",
    "Si/SiO₂": "SiO₂/Si", "Si/SiO2": "SiO₂/Si",
}

NUM_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?")


def is_empty(v):
    if isinstance(v, (list, tuple)):
        return len(v) == 0
    if v is None:
        return True
    if isinstance(v, str):
        s = v.strip()
        if s in EMPTY_TOKENS:
            return True
        if s.startswith("未获取"):
            return True
    return False


def _strip_noise(s):
    s = str(s).replace("≈", "").replace("∼", "").replace("~", "").replace("约", "")
    s = s.replace("ca.", "").replace("ca", "").replace(" ", "").replace("　", "")
    return s.strip()


def repair_superscript(s):
    """把文本层丢掉的上下标还原：'∼103' -> 1000；'1 108' -> 1e8；'cm-2' -> cm⁻²（仅用于比探测率等科学计数列）"""
    s = str(s)
    # 10 的幂：10 3 / 103 / 10^3
    m = re.fullmatch(r"(?:1[×xX])?10\s*(?:[-^]\s*)?([0-9])", _strip_noise(s))
    if m:
        return "1e%d" % int(m.group(1))
    m = re.fullmatch(r"1[×xX]10\s*([0-9])", _strip_noise(s))
    if m:
        return "1e%d" % int(m.group(1))
    return s


def to_number(v, field):
    """把带单位的原文值换算到字段要求的标准单位。返回 (float|None, note)。"""
    if is_empty(v):
        return None, ""
    raw = str(v).strip()
    if field in ("光暗电流比", "比探测率_Jones", "NEP_W/Hz^0.5", "暗电流_A", "光电导增益"):
        raw = repair_superscript(raw)
    s = _strip_noise(raw)
    s = re.sub(r"[（(][^）)]*[）)]", "", s)  # 去掉数值格里的括号解释
    s = s.replace("，", ".").replace(",", ".")
    m = NUM_RE.search(s)
    if not m:
        return None, "无法解析数值: %s" % raw
    num = float(m.group(0))
    unit = s[m.end():]
    unit = unit.replace("−", "-").replace("^", "").strip()
    table = UNIT_TABLE.get(field)
    if table is None:
        return num, ""
    factor = None
    if unit in table:
        factor = table[unit]
    else:
        for u, f in sorted(table.items(), key=lambda kv: -len(kv[0])):
            if u and unit.startswith(u):
                factor = f
                break
    if factor is None:
        if unit == "":
            factor = 1
        else:
            return None, "单位不在换算表: %s=%s" % (field, raw)
    return num * factor, ""


def _fmt(x):
    if x is None:
        return None
    if abs(x - round(x)) < 1e-9:
        return int(round(x))
    return float("%.6g" % x)


def normalize_row(row, table, coverage_complete, issues, idx_label=""):
    fields = schema.all_fields(table)
    out = dict(row or {})
    for f in fields:
        if f not in out:
            out[f] = None
    # 1 选项别名归一
    for f in list(schema.CHOICES) + list(schema.MULTI):
        if f in out and not is_empty(out[f]):
            s = str(out[f]).replace("，", ",").replace("、", ",")
            parts = [p.strip() for p in s.split(",") if p.strip()]
            fixed = []
            for p in parts:
                p2 = SUB_ALIAS.get(p, p)
                if f == "缺失条件":
                    if p2 == "光功率密度":
                        p2 = "光功率"
                    if p2 not in schema.MULTI["缺失条件"]:
                        continue  # 温度等非四要素项不进本列，避免越界
                fixed.append(p2)
            out[f] = ",".join(fixed)
    # 2 数值字段换算
    for f in schema.NUMERIC & set(fields):
        if is_empty(out[f]):
            continue
        if f == "温度_K" and isinstance(out[f], str) and \
                ("室温" in out[f] or "room temperature" in out[f].lower()):
            out[f] = 300
            out.setdefault("_derived", []).append("温度_K")
            out["备注"] = (str(out.get("备注") or "").strip() +
                          "；原文为 room temperature，温度_K 按 300 K 记").strip("；")
            continue
        val, note = to_number(out[f], f)
        if note:
            issues.append("[%s] %s %s" % (idx_label, f, note))
            continue
        if val is not None:
            out[f] = _fmt(val)
    # 3 必填兜底（doc 缺元数据是错；device/perf 的"未获取"是合法值，不再报错）
    for f in schema.required(table):
        if is_empty(out.get(f)):
            out[f] = MISSING_IN_TEXT if coverage_complete else MISSING_NOT_SENT
            if table == "doc":
                issues.append("[%s] 必填缺失 %s -> %s" % (idx_label, f, out[f]))
    return out


def option_violations(row, table):
    bad = []
    fields = schema.all_fields(table)
    for f in fields:
        v = row.get(f)
        if is_empty(v):
            continue
        if isinstance(v, (list, tuple)):
            s = ",".join(str(x).strip() for x in v)
        else:
            s = str(v)
        if f in schema.CHOICES:
            for part in [p.strip() for p in s.split(",")]:
                if part and part not in schema.CHOICES[f]:
                    bad.append("%s=%s" % (f, part))
        if f in schema.MULTI:
            for part in [p.strip() for p in s.split(",")]:
                if part and part not in schema.MULTI[f]:
                    bad.append("%s=%s" % (f, part))
    return bad


def derive_device(row, issues, idx_label=""):
    """有效面积 = L×W（原文只给 L、W 时由程序算，标自行计算）"""
    L, W = row.get("沟道长度_μm"), row.get("沟道宽度_μm")
    if isinstance(L, (int, float)) and isinstance(W, (int, float)):
        area = _fmt(L * W)
        if is_empty(row.get("有效面积_μm²")):
            row["有效面积_μm²"] = area
            note = "有效面积=L×W=%s×%s=%s μm²，自行计算" % (L, W, area)
            add_note(row, note, key="有效面积=L×W")
        elif isinstance(row.get("有效面积_μm²"), (int, float)) and \
                abs(float(row["有效面积_μm²"]) - L * W) > 0.01 * L * W:
            issues.append("[%s] 有效面积与 L×W 不符：%s vs %s" % (idx_label, row["有效面积_μm²"], area))
    # 只有 L/W 的"未单独描述"器件是合法情况，不报缺参


def add_note(row, note, key=None):
    """备注追加（幂等）：key 已出现在备注里就不再重复写。"""
    cur = str(row.get("备注") or "").strip("；")
    if key and key in cur:
        return
    row["备注"] = (cur + "；" + note).strip("；")


def fill_global_wavelength(row, source_text, issues, idx_label=""):
    """图注没标波长时，从正文的 'constant excitation wavelength at 550 nm' 兜底提取。
    只对单波长响应类行生效；光谱扫描/带光谱上下限的行不填，避免把 550 错安到扫描行。"""
    if not is_empty(row.get("波长_nm")):
        return
    if not is_empty(row.get("光谱响应上限_nm")) or not is_empty(row.get("光谱响应下限_nm")):
        return
    if is_empty(row.get("响应度_A/W")) and is_empty(row.get("上升时间_μs")):
        return
    m = re.search(r"(?:constant\s+)?excitation\s+wavelength\s*(?:at|of)?\s*[∼~]?\s*([0-9.]+)\s*nm",
                  source_text, re.I)
    if m:
        row["波长_nm"] = _fmt(float(m.group(1)))
        row.setdefault("_derived", []).append("波长_nm")
        add_note(row, "图注未标波长，按正文恒定激发波长 %s nm 记（程序从原文提取）"
                 % row["波长_nm"], key="恒定激发波长")


def derive_perf(row, issues, idx_label="", spot_um2=None):
    """光功率密度换算与 EQE 计算（只在缺值时补，且标注自行计算）"""
    # 光功率密度
    if is_empty(row.get("光功率密度_mW/cm²")):
        expr = str(row.get("原文光功率表述") or "") + " " + str(row.get("备注") or "")
        pm = re.search(r"([0-9.]+)\s*(μW|uW|mW|W)", expr)
        sm = re.search(r"([0-9.]+)\s*[×xX]\s*([0-9.]+)\s*(μm2|μm²|um2)", expr)
        area = None
        if sm:
            area = float(sm.group(1)) * float(sm.group(2))
        elif spot_um2:
            area = spot_um2  # 从全文 Methods 里解析出的光斑面积（同一篇共用）
        if pm and area:
            p = float(pm.group(1))
            p_unit = pm.group(2).replace("uW", "μW")
            p_mw = {"μW": 1e-3, "mW": 1, "W": 1e3}[p_unit]
            a_cm2 = area * 1e-8
            dens = _fmt(p * p_mw / a_cm2)
            row["光功率密度_mW/cm²"] = dens
            row.setdefault("_derived", []).append("光功率密度_mW/cm²")
            note = "光功率密度=%s %s/(%s μm²)=%s mW/cm²（1 μm²=1e-8 cm²），自行计算" % (
                p, p_unit, _fmt(area), dens)
            add_note(row, note, key="光功率密度=")
        else:
            issues.append("[%s] 光功率密度缺失且无法从原文光功率/光斑换算" % idx_label)
    # EQE
    R, lam = row.get("响应度_A/W"), row.get("波长_nm")
    if is_empty(row.get("EQE_%")) and isinstance(R, (int, float)) and isinstance(lam, (int, float)) and lam:
        eqe = round(R * 1240.0 / lam * 100.0, 2)
        row["EQE_%"] = eqe
        row.setdefault("_derived", []).append("EQE_%")
        add_note(row, "EQE=R·1240/λ=%s×1240/%s=%.4g%%，自行计算" % (R, lam, eqe), key="EQE=")


def check_conditions(row):
    """F07：每条性能必须有 值+单位、波长、光功率、偏压、栅压；缺失条件由程序按四要素重算。"""
    missing = []
    if is_empty(row.get("波长_nm")):
        missing.append("波长")
    if is_empty(row.get("原文光功率表述")) and is_empty(row.get("光功率密度_mW/cm²")):
        missing.append("光功率")
    if is_empty(row.get("偏压Vds_V")):
        missing.append("偏压")
    if is_empty(row.get("栅压Vg_V")):
        missing.append("栅压")
    # 只有响应度类行才可能是"文中最优值"；时间/稳定性行一律按一般条件
    if is_empty(row.get("响应度_A/W")):
        row["是否文中最优值"] = "一般测量条件"
    row["缺失条件"] = ",".join(missing) if missing else "无"
    return missing


def value_grounded(row, table, source_text):
    """F04：把每个数值回原文找一次；找不到的列入报告（不直接改值）。"""
    bad = []
    text = source_text
    for f in schema.NUMERIC & set(schema.all_fields(table)):
        v = row.get(f)
        if not isinstance(v, (int, float)):
            continue
        cands = set()
        s = ("%g" % v)
        cands.add(s)
        if float(v).is_integer():
            cands.add(str(int(v)))
        # 换算前的常见原形
        if f == "响应度_A/W":
            cands |= {"%g" % (v * 1e3)}          # mA/W
        if f in ("上升时间_μs", "下降时间_μs"):
            cands |= {"%g" % (v / 1e3)}          # ms
        hit = any(c in text for c in cands)
        if not hit:
            bad.append("%s=%s（原文未见该数字）" % (f, s))
    return bad


def postprocess(rows, table, coverage_complete, source_text):
    issues, fixed = [], []
    spot = None
    m = re.search(r"([0-9.]+)\s*[×xX]\s*([0-9.]+)\s*(?:μm2|μm²|um2)", source_text)
    if m:
        spot = float(m.group(1)) * float(m.group(2))
    for i, r in enumerate(rows, 1):
        lab = "%s#%d" % (table, i)
        row = normalize_row(r, table, coverage_complete, issues, lab)
        if table == "device":
            derive_device(row, issues, lab)
        if table == "perf":
            fill_global_wavelength(row, source_text, issues, lab)
            derive_perf(row, issues, lab, spot)
            check_conditions(row)
            derived = set(row.get("_derived", []))
            for b in value_grounded(row, table, source_text):
                fname = b.split("=")[0]
                if fname in derived or row.get("数值来源") == "自行计算":
                    continue
                issues.append("[%s] %s" % (lab, b))
        for bad in option_violations(row, table):
            issues.append("[%s] 选项越界 %s" % (lab, bad))
        if table in ("device", "perf"):
            dedupe_notes(row)
        fixed.append(row)
    return fixed, issues


def dedupe_notes(row):
    """备注去重：同一指标（EQE/光功率密度/有效面积/恒定波长）只保留第一条说明。"""
    segs = [s.strip() for s in re.split(r"[；;]", str(row.get("备注") or "")) if s.strip()]
    tags = ["EQE", "光功率密度", "有效面积", "恒定激发波长"]
    keep, seen = [], set()
    for s in segs:
        tag = next((t for t in tags if t in s), None)
        if tag and tag in seen:
            continue
        if tag:
            seen.add(tag)
        keep.append(s)
    row["备注"] = "；".join(keep)


def summary(rows, table):
    fields = schema.all_fields(table)
    empty = 0
    for r in rows:
        for f in fields:
            if is_empty(r.get(f)):
                empty += 1
    return {"rows": len(rows), "empty_cells": empty,
            "filled_ratio": round(1 - empty / max(1, len(rows) * len(fields)), 3)}


def cross_checks(dev_rows, perf_rows):
    """器件-性能交叉校验：重复器件、性能挂错器件。"""
    import difflib
    issues = []
    # 1 重复/角色拆分（必须有"同一物理器件"的硬证据，不能只因描述相似就合并）
    for i in range(len(dev_rows)):
        for j in range(i + 1, len(dev_rows)):
            a, b = dev_rows[i], dev_rows[j]
            sa, sb = str(a.get("器件说明") or ""), str(b.get("器件说明") or "")
            if not sa or not sb:
                continue
            ratio = difflib.SequenceMatcher(None, sa, sb).ratio()
            la, lb = a.get("沟道长度_μm"), b.get("沟道长度_μm")
            wa, wb = a.get("沟道宽度_μm"), b.get("沟道宽度_μm")
            same_geom = isinstance(la, (int, float)) and la == lb and wa == wb
            same_stack = (not is_empty(a.get("厚度_nm"))) and \
                str(a.get("厚度_nm")) == str(b.get("厚度_nm")) and \
                str(a.get("电极材料")) == str(b.get("电极材料")) and \
                str(a.get("衬底")) == str(b.get("衬底"))
            role_split = ("FET" in sa and ("光晶体管" in sb or "phototransistor" in sb.lower())) or \
                         ("FET" in sb and ("光晶体管" in sa or "phototransistor" in sa.lower()))
            if same_geom or (same_stack and role_split) or (ratio > 0.9 and same_stack):
                issues.append("[device#%d] 与 %s 疑似同一物理器件（角色拆分或重复登记），应合并"
                              % (j + 1, a.get("器件编号")))
    # 2 性能归属
    ids = {str(r.get("器件编号")): r for r in dev_rows}
    has_geom = any(isinstance(r.get("沟道长度_μm"), (int, float)) for r in dev_rows)
    for i, r in enumerate(perf_rows, 1):
        code = str(r.get("性能编号") or "")
        dev = code.split("-")[0] if "-" in code else ""
        if dev and dev not in ids:
            issues.append("[perf#%d] 性能编号指向不存在的器件 %s" % (i, dev))
        elif dev and dev in ids:
            d = ids[dev]
            if has_geom and not isinstance(d.get("沟道长度_μm"), (int, float)):
                issues.append("[perf#%d] 性能挂在没有 L/W 的 %s 上，而另一器件有几何参数，归属可疑"
                              % (i, dev))
    return issues
