# -*- coding: utf-8 -*-
"""prep.py —— PDF 解析、文本清洗、证据切分、预算装包、页面与图表裁切。

对应前轮发现：
- F01：按段落/句子切分，不按 Introduction/Methods 这类节名切。
- F02：关键词表全部用英文原词（MoS2 / photoresponsivity / channel length …）。
- F03：证据按信息量排序装包，并给图注单独留预算，不让摘要头吃满。
- F06：先削平 ca. / Fig. / et al. 等缩写点，再分句。
- F11：每个证据片段带 "正文 p3 / Fig. 5C / SI Fig. S1" 出处标签。
"""

import os
import re
import hashlib
import pymupdf


ABBREV = ["ca.", "Fig.", "Figs.", "et al.", "vs.", "approx.", "Ref.", "Refs.",
          "Eq.", "Eqs.", "No.", "i.e.", "e.g.", "cf.", "Suppl."]

CAPTION_RE = re.compile(r"^(Figure|Fig|Table|Scheme)\s*(S)?\s*(\d+)\b", re.I)


def clean_text(s):
    """削平缩写点、连接断词、压空白。保留数字与单位。"""
    if not s:
        return ""
    s = s.replace("\ufb01", "fi").replace("\ufb02", "fl")
    s = s.replace("\u00ad", "")
    s = re.sub(r"-\s*\n\s*", "", s)          # 行末连字符断词
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)
    s = s.replace("\n", " ")                 # 单换行视为词间空格（修 channel\nwidth 失配）
    s = re.sub(r"[ \t]+", " ", s)
    for ab in ABBREV:                         # F06：缩写点削平（只削词首，避免破坏 acsnano.org / DOI）
        s = re.sub(r"(?<![A-Za-z0-9])" + re.escape(ab), ab.rstrip("."), s, flags=re.I)
    s = re.sub(r"[ ]{2,}", " ", s)
    return s.strip()


def _block_kind(text):
    t = text.strip()
    if CAPTION_RE.match(t):
        return "caption"
    if t.upper().startswith("ABSTRACT") or "ABSTRACT:" in t.upper()[:40]:
        return "abstract"
    return "text"


def _caption_label(text):
    m = CAPTION_RE.match(text.strip())
    if not m:
        return ""
    kind = "Fig" if m.group(1).lower().startswith("fig") else m.group(1).title()
    s = "S" if m.group(2) else ""
    return f"{kind}. {s}{m.group(3)}"


def load_documents(main_pdf, si_pdf=None):
    """返回 pages 列表；每页含 blocks（已过滤页眉页脚/水印）。"""
    pages = []
    docs = [("main", "正文", main_pdf)]
    if si_pdf:
        docs.append(("SI", "SI", si_pdf))
    for tag, label, path in docs:
        doc = pymupdf.open(path)
        for i, page in enumerate(doc):
            blocks = []
            h = page.rect.height
            for b in page.get_text("blocks"):
                x0, y0, x1, y1, txt = b[0], b[1], b[2], b[3], b[4]
                t = clean_text(txt)
                if not t:
                    continue
                if y0 < 45:
                    continue
                if y1 > h - 40:                    # 页脚：只保留首页刊头行（期刊/卷期/年份）
                    if i == 0 and re.search(r"VOL\.|www\.|ACS|Nature|Science", t):
                        blocks.append({"bbox": (x0, y0, x1, y1), "text": t,
                                       "kind": "journal", "caption": "刊头"})
                    continue
                if x0 > page.rect.width * 0.92:  # 竖排 water mark
                    continue
                if "cy7Dm3ZL" in t:
                    continue
                kind = _block_kind(t)
                cap = _caption_label(t) if kind == "caption" else ""
                blocks.append({"bbox": (x0, y0, x1, y1), "text": t,
                               "kind": kind, "caption": cap})
            pages.append({"doc": tag, "doc_label": label, "no": i + 1,
                          "width": page.rect.width, "height": h,
                          "blocks": blocks,
                          "_page": page})
    return pages


def _split_sentences(text):
    # 缩写点已削平，按句末标点 + 空格 + 大写/左括号切
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z(])", text)
    return [p.strip() for p in parts if p.strip()]


def _chunks(text, max_chars=520):
    sents = _split_sentences(text)
    out, cur = [], ""
    for s in sents:
        if len(cur) + len(s) + 1 <= max_chars:
            cur = (cur + " " + s).strip()
        else:
            if cur:
                out.append(cur)
            cur = s[:max_chars]
    if cur:
        out.append(cur)
    return out


