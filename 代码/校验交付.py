# -*- coding: utf-8 -*-
"""
校验交付.py —— 检查某一组的交付是否合规

用法：
    python 校验交付.py --group 寻乌调查法
    python 校验交付.py --group 自由调研

退出码：0 = 全部通过；1 = 有未通过项。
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


import argparse
import csv
import re
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent

GROUPS = {
    "寻乌调查法": {"root": "寻乌调查法", "extra": ["方法论手册.md"]},
    "自由调研": {"root": "自由调研", "extra": []},
}

REQUIRED = [
    "01-运行说明.md",
    "02-调试记录.md",
    "03-Yin结果.xlsx",
    "04-失败模式清单.md",
    "05-token流水.csv",
    "06-自检.md",
]

ALLOWED_ENTRIES = ["任务书.md", "方法论手册.md", "调查对象", "产出"]
ALLOWED_ROOT_DIRS = ["寻乌调查法", "自由调研", "_评测集_第二轮用", "_归档_第一轮_20261129"]


def ok(cond, msg, notes):
    notes.append(("PASS" if cond else "FAIL", msg))
    return cond


def check_group(name):
    cfg = GROUPS[name]
    gdir = BASE / cfg["root"]
    out = gdir / "产出"
    notes = []
    all_ok = True

    if not gdir.exists():
        print(f"找不到组目录：{gdir}")
        return False

    # 1 六个文件
    for f in REQUIRED:
        all_ok &= ok((out / f).exists() and (out / f).stat().st_size > 0, f"交付文件存在：{f}", notes)

    # 2 agent 目录
    ag = out / "agent"
    py_files = list(ag.rglob("*.py")) if ag.exists() else []
    all_ok &= ok(len(py_files) >= 1, f"agent 目录内有代码文件（{len(py_files)} 个）", notes)

    # 3 xlsx 三张表
    xlsx = out / "03-Yin结果.xlsx"
    sheets = []
    if xlsx.exists():
        try:
            with zipfile.ZipFile(xlsx) as z:
                wb = z.read("xl/workbook.xml").decode("utf-8", "ignore")
                sheets = re.findall(r'<sheet name="([^"]+)"', wb)
        except Exception:
            sheets = []
    all_ok &= ok(len(sheets) >= 3, f"03 xlsx 至少 3 个 sheet（实际：{sheets}）", notes)

    # 4 token 流水
    csvp = out / "05-token流水.csv"
    rows = 0
    header_ok = False
    if csvp.exists():
        with open(csvp, "r", encoding="utf-8-sig", errors="ignore") as fh:
            rd = list(csv.reader(fh))
            rows = max(0, len(rd) - 1)
            header_ok = bool(rd) and any("token" in c.lower() for c in rd[0])
    all_ok &= ok(rows >= 20, f"token 流水数据行 ≥20（实际 {rows}）", notes)
    all_ok &= ok(header_ok, "token 流水表头含 token 字段", notes)

    # 5 调试记录版本数与读图节
    dbg = out / "02-调试记录.md"
    text = dbg.read_text(encoding="utf-8", errors="ignore") if dbg.exists() else ""
    ver = len(re.findall(r"(第?\s*v?\d+\s*版|版本\s*[:：]?\s*\d+|v\d{1,2}\b)", text, re.I))
    all_ok &= ok(ver >= 5, f"调试记录提到的版本数 ≥5（识别到 {ver}）", notes)
    all_ok &= ok("真因" in text, "调试记录含“真因”栏", notes)
    all_ok &= ok(("读图" in text) and re.search(r"第?\s*\d+\s*页|页\s*\d+", text) is not None,
                 "调试记录有一节读图实测且带页号", notes)

    # 6 运行说明写明模型
    runmd = out / "01-运行说明.md"
    rtext = runmd.read_text(encoding="utf-8", errors="ignore") if runmd.exists() else ""
    all_ok &= ok("deepseek-flash-1017" in rtext, "运行说明写明模型 deepseek-flash-1017", notes)
    all_ok &= ok(("python" in rtext.lower()) or ("powershell" in rtext.lower()), "运行说明含可复制命令", notes)

    # 7 自检
    chk = out / "06-自检.md"
    ctext = chk.read_text(encoding="utf-8", errors="ignore") if chk.exists() else ""
    yn = len(re.findall(r"[（(]?\s*(是|否)\s*[)）]?|答\s*[:：]\s*(是|否)", ctext))
    all_ok &= ok(yn >= 8, f"自检至少作答 8 条（识别到 {yn}）", notes)
    all_ok &= ok("校验交付" in ctext or "校验" in ctext, "自检里附了校验结果", notes)

    # 8 越界：组内只能有白名单条目
    extra = sorted([p.name for p in gdir.iterdir() if p.name not in ALLOWED_ENTRIES])
    all_ok &= ok(len(extra) == 0, f"组目录无越界条目（多余：{extra}）", notes)

    # 9 越界：项目根只能有白名单目录
    extra_root = sorted([p.name for p in BASE.iterdir() if p.is_dir() and p.name not in ALLOWED_ROOT_DIRS])
    all_ok &= ok(len(extra_root) == 0, f"项目根无自建目录（多余：{extra_root}）", notes)

    # 10 失败模式清单条数
    fail_md = out / "04-失败模式清单.md"
    ftext = fail_md.read_text(encoding="utf-8", errors="ignore") if fail_md.exists() else ""
    cnt = len(re.findall(r"^\s*(?:F\d+|\d+[\.、])", ftext, re.M)) or ftext.count("| F")
    all_ok &= ok(cnt >= 8, f"失败模式 ≥8 条（识别到 {cnt}）", notes)

    print(f"\n========== {name} 校验结果 ==========")
    for st, msg in notes:
        print(f"[{st}] {msg}")
    print("---------- 结论：", "全部通过" if all_ok else "未通过，按 FAIL 项修改后重跑", "----------")
    return all_ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", required=True, choices=list(GROUPS.keys()))
    a = ap.parse_args()
    sys.exit(0 if check_group(a.group) else 1)


if __name__ == "__main__":
    main()
