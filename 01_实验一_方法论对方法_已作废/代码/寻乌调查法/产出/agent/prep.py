# -*- coding: utf-8 -*-
"""prep.py —— PDF 解析与页面渲染（固定解析器 = PyMuPDF）

产出：
  work/<tag>/text_pXX.txt      逐页纯文本
  work/<tag>/blocks.json       逐页 block 结构（含 bbox、字号、是否图片）
  work/<tag>/page_NNN.png      150/200 DPI 页面图
  work/<tag>/meta.json         页数、字符数、图片数、解析器版本
"""
import json
import os
import sys

import pymupdf  # PyMuPDF 2.x


def render(pdf_path, out_dir, tag, dpi=200):
    os.makedirs(out_dir, exist_ok=True)
    doc = pymupdf.open(pdf_path)
    meta = {
        "file": os.path.basename(pdf_path),
        "source_path": os.path.abspath(pdf_path),
        "source_size": os.path.getsize(pdf_path),
        "source_mtime": int(os.path.getmtime(pdf_path)),
        "pages": doc.page_count,
        "parser": "PyMuPDF %s" % pymupdf.__doc__.split()[2],
        "chars_total": 0,
        "media_total": 0,
        "rendered": [],
    }
    blocks_all = {}
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text")
        # PyMuPDF 特殊字形 -> 控制字符（\x01 负号、\x03 乘号），落盘前统一清洗
        for k, v in {"\x01": "-", "\x03": "×", "\x02": "~", "\x04": "°"}.items():
            text = text.replace(k, v)
        meta["chars_total"] += len(text)
        with open(os.path.join(out_dir, "text_p%02d.txt" % i), "w", encoding="utf-8") as f:
            f.write(text)
        # block 结构
        bl = []
        for b in page.get_text("dict")["blocks"]:
            item = {"type": b["type"], "bbox": [round(x, 1) for x in b["bbox"]]}
            if b["type"] == 0:
                lines = []
                for ln in b["lines"]:
                    spans = [{"text": s["text"], "size": round(s["size"], 1),
                              "font": s["font"], "flags": s["flags"]} for s in ln["spans"]]
                    lines.append(spans)
                item["lines"] = lines
            bl.append(item)
        blocks_all["p%02d" % i] = bl
        n_img = len(page.get_images(full=True))
        meta["media_total"] += n_img
        pix = page.get_pixmap(dpi=dpi)
        png = os.path.join(out_dir, "page_%03d.png" % i)
        pix.save(png)
        meta["rendered"].append({"page": i, "png": os.path.basename(png),
                                 "px": [pix.width, pix.height], "images_on_page": n_img})
    with open(os.path.join(out_dir, "blocks.json"), "w", encoding="utf-8") as f:
        json.dump(blocks_all, f, ensure_ascii=False)
    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return meta


if __name__ == "__main__":
    pdf, out, tag = sys.argv[1], sys.argv[2], sys.argv[3]
    dpi = int(sys.argv[4]) if len(sys.argv) > 4 else 200
    m = render(pdf, out, tag, dpi)
    print(json.dumps(m, ensure_ascii=False, indent=2))