def make_units(pages):
    """把每页 blocks 拆成句组单元；SI 与正文重复的段落去重（保留正文版）。"""
    units = []
    seen = {}
    for p in pages:
        for bi, b in enumerate(p["blocks"]):
            if b["kind"] == "caption":
                texts = [b["text"]]
            else:
                texts = _chunks(b["text"])
            for ci, t in enumerate(texts):
                key = hashlib.md5(re.sub(r"\W+", "", t.lower())[:60].encode()).hexdigest()
                if p["doc"] == "SI" and key in seen:
                    continue
                seen.setdefault(key, True)
                units.append({
                    "id": f"{p['doc']}-p{p['no']}-{bi}-{ci}",
                    "doc": p["doc"], "doc_label": p["doc_label"], "page": p["no"],
                    "kind": b["kind"], "caption": b["caption"],
                    "text": t, "block_index": bi,
                    "order": (0 if p["doc"] == "main" else 1, p["no"], bi, ci),
                })
    return units


def _label(u):
    base = f"{u['doc_label']} p{u['page']}"
    if u["kind"] == "caption" and u["caption"]:
        base += f" | {u['caption']}"
    elif u["kind"] == "abstract":
        base += " | ABSTRACT"
    return base


# ---------------- 关键词表（F02：英文原词） ----------------
KEYWORDS = {
    "doc": [
        (r"single[- ]layer\s+mos", 3),
        (r"phototransistors?", 2),
        (r"published online", 4),
        (r"doi", 2),
        (r"acs nano|acs nano|acsnano", 2),
        (r"vol\.|no\.\s*1|74.?80", 1),
        (r"received|accepted", 1),
        (r"nanyang", 3),
        (r"hzhang@|address correspondence", 4),
        (r"abstract", 3),
        (r"keywords", 1),
        (r"2012", 1),
    ],
    "device": [
        (r"mechanically[- ]exfoliated|scotch[- ]tape|cellophane", 4),
        (r"si/sio2|sio2", 3),
        (r"channel length|channel width", 5),
        (r"2\.1\s*μ?m|2\.6\s*μ?m", 4),
        (r"ti/au|3[- ]nm[- ]ti|50[- ]nm[- ]au|electron beam evaporation", 5),
        (r"back gate", 3),
        (r"afm|0\.8\s*nm", 4),
        (r"band gap|bandgap|1\.83\s*ev|1\.8\s*ev", 3),
        (r"phototransistor", 2),
        (r"three single[- ]layer|three .*phototransistors?", 3),
        (r"substrate", 2),
        (r"annealed|photolithography|lift[- ]off", 2),
        (r"thickness", 2),
        (r"mobility|on/off ratio", 1),
        (r"device", 1),
    ],
    "perf": [
        (r"photoresponsivity", 6),
        (r"ma/w", 5),
        (r"μw|µw|mw/cm", 4),
        (r"vg|gate voltage", 4),
        (r"vds|drain voltage", 4),
        (r"550\s*nm", 5),
        (r"wavelength", 3),
        (r"switching|rise|decay", 4),
        (r"50\s*ms|\bms\b", 3),
        (r"photocurrent", 3),
        (r"stability|20[- ]cycle", 2),
        (r"on/off ratio", 1),
        (r"eqe|external quantum", 2),
        (r"detectivity|d\*", 2),
    ],
}


def score_unit(u, stage):
    t = u["text"].lower()
    s = 0.0
    for pat, w in KEYWORDS.get(stage, []):
        if re.search(pat, t, re.I):
            s += w
    s += min(len(re.findall(r"\d+(?:\.\d+)?", t)), 8) * 0.35   # 数字密度
    if u["kind"] == "caption":
        s += 2.0
    if u["kind"] == "abstract":
        s += 3.0 if stage == "doc" else -3.0                  # F03：摘要头不抢后文预算
    if stage == "doc" and re.match(r"^\d{1,3}\.\s+[A-Z]", u["text"]):
        s -= 6.0                                              # 参考文献条目对文献表无价值
    if stage == "doc" and u["text"].strip().upper().startswith("REFERENCES"):
        s -= 4.0
    if u["doc"] == "SI":
        s -= 0.5
    return s


def select_header_units(units, max_chars=1200):
    """文献阶段的“刊头”单元：标题、作者、单位、通讯、收稿/上线日期。"""
    hdr = []
    used = 0
    for u in sorted(units, key=lambda x: x["order"]):
        if u["doc"] != "main" or u["page"] != 1:
            continue
        is_head = u["block_index"] in (2, 3, 4, 5) or u["kind"] == "journal" or re.search(
            r"address correspondence|published online|received for review|accepted",
            u["text"], re.I)
        if not is_head:
            continue
        cost = len(u["text"]) + 40
        if used + cost > max_chars:
            continue
        hdr.append(u)
        used += cost
    return hdr


