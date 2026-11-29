# -*- coding: utf-8 -*-
"""extract_text.py —— 把论文正文 + SI 抽成纯文本，剥掉参考文献，落盘为 materials/<key>/paper.txt

用法：python extract_text.py
输出：sections.json 记录每篇的字符数与来源页数，便于核对
"""

import os as _os
import sys as _sys


def _find_root(start):
    """向上查找带 .projectroot 标记的项目根，使脚本放在任意子目录都能找到数据目录"""
    _d = _os.path.abspath(start)
    while True:
        if _os.path.isfile(_os.path.join(_d, ".projectroot")):
            return _d
        _up = _os.path.dirname(_d)
        if _up == _d:
            raise RuntimeError("未找到项目根：请在项目根目录放置 .projectroot 标记文件")
        _d = _up


BASE = _find_root(_os.path.dirname(_os.path.abspath(__file__)))
# 共用模块都在 BASE/代码 下，加入 sys.path 后 `import llm` 等在任何子目录都能用
_sys.path.insert(0, _os.path.join(BASE, "代码"))

import json
import os
import re
import sys

import fitz  # pymupdf

# BASE 已在文件头由 _find_root() 定义
LIB = r"D:\科研\05_原始论文库"
MAT = os.path.join(BASE, "材料")

PAPERS = {
    "L13": ("2013_LopezSanchez_NatNano", None),
    "B14": ("2014_Buscema_NanoLett", "补充材料_SI.pdf"),
    "D14": ("2014_Deng_ACSNano", "补充材料_SI.pdf"),
    "Z13": ("02_2013_Zhang_AdvMater", "补充材料_SI.pdf"),
    "C12": ("03_2012_Choi_AdvMater", "补充材料_SI.pdf"),
    "W15": ("04_2015_Wang_AFM", "补充材料_SI.pdf"),
    "C22": ("05_2022_Chen_SciChinaMater", "补充材料_SI.pdf"),
    "K15": ("06_2015_Kufer_NanoLett", "补充材料_SI.pdf"),
}

REF_PAT = re.compile(
    r"\n\s*(REFERENCES|References|Bibliography|BIBLIOGRAPHY|参考文献)\s*\n"
)


def pdf_text(path):
    doc = fitz.open(path)
    pages = [p.get_text("text") for p in doc]
    doc.close()
    return pages


def strip_refs(text):
    """从最后一个 References 标题处截断；找不到就保留前 72%"""
    hits = [m.start() for m in REF_PAT.finditer(text)]
    if hits:
        return text[: hits[-1]], True
    return text[: int(len(text) * 0.72)], False


def main():
    os.makedirs(MAT, exist_ok=True)
    meta = {}
    for key, (folder, si_name) in PAPERS.items():
        main_pdf = os.path.join(LIB, folder, "论文_正式版.pdf")
        if not os.path.exists(main_pdf):
            print(f"[SKIP] {key}: 缺主文 {main_pdf}")
            continue
        pages = pdf_text(main_pdf)
        body = "\n".join(pages)
        body, cut = strip_refs(body)

        si_text = ""
        si_pages = 0
        if si_name:
            si_path = os.path.join(LIB, folder, si_name)
            if os.path.exists(si_path):
                si_pages_txt = pdf_text(si_path)
                si_pages = len(si_pages_txt)
                si_text = "\n".join(si_pages_txt)

        out_dir = os.path.join(MAT, key)
        os.makedirs(out_dir, exist_ok=True)
        full = (
            "# 正文（已剥离参考文献）\n\n" + body
            + ("\n\n# 补充材料（SI）\n\n" + si_text if si_text else "")
        )
        with open(os.path.join(out_dir, "paper.txt"), "w", encoding="utf-8") as f:
            f.write(full)

        meta[key] = {
            "folder": folder,
            "main_pages": len(pages),
            "refs_cut": cut,
            "body_chars": len(body),
            "si_pages": si_pages,
            "si_chars": len(si_text),
            "total_chars": len(full),
            "est_tokens": round(len(full) / 3.6),
        }
        print(f"{key}: 正文 {len(body):>7,} 字符 | SI {len(si_text):>7,} | 合计 {len(full):>7,} ~ {meta[key]['est_tokens']:,} tok")

    with open(os.path.join(MAT, "sections.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print("\n已写入", os.path.join(MAT, "sections.json"))


if __name__ == "__main__":
    sys.exit(main())
