# -*- coding: utf-8 -*-
"""pack.py —— 证据包组装：页级文本 + 图注清单 + 覆盖面清单

对应前轮发现：
  F01 图表页占比 47%-53%，caption 是数值与条件的第一落点
      -> extract_captions() 把图注单独抽出，并在每个包里置顶【图注清单】
  F04 10 个标准答案全部落在文本层
      -> 文本包必须整段送入，不做"只送候选段"的裁剪
  F09 只信实际解析结果
      -> 包内容全部来自 prep.py 的实际解析输出，不读任何元数据
"""
import json
import os
import re


def load_pages(workdir, prefix):
    """返回 {页码:int -> 文本:str}"""
    pages = {}
    for fn in sorted(os.listdir(workdir)):
        m = re.match(r"text_p(\d+)\.txt$", fn)
        if not m:
            continue
        with open(os.path.join(workdir, fn), encoding="utf-8") as f:
            pages[int(m.group(1))] = sanitize(f.read())
    return pages


CAP_RE = re.compile(r"(?m)^[ \t]*(?:Figure|Fig\.?)[ \t]*(S?\d+)[ \t]*[\.\|:]")

# PyMuPDF 把特殊字形映射成控制字符：\x01 = 负号/连字符，\x03 = 乘号。
# 不清洗会导致 "10 \x03 10 μm2" 这类光斑面积、单位换算全部匹配失败。
CTRL_MAP = {"\x01": "-", "\x03": "×", "\x02": "~", "\x04": "°"}


def sanitize(s):
    for k, v in CTRL_MAP.items():
        s = s.replace(k, v)
    return s


def extract_captions(pages, max_chars=900):
    """抽取图注：从 'Figure N.' 起，到下一个 'Figure' 或 max_chars 为止。"""
    caps = []
    for pno in sorted(pages):
        text = pages[pno]
        for m in CAP_RE.finditer(text):
            start = m.start()
            nxt = CAP_RE.search(text, m.end())
            end = nxt.start() if nxt else min(len(text), start + max_chars)
            body = re.sub(r"\s+", " ", text[start:end]).strip()
            # 去掉页脚/ARTICLE 等噪声
            body = re.split(r"ARTICLE|cy7Dm3ZL", body)[0].strip()
            if len(body) > 40:
                caps.append({"label": "Figure %s" % m.group(1), "page": pno, "text": body})
    # 去重（同一图注可能在正文与图注页重复出现）
    seen, out = set(), []
    for c in caps:
        key = (c["label"], c["text"][:80])
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def format_pack(pages, page_list, caps=None, header=""):
    """把指定页拼成带页码锚点的文本。"""
    parts = []
    if header:
        parts.append(header.strip())
    if caps:
        parts.append("【图注清单】（先读图注：数值与测量条件的第一落点）")
        for c in caps:
            parts.append("- [%s @p%d] %s" % (c["label"], c["page"], c["text"]))
    for pno in page_list:
        if pno not in pages:
            continue
        parts.append("\n===== 正文 p%d =====" % pno)
        parts.append(pages[pno].strip())
    return "\n".join(parts)


def coverage_manifest(main_pages, si_pages, packs):
    """记录每页被哪个包覆盖，以及未覆盖页的理由（对应手册 13.1 召回优先）。"""
    covered = {}
    for name, pages_list in packs.items():
        for p in pages_list:
            covered.setdefault(("main", p), []).append(name)
    for name, pages_list in packs.items():
        for p in pages_list:
            covered.setdefault(("si", p), []).append(name)
    rows = []
    for src, pages in (("main", main_pages), ("si", si_pages)):
        for p in sorted(pages):
            rows.append({"pdf": src, "page": p, "packs": covered.get((src, p), [])})
    return rows


def save_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