def pack_evidence(units, stage, budget_chars, caption_chars=1200, order_mode="score",
                  header_units=None):
    """按信息量装包；图注单独留预算（F03）。返回 (evidence_text, stats)。"""
    for u in units:
        u["_score"] = score_unit(u, stage)
    ranked = sorted(units, key=lambda x: (-x["_score"], x["order"])) if order_mode == "score" \
        else sorted(units, key=lambda x: x["order"])

    picked, used, cap_used = [], 0, 0
    # 刊头优先（标题/作者/单位/通讯/DOI），不参与评分竞争
    for u in (header_units or []):
        cost = len(u["text"]) + 40
        if used + cost > budget_chars:
            continue
        picked.append(u); used += cost
    picked_ids = {id(u) for u in picked}
    if caption_chars > 0:
        for u in ranked:
            if u["kind"] != "caption" or u["_score"] < 2.0:
                continue
            cost = len(u["text"]) + 40
            if cap_used + cost > caption_chars:
                continue
            picked.append(u); cap_used += cost; used += cost
            picked_ids.add(id(u))
    for u in ranked:
        if id(u) in picked_ids:
            continue
        if u["kind"] == "caption":
            continue                          # 图注只从图注预算里取，不抢正文预算
        cost = len(u["text"]) + 40
        if used + cost > budget_chars:
            continue
        picked.append(u); used += cost; picked_ids.add(id(u))

    picked.sort(key=lambda x: x["order"])
    lines = []
    for u in picked:
        lines.append(f"[{_label(u)}] {u['text']}")
    stats = {
        "units_total": len(units), "units_selected": len(picked),
        "chars": sum(len(l) + 1 for l in lines), "budget": budget_chars,
        "captions_selected": sum(1 for u in picked if u["kind"] == "caption"),
        "caption_chars": sum(len(u["text"]) + 40 for u in picked if u["kind"] == "caption"),
        "header_units": len(header_units or []),
        "order_mode": order_mode,
        "top": [(round(u["_score"], 1), _label(u)) for u in sorted(picked, key=lambda x: -x["_score"])[:3]],
    }
    return "\n".join(lines), stats


def full_text(pages):
    out = []
    for p in pages:
        out.append(f"\n===== {p['doc_label']} PAGE {p['no']} =====\n")
        for b in p["blocks"]:
            out.append(b["text"])
    return "\n".join(out)


# ---------------- 渲染与图表裁切 ----------------
def render_page(page_dict, out_dir, dpi=180):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{page_dict['doc']}_p{page_dict['no']}.png")
    if not os.path.exists(path):
        pix = page_dict["_page"].get_pixmap(dpi=dpi)
        pix.save(path)
    return path


def figure_crops(pages, out_dir, dpi=180):
    """按图注块定位每张图的区域并裁切。返回 [{label,page,path,bbox}]。"""
    os.makedirs(out_dir, exist_ok=True)
    crops = []
    for p in pages:
        caps = [b for b in p["blocks"] if b["kind"] == "caption"]
        prev_bottom = 0
        for b in caps:
            label = b["caption"]
            y0 = max(0, prev_bottom + 2)
            y1 = max(y0 + 40, b["bbox"][1] - 2)
            if y1 - y0 < 60:                  # 退化时向上取 45% 页高
                y0 = max(0, b["bbox"][1] - p["height"] * 0.45)
            rect = pymupdf.Rect(35, y0, p["width"] - 35, y1)
            tag = re.sub(r"[^A-Za-z0-9]+", "", label) or "fig"
            path = os.path.join(out_dir, f"{p['doc']}_p{p['no']}_{tag}.png")
            if not os.path.exists(path):
                pix = p["_page"].get_pixmap(clip=rect, dpi=dpi)
                pix.save(path)
            crops.append({"label": label, "page": p["no"], "doc": p["doc"],
                          "doc_label": p["doc_label"], "path": path,
                          "bbox": [round(x, 1) for x in rect], "caption": b["text"]})
            prev_bottom = b["bbox"][3]
    return crops


def print_stats(stats):
    print("[EVIDENCE] units %d/%d, chars %d/%d, captions %d (%d chars), order=%s"
          % (stats["units_selected"], stats["units_total"], stats["chars"], stats["budget"],
             stats["captions_selected"], stats["caption_chars"], stats["order_mode"]))
    print("[EVIDENCE] top: " + "; ".join(f"{s} {lab}" for s, lab in stats["top"]))
