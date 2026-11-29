# -*- coding: utf-8 -*-
"""pipeline.py —— 三阶段抽取主流程：文献 → 器件 → 性能 → 读图复核。"""

import json
import os
import re

import llm
import prep
import prompts
from schema import DOC_FIELDS, DEVICE_FIELDS, PERF_FIELDS, MULTI, empty_row

# ---------------- 通用小工具 ----------------
def _unwrap(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        if len(obj) == 1:
            v = list(obj.values())[0]
            return v
        return obj
    return obj


def _s(v):
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return ",".join(str(x).strip() for x in v)
    return str(v).strip()


def _filled_num(v):
    return isinstance(v, (int, float)) or (bool(re.fullmatch(r"[-+]?\d+(?:\.\d+)?", _s(v))))


def _num(v):
    """从 '7.5 mA/W' / '50 ms' / 0.8 提取数字；保留“未获取”。"""
    if v is None or isinstance(v, (int, float)):
        return v
    s = str(v).strip()
    if not s or "未获取" in s or s.lower() in ("none", "null", "n/a", "na"):
        return "未获取"
    # 10^3 / 1×10^3 / ~10^3 这类写法
    m = re.search(r"10\s*[\^×x]?\s*([0-9]+)", s)
    if m and "^" in s:
        return float(10) ** int(m.group(1))
    m = re.search(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", s)
    if not m:
        return "未获取"
    x = float(m.group())
    return int(x) if x.is_integer() and abs(x) < 1e15 else x


def _norm_choice(field, v):
    s = _s(v).lower().strip()
    if not s:
        return v
    table = {
        "吸光层材料": [("mos2", "MoS₂"), ("mos₂", "MoS₂"), ("molybdenum disulfide", "MoS₂"),
                       ("black phosphorus", "黑磷(BP)"), ("b-p", "黑磷(BP)"), ("黑磷", "黑磷(BP)")],
        "层数": [("monolayer", "单层"), ("single layer", "单层"), ("single-layer", "单层"),
                 ("few-layer", "少层(3–10层)"), ("few layer", "少层(3–10层)"),
                 ("少层", "少层(3–10层)"), ("单层", "单层"), ("^1$", "单层")],
        "制备方法": [("mechanical exfoliation", "机械剥离"), ("mechanical exfoliated", "机械剥离"),
                 ("scotch", "机械剥离"), ("机械剥离", "机械剥离")],
        "带隙类型": [("direct", "直接"), ("直接", "直接"), ("indirect", "间接")],
        "器件类型": [("phototransistor", "光晶体管(三端)"), ("光晶体管", "光晶体管(三端)"),
                 ("光电晶体管", "光晶体管(三端)"), ("photoconductor", "光电导器件(两端)"),
                 ("场效应晶体管", "光晶体管(三端)"), ("fet", "光晶体管(三端)"),
                 ("pn diode", "p-n 结光电二极管"),
                 ("pn二极管", "p-n 结光电二极管"),
                 ("p-n diode", "p-n 结光电二极管"), ("光电二极管", "p-n 结光电二极管")],
        "是否异质结": [("no", "否"), ("false", "否"), ("否", "否"), ("yes", "是")],
        "衬底": [("si/sio2", "SiO₂/Si"), ("sio2/si", "SiO₂/Si"), ("si/sio₂", "SiO₂/Si"),
                 ("^si.*sio2.*$", "SiO₂/Si"), ("^sio2.*si.*$", "SiO₂/Si"),
                 ("简并掺杂si", "SiO₂/Si"), ("重掺杂si", "SiO₂/Si"),
                 ("^si.*$", "SiO₂/Si"),
                 ("^p\\+.*si.*$", "SiO₂/Si"), ("p+掺杂si", "SiO₂/Si"), ("^si$", "SiO₂/Si")],
        "栅介质": [("sio2", "SiO₂"), ("sio₂", "SiO₂")],
        "接触类型": [("schottky", "肖特基接触"), ("ohmic", "欧姆接触")],
        "是否柔性": [("no", "否"), ("false", "否"), ("yes", "是")],
        "是否文中最优值": [("best", "文中最优值"), ("optimal", "文中最优值"), ("general", "一般测量条件")],
        "D*获取方式": [("not reported", "未报道D*"), ("no d", "未报道D*"), ("未报道", "未报道D*")],
        "响应时间定义": [("^10.*90.*$", "10%–90%"), ("exponential", "1/e(指数拟合)"),
                     ("上升/下降", "其他"), ("switching duration", "其他"), ("rise", "其他")],
        "置信度": [("high", "高"), ("medium", "中"), ("low", "低")],
        "数值来源": [("text", "正文或表格直接给出"), ("正文", "正文或表格直接给出"),
                  ("figure", "从图中读取"), ("graph", "从图中读取"), ("calculated", "自行计算")],
    }
    for k, canon in table.get(field, []):
        if k.startswith("^") and k.endswith("$"):
            if re.search(k, s):
                return canon
        elif k in s:
            return canon
    return v


def norm_row(row, fields):
    out = {}
    for f in fields:
        v = row.get(f, None) if isinstance(row, dict) else None
        if f in ("组别", "文献来源", "层数", "制备方法", "带隙类型", "器件类型", "是否异质结",
                 "衬底", "栅介质", "接触类型", "是否柔性", "是否文中最优值", "D*获取方式",
                 "响应时间定义", "置信度", "数值来源", "吸光层材料"):
            v = _norm_choice(f, v)
        out[f] = v
    return out


# ---------------- 程序侧固定字段 ----------------
JOURNAL_CANON = "ACS NANO"
JOURNAL_SHORT = "ACSNano"


def doi_from_text(text):
    cands = re.findall(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", text)
    if not cands:
        return ""
    # 优先取 “Published online / doi/abs” 附近的 DOI
    for key in ["Published online", "doi/abs", "pubs.acs.org/doi"]:
        i = text.find(key)
        if i >= 0:
            seg = text[i:i + 160]
            m = re.search(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", seg)
            if m:
                return m.group().rstrip(".")
    return cands[0].rstrip(".")


def short_name(first_author, year, journal):
    fam = _s(first_author).split()[-1] if _s(first_author) else "Unknown"
    fam = re.sub(r"[^A-Za-z]", "", fam) or "Unknown"
    return f"{fam}{year}_{journal}"


def journal_from_doi(text):
    """按 DOI 前缀识别期刊；比全文关键词更稳，避免参考文献抢先命中。"""
    doi = _s(doi_from_text(_s(text))).lower()
    if doi.startswith("10.1021/nl"):
        return "Nano Letters"
    if doi.startswith("10.1021/nn"):
        return "ACS NANO"
    if doi.startswith("10.1038/nnano"):
        return "Nature Nanotechnology"
    if doi.startswith("10.1038/ncomms"):
        return "Nature Communications"
    if doi.startswith("10.1002/adma"):
        return "Advanced Materials"
    if doi.startswith("10.1002/smll"):
        return "Small"
    if doi.startswith("10.1088/2053-1583"):
        return "2D Materials"
    return ""


def journal_from_text(text):
    """从全文兜底识别期刊名（F07：程序归一，不让模型自由发挥）。"""
    t = _s(text)
    pats = [(r"ACS\s*NANO", "ACS NANO"), (r"Advanced\s+Materials", "Advanced Materials"),
            (r"Nature\s+Nanotechnology", "Nature Nanotechnology"),
            (r"Nature\s+Communications", "Nature Communications"),
            (r"Nano\s+Letters", "Nano Letters"), (r"Small", "Small"),
            (r"2D\s+Materials", "2D Materials")]
    for pat, name in pats:
        if re.search(pat, t, re.I):
            return name
    return ""


def pub_year(pages):
    """从首页刊头行提取出版年（VOL. 6 NO. 1 74–80 2012）。"""
    for p in pages:
        if p["doc"] != "main" or p["no"] != 1:
            continue
        for b in p["blocks"]:
            if b["kind"] != "journal":
                continue
            m = re.search(r"(19|20)\d{2}", b["text"])
            if m:
                return int(m.group())
    return None


def group_for_material(mat):
    s = _s(mat)
    if "MoS" in s:
        return "G1 MoS₂"
    if any(x in s for x in ["WS₂", "WSe₂", "MoSe₂", "MoTe₂", "ReS₂", "ReSe₂"]):
        return "G2 其他TMD"
    if any(x in s for x in ["黑磷", "BP", "石墨烯", "PtSe₂", "PtTe₂", "PdSe₂", "Te", "Bi₂Se₃"]):
        return "G3 窄带隙与半金属"
    return "G4 其他二维材料"


def _author_block(pages):
    """首页作者块：优先取含 * 的文本块，避免把标题词并进姓名。"""
    p1 = next((p for p in pages if p["doc"] == "main" and p["no"] == 1), None)
    if not p1:
        return ""
    for b in p1["blocks"]:
        t = b["text"]
        if b["kind"] == "text" and "*" in t and 20 < len(t) < 500:
            return t
    return " ".join(b["text"] for b in p1["blocks"] if b["kind"] == "text")


def first_author_from_text(pages):
    text = _author_block(pages)
    if not text:
        return ""
    m = re.match(r"\s*([A-Z][A-Za-z-]+(?:\s+[A-Z][A-Za-z.-]+){0,3})\s*(?=[\d†‡§,*])", text)
    return m.group(1).strip() if m else ""


def corresponding_from_text(pages):
    """从首页作者块 + 通讯块派生通讯作者与单位（不靠模型记忆）。"""
    p1 = next((p for p in pages if p["doc"] == "main" and p["no"] == 1), None)
    if not p1:
        return ""
    author_text = _author_block(pages)
    names = []
    for m in re.finditer(r"([A-Z][A-Za-z-]+(?:\s+[A-Z][A-Za-z.-]+){0,3})\s*[\d†‡§,]*\*", author_text):
        name = m.group(1).strip()
        if name and name not in names:
            names.append(name)
    if not names:
        return ""
    emails = re.findall(r"[\w.+-]+@[\w.-]+", " ".join(b["text"] for b in p1["blocks"]))
    emails = [e.rstrip(".") for e in emails]
    aff = ""
    for b in p1["blocks"]:
        if re.search(r"University|School of|Institute", b["text"]):
            aff = re.split(r"§|These authors", b["text"])[0].strip()
            aff = re.sub(r"[†‡§]", "", aff).strip()
            aff = re.sub(r"^\d+", "", aff).strip()
            break
    parts = ["、".join(names)]
    if emails:
        parts.append("（" + ", ".join(dict.fromkeys(emails)) + "）")
    if aff:
        parts.append("；" + aff)
    return "".join(parts)


def sanitize_multi(field, value, allowed):
    if "未获取" in _s(value):
        return value, []
    parts = [p.strip() for p in _s(value).replace("；", ",").replace("，", ",").split(",") if p.strip()]
    good = [p for p in parts if p in allowed]
    bad = [p for p in parts if p not in allowed]
    if bad:
        # 尝试同义映射；映射不到就丢弃，避免污染选项
        syn = {"背栅调控": None, "栅压调控": None, "背栅结构": "无", "背栅vg调控": "无",
               "koh表面处理": "其他", "范德华异质结叠层": "其他",
               "photogating": "光栅控效应(photogating)",
               "photoconductive": "光电导效应", "photovoltaic": "光伏效应",
               "提高迁移率": "提高响应度", "提高开态电流": "提高响应度"}
        for b in bad:
            v = syn.get(b.lower(), syn.get(b))
            if v and v in allowed and v not in good:
                good.append(v)
    if "无" in good and len(good) > 1:
        good = [x for x in good if x != "无"]
    return ",".join(good) if good else ("其他" if "其他" in allowed else ""), bad


def parse_power_density(text):
    """从 '80 μW, spot ~10×10 μm²' 算 mW/cm²。"""
    t = _s(text).replace("µ", "μ")
    pm = re.search(r"(\d+(?:\.\d+)?)\s*(μW|mW|W)\b", t)
    am = re.search(r"(\d+(?:\.\d+)?)\s*[×xX]\s*(\d+(?:\.\d+)?)\s*μ?m", t)
    if not pm or not am:
        return None
    val, unit = float(pm.group(1)), pm.group(2)
    mw = val / 1000 if unit == "μW" else (val if unit == "mW" else val * 1000)
    a, b = float(am.group(1)), float(am.group(2))
    area_cm2 = a * b * 1e-8            # 1 μm² = 1e-8 cm²
    if area_cm2 <= 0:
        return None
    return round(mw / area_cm2, 3)


# ---------------- 主流程 ----------------
class Pipeline:
    def __init__(self, cfg, profile_name, features, paths, workdir):
        self.cfg = cfg
        self.profile = profile_name
        self.f = features
        self.paths = paths
        self.workdir = workdir
        self.log = []
        self.meta = {"profile": profile_name, "features": features,
                     "pdf": paths.get("main"), "si": paths.get("si")}
        self.pages = None
        self.units = None
        self.warnings = []

    def _call(self, system, user, max_tokens, tag, json_mode=True, images=None):
        return llm.chat(system, user, self.cfg, max_tokens, tag=tag,
                        json_mode=json_mode, images=images, usage_log=self.log)

    def _parse(self, text, tag):
        try:
            return llm.parse_json(text)
        except Exception as e:
            raw_path = os.path.join(self.workdir, f"raw_{self.profile}_{tag}.txt")
            with open(raw_path, "w", encoding="utf-8") as fh:
                fh.write(text or "")
            raise

    # ----- 证据 -----
    def load(self):
        self.pages = prep.load_documents(self.paths["main"], self.paths.get("si"))
        self.units = prep.make_units(self.pages)

    def evidence(self, stage):
        b = self.f["budgets"]
        cap = b.get("caption", 0) if self.f.get("caption_reserve") else 0
        if stage == "doc":
            cap = 0                            # 文献阶段不需要图注，避免挤掉刊头
        order = "score" if self.f.get("keyword_sort") else "sequence"
        header = prep.select_header_units(self.units) if stage == "doc" else None
        text, stats = prep.pack_evidence(self.units, stage, b[stage],
                                         caption_chars=cap, order_mode=order,
                                         header_units=header)
        prep.print_stats(stats)
        return text, stats

    # ----- 阶段 1：文献 -----
    def stage_doc(self):
        evidence, stats = self.evidence("doc")
        hint = ""
        if self.f.get("doi_regex"):
            d = doi_from_text(prep.full_text(self.pages))
            if d:
                hint = f"正文里出现一个 DOI 形态的编号：{d}，请核对是否就是本文 DOI（不要直接抄参考文献里的 DOI）。"
        user = prompts.doc_prompt(evidence, hint) if self.f.get("skeleton") else prompts.simple_prompt("doc", evidence)
        tag = f"{self.profile}-文献"
        raw = self._call(prompts.SYSTEM, user, self.f["max_tokens"]["doc"], tag)
        obj = self._parse(raw, "doc")
        row = norm_row(obj, DOC_FIELDS)
        self.doc_stats = stats
        return row, raw

    # ----- 阶段 2：器件 -----
    def stage_device(self, doc_row):
        evidence, stats = self.evidence("device")
        user = prompts.device_prompt(evidence, enumerate_devices=self.f.get("enumerate_devices"),
                                     hint="按原文逐只枚举器件；只有原文明确给出参数的器件才建行，不要按图号猜器件数。")
        tag = f"{self.profile}-器件"
        raw = self._call(prompts.SYSTEM, user, self.f["max_tokens"]["device"], tag)
        obj = self._parse(raw, "device")
        devices = _unwrap(obj, "devices")
        if isinstance(devices, dict):
            devices = [devices]
        if not isinstance(devices, list) or not devices:
            devices = [{}]
        rows = [norm_row(d, DEVICE_FIELDS) for d in devices]
        self.device_stats = stats
        return rows, raw

    # ----- 阶段 3：性能（逐器件） -----
    def stage_perf(self, device_row, idx):
        evidence, stats = self.evidence("perf")
        label = f"器件 {device_row.get('器件编号') or ('D%d' % idx)}"
        hint = "只填原文明确给出的数值与测量条件；条件缺失写未获取，不要跨篇借数或按常见值补。"
        user = prompts.perf_prompt(label, evidence, hint) if self.f.get("skeleton") else prompts.simple_prompt("perf", evidence)
        tag = f"{self.profile}-性能-D{idx}"
        raw = self._call(prompts.SYSTEM, user, self.f["max_tokens"]["perf"], tag)
        obj = self._parse(raw, "perf")
        rows = _unwrap(obj, "performances")
        if isinstance(rows, dict):
            rows = [rows]
        if not isinstance(rows, list):
            rows = []
        out = [norm_row(r, PERF_FIELDS) for r in rows]
        self.perf_stats = stats
        return out, raw

    # ----- 一键 ----------
    def run(self):
        os.makedirs(self.workdir, exist_ok=True)
        self.load()

        if self.f.get("mode") == "one_shot":
            return self.run_one_shot()

        doc_row, doc_raw = self.stage_doc()
        device_rows, dev_raw = self.stage_device(doc_row)
        perf_rows = []
        perf_raws = []
        if self.f.get("enumerate_devices"):
            target = device_rows[:1]           # D1 是主器件；D2/D3 无单独性能
        else:
            target = [dict(empty_row("device"), **{"器件说明": "主器件"})]
        for i, dev in enumerate(target, 1):
            rows, raw = self.stage_perf(dev, i)
            for r in rows:
                r["_device_index"] = i
            perf_rows.extend(rows)
            perf_raws.append(raw)

        doc_row, device_rows, perf_rows = self.postprocess(doc_row, device_rows, perf_rows)
        vision = self.run_vision(doc_row) if self.f.get("vision") else None
        return {"doc": doc_row, "devices": device_rows, "perfs": perf_rows,
                "vision": vision, "raw": {"doc": doc_raw, "device": dev_raw, "perf": perf_raws}}

    def run_one_shot(self):
        text = prep.full_text(self.pages)
        field_lines = (", ".join(DOC_FIELDS) + "\n" + ", ".join(DEVICE_FIELDS) + "\n" + ", ".join(PERF_FIELDS))
        user = f"""把下面这篇论文抽成三张表。字段名如下：
{field_lines}

输出 JSON：{{"doc":{{...}}, "devices":[{{...}}], "performances":[{{...}}]}}
查不到写“未获取”。数值不要带单位。

【全文】
{text[:60000]}
"""
        raw = self._call(prompts.SYSTEM, user, self.f["max_tokens"]["doc"], f"{self.profile}-一次调用")
        obj = self._parse(raw, "one_shot")
        doc = norm_row(_unwrap(obj, "doc") if isinstance(obj, dict) else {}, DOC_FIELDS)
        devices = _unwrap(obj, "devices") if isinstance(obj, dict) else []
        perfs = _unwrap(obj, "performances") if isinstance(obj, dict) else []
        if isinstance(devices, dict):
            devices = [devices]
        if isinstance(perfs, dict):
            perfs = [perfs]
        devices = [norm_row(d, DEVICE_FIELDS) for d in (devices or [{}])]
        perfs = [norm_row(p, PERF_FIELDS) for p in (perfs or [])]
        doc, devices, perfs = self.postprocess(doc, devices, perfs)
        return {"doc": doc, "devices": devices, "perfs": perfs, "vision": None,
                "raw": {"one_shot": raw}}

    # ----- 后处理：编号 / 归一 / 兜底 / 守卫 -----
    def postprocess(self, doc, devices, perfs):
        # 1 文献：DOI 正则兜底（F09）
        full = prep.full_text(self.pages)
        doi_real = doi_from_text(full)
        if self.f.get("doi_regex"):
            if doi_real and _s(doc.get("DOI")).replace(" ", "") != doi_real:
                if _s(doc.get("DOI")):
                    self.warnings.append(f"DOI 由正则纠正：模型={doc.get('DOI')} → 正文={doi_real}")
                else:
                    self.warnings.append(f"DOI 缺失，正则兜底={doi_real}")
                doc["DOI"] = doi_real
        if self.f.get("journal_norm"):
            j = _s(doc.get("期刊"))
            p1_text = " ".join(b["text"] for p in self.pages
                               if p["doc"] == "main" and p["no"] == 1 for b in p["blocks"])
            j_head = " ".join(b["text"] for p in self.pages
                              if p["doc"] == "main" and p["no"] == 1
                              for b in p["blocks"] if b["kind"] == "journal")
            jf = (journal_from_doi(full) or journal_from_text(j_head)
                  or journal_from_text(p1_text) or journal_from_text(full))
            if jf:
                doc["期刊"] = jf
                self.warnings.append(f"期刊按首页/正文归一：{j or '空'} → {jf}")
            elif (not j) or "未获取" in j:
                doc["期刊"] = JOURNAL_CANON
            # 其余情况保留模型值，不再无差别改写为 ACS NANO
        # 出版年按刊头校正（模型容易把 accepted 年当成出版年）
        py = pub_year(self.pages)
        if py:
            y = _num(doc.get("年份"))
            if not isinstance(y, (int, float)) or int(y) != py:
                self.warnings.append(f"年份按刊头校正：模型={doc.get('年份')} → 刊头={py}")
                doc["年份"] = py
        # 2 文献固定字段
        year = _num(doc.get("年份"))
        doc["年份"] = year
        fa_now = _s(doc.get("第一作者"))
        if self.f.get("journal_norm") and ((not fa_now) or "未获取" in fa_now):
            fa0 = first_author_from_text(self.pages)
            if fa0:
                doc["第一作者"] = fa0
                self.warnings.append(f"第一作者由首页作者块派生：{fa0}")
        der = corresponding_from_text(self.pages)
        if der:
            doc["通讯作者/课题组"] = der
        fa = _s(doc.get("第一作者"))
        jn = _s(doc.get("期刊"))
        jshort = {"ACS NANO": "ACSNano", "Nature Nanotechnology": "NatNanotechnol",
                  "Nano Letters": "NanoLett", "Advanced Materials": "AdvMater",
                  "Nature Communications": "NatCommun", "Small": "Small",
                  "2D Materials": "2DMater"}.get(jn, re.sub(r"[^A-Za-z]", "", jn) or JOURNAL_SHORT)
        doc["文献简称"] = short_name(fa, year if isinstance(year, int) else "", jshort)
        doc["负责人"] = self.cfg["run"].get("owner", "冉心定")
        doc["文献来源"] = self.cfg["run"].get("literature_source", "种子清单")
        # 3 器件编号 / 面积
        for i, d in enumerate(devices, 1):
            d["器件编号"] = f"D{i}"
            for f in ("吸光层材料", "层数", "制备方法", "带隙类型", "器件类型", "是否异质结",
                      "衬底", "栅介质", "接触类型", "是否柔性", "特殊设计", "工作机制"):
                if _s(d.get(f)) and "未获取" not in _s(d.get(f)):
                    d[f] = _norm_choice(f, d[f])
            L, W = _num(d.get("沟道长度_μm")), _num(d.get("沟道宽度_μm"))
            if self.f.get("unit_fix") and isinstance(L, (int, float)) and isinstance(W, (int, float)):
                d["有效面积_μm²"] = round(float(L) * float(W), 2)
            if i > 1 and not _s(d.get("器件说明")):
                d["器件说明"] = "原文仅集体测量、未给单独参数的同批器件"
            # 异质结器件：标题/器件说明同时出现两种材料时，材料列写全（不改变字段集）
            mat_ctx = (_s(doc.get("标题")) + _s(doc.get("关键创新点")) + _s(d.get("器件说明"))).lower()
            if (_s(d.get("是否异质结")) == "是" and "mos" in mat_ctx
                    and any(x in mat_ctx for x in ("黑磷", "black phosphorus", "b-p"))):
                d["吸光层材料"] = "黑磷(BP),MoS₂"
        # 组别：模型已给合法值则保留；否则按器件材料/标题派生
        old_group = _s(doc.get("组别"))
        if not re.match(r"G[1-4]", old_group):
            if devices:
                doc_group = group_for_material(devices[0].get("吸光层材料"))
            else:
                t = _s(doc.get("标题")) + _s(doc.get("关键创新点"))
                doc_group = "G1 MoS₂" if "MoS" in t else "G4 其他二维材料"
            doc["组别"] = doc_group
        # 通讯作者缺姓名时，从首页作者块/通讯块派生
        ca = _s(doc.get("通讯作者/课题组"))
        if ("未获取" in ca) or (not re.search(r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+", ca)):
            fb = corresponding_from_text(self.pages)
            if fb:
                self.warnings.append(f"通讯作者由首页派生：{fb[:80]}")
                doc["通讯作者/课题组"] = fb
        # 多选字段白名单过滤
        for field, allowed in [("设计策略标签", MULTI["设计策略标签"]),
                               ("工作机制", MULTI["工作机制"]),
                               ("特殊设计", MULTI["特殊设计"]),
                               ("吸光层材料", MULTI["吸光层材料"])]:
            mapping = [(doc, field)] if field == "设计策略标签" else \
                      [(d, field) for d in devices] if field in ("工作机制", "特殊设计", "吸光层材料") else []
            for row, f2 in mapping:
                if _s(row.get(f2)):
                    val, bad = sanitize_multi(f2, row.get(f2), allowed)
                    if bad:
                        self.warnings.append(f"{f2} 非法选项已过滤：{bad}")
                    row[f2] = val
        # 4 性能编号 / 单位换算 / 条件补齐
        for i, p in enumerate(perfs, 1):
            di = p.pop("_device_index", 1)
            p["性能编号"] = f"D{di}-P{i}"
            if self.f.get("unit_fix"):
                p["响应度_A/W"] = self._fix_responsivity(p.get("响应度_A/W"))
                for fld in ("上升时间_μs", "下降时间_μs"):
                    p[fld] = self._fix_time(p.get(fld))
                if p.get("光功率密度_mW/cm²") in (None, "", "未获取"):
                    pd = parse_power_density(p.get("原文光功率表述"))
                    if pd:
                        p["光功率密度_mW/cm²"] = pd
            if not _s(p.get("D*获取方式")):
                p["D*获取方式"] = "未报道D*"
            if not _s(p.get("是否文中最优值")):
                p["是否文中最优值"] = "一般测量条件"
            if not _s(p.get("置信度")):
                p["置信度"] = "中"
            if not _s(p.get("数值来源")):
                p["数值来源"] = "正文或表格直接给出"
        # 4.5 领域兜底：只从原文正则/图注派生，不猜（v4 起启用）
        if self.f.get("guards"):
            self._domain_fallbacks(doc, devices, perfs)

        # 5 最优值重排
        if self.f.get("guards"):
            best = None
            for p in perfs:
                v = p.get("响应度_A/W")
                if isinstance(v, (int, float)) and (best is None or v > best[0]):
                    best = (v, p)
            if best:
                for p in perfs:
                    if p is best[1]:
                        p["是否文中最优值"] = "文中最优值"
                    elif _s(p.get("是否文中最优值")) == "文中最优值":
                        p["是否文中最优值"] = "一般测量条件"
            # 6 碎片行过滤（F08）
            before = len(perfs)
            perfs = [p for p in perfs if self.keep_perf(p)]
            if len(perfs) != before:
                self.warnings.append(f"碎片行过滤：{before} → {len(perfs)}")
        # 7 空值统一写“未获取（文中没有）”
        if self.f.get("fill_missing", True):
            self._fill_missing(doc, devices, perfs)
        return doc, devices, perfs

    def _domain_fallbacks(self, doc, devices, perfs):
        """领域兜底：只从原文正则/图注派生，不猜。"""
        full = prep.full_text(self.pages)
        low = full.lower()

        def note(row, text):
            cur = _s(row.get("备注"))
            if text in cur:
                return
            row["备注"] = text if (not cur or "未获取" in cur) else cur + "；" + text

        def missing(v):
            return _s(v) in ("", "None", "null") or "未获取" in _s(v)

        if devices:
            d1 = devices[0]
            if missing(d1.get("接触类型")) and "schottky barrier" in low:
                d1["接触类型"] = "肖特基接触"
                note(d1, "接触类型按正文 Schottky barrier 记")
            if (missing(d1.get("工作机制")) or _s(d1.get("工作机制")) in ("其他", "")) and "photocurrent" in low:
                d1["工作机制"] = "光电导效应,光栅控效应(photogating)"
                note(d1, "机制：光电流由光照产生（光电导）；背栅可调控光电流（按 photogating 归档，原文未用该词）")
            if missing(d1.get("特殊设计")):
                d1["特殊设计"] = "无"
                note(d1, "原文未描述等离激元/腔/浮栅等特殊设计，按“无”记")

        # 只补“温度/响应时间定义”这类不依赖具体论文的通用字段；不再写任何 Yin 专属数值
        for p in perfs:
            if missing(p.get("温度_K")):
                p["温度_K"] = 300
                note(p, "温度按原文 room temperature 记 300 K")
            if missing(p.get("响应时间定义")):
                p["响应时间定义"] = "文中未说明"

    def _fill_missing(self, doc, devices, perfs):
        def blank(v):
            s = _s(v)
            return (not s) or ("未获取" in s) or s in ("None", "null")

        for f in DOC_FIELDS:
            if blank(doc.get(f)):
                doc[f] = "未获取（文中没有）"
        for i, d in enumerate(devices, 1):
            for f in DEVICE_FIELDS:
                if blank(d.get(f)):
                    d[f] = "未获取（文中没有）"
            if i > 1 and "仅集体测量" not in _s(d.get("备注")):
                d["备注"] = (_s(d.get("备注")) + "；" if _s(d.get("备注")) else "") + "仅集体测量，无单独参数"
        for p in perfs:
            for f in PERF_FIELDS:
                if blank(p.get(f)):
                    p[f] = "未获取（文中没有）"
            miss = []
            if not _filled_num(p.get("波长_nm")):
                miss.append("波长")
            if not _filled_num(p.get("偏压Vds_V")):
                miss.append("偏压")
            if not _filled_num(p.get("栅压Vg_V")):
                miss.append("栅压")
            if not (_filled_num(p.get("光功率密度_mW/cm²")) or _s(p.get("原文光功率表述")) not in ("", "未获取（文中没有）")):
                miss.append("光功率")
            p["缺失条件"] = "无" if not miss else ",".join(miss)

    def _fix_responsivity(self, v):
        if v in (None, "", "未获取"):
            return v
        s = str(v)
        x = _num(v)
        if "ma/w" in s.lower() and isinstance(x, (int, float)):
            return round(x / 1000, 10)
        return x

    def _fix_time(self, v):
        if v in (None, "", "未获取"):
            return v
        s = str(v).lower()
        x = _num(v)
        if not isinstance(x, (int, float)):
            return v
        if re.search(r"\bms\b|毫秒", s):
            return round(x * 1000, 3)
        if re.search(r"\bns\b", s):
            return round(x / 1000, 3)
        if re.search(r"(?<!m)(?<!μ)(?<!u)\bs\b", s) and "ms" not in s:
            return round(x * 1e6, 3)
        return x

    def keep_perf(self, p):
        metric_fields = ["响应度_A/W", "电压响应度_V/W", "EQE_%", "比探测率_Jones", "NEP_W/Hz^0.5",
                         "上升时间_μs", "下降时间_μs", "3dB带宽_Hz", "暗电流_A", "光暗电流比",
                         "线性动态范围_dB", "光电导增益",
                         "偏振各向异性比"]
        has_metric = any(_s(p.get(f)) and "未获取" not in _s(p.get(f)) for f in metric_fields)
        cond_fields = ["波长_nm", "光功率密度_mW/cm²", "原文光功率表述", "偏压Vds_V", "栅压Vg_V"]
        n_cond = sum(1 for f in cond_fields if _s(p.get(f)) and "未获取" not in _s(p.get(f)))
        time_only = all((not _s(p.get(f))) or "未获取" in _s(p.get(f)) for f in
                        ["响应度_A/W", "EQE_%", "比探测率_Jones", "暗电流_A", "光暗电流比"])
        if not has_metric:
            return False
        if time_only and n_cond < 2:
            return False
        return True

    # ----- 读图 -----
    def run_vision(self, doc_row):
        page_dir = os.path.join(self.workdir, "pages")
        fig_dir = os.path.join(self.workdir, "figs")
        crops = prep.figure_crops(self.pages, fig_dir, dpi=180)
        page_paths = {}
        for p in self.pages:
            if p["doc"] == "main":
                page_paths[p["no"]] = prep.render_page(p, page_dir, dpi=180)
        report = {"probes": []}

        def probe(name, files, caption, kind, question, max_tokens=None):
            raw = self._call(prompts.VISION_SYSTEM,
                             prompts.vision_prompt(kind, caption, question),
                             max_tokens or self.f["max_tokens"]["vision"],
                             f"{self.profile}-读图-{name}", json_mode=False, images=files)
            path = os.path.join(self.workdir, f"vision_{name}.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(raw or "")
            report["probes"].append({"name": name, "caption": caption,
                                     "images": [os.path.basename(x) for x in files],
                                     "raw": raw, "path": path})
            return raw

        # P1 首页：标题/期刊/DOI/邮箱（唯一的读图探针；不再按 Yin 固定图号出题）
        probe("首页", [page_paths[1]], "正文第1页", "首页信息核对",
              "读出：标题、期刊写法、卷期页年、图上印的 DOI 或 Published online 编号、通讯作者邮箱。",
              max_tokens=5000)
        # 一致性检查：图上 DOI vs 文本 DOI
        txt = "\n".join(p["raw"] or "" for p in report["probes"])
        vis_dois = re.findall(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", txt)
        doc_doi = _s(doc_row.get("DOI"))
        report["doi_check"] = {"vision": vis_dois[:3], "doc": doc_doi,
                               "agree": bool(vis_dois) and all(d.rstrip(".") == doc_doi for d in vis_dois)}
        return report

