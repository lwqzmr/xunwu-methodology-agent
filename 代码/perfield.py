# -*- coding: utf-8 -*-
"""perfield.py —— 逐字段追问实验（对应寻乌调查"按纲目逐项问"）

臂设计：
  B0  自由讲述：全文 → 一次问全部 11 字段（基线，已跑，52.6%）
  B1  按纲目逐项问 + 查找经验提示
  B3  按纲目逐项问，无查找经验（消融：分离"逐项"与"提示"的贡献）
  B2  先由调查员产出定位索引（禁止写数值），再按纲目逐项问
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
import json
import os
import re
import sys
import time

import local_llm
import prompts

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
OUT = os.path.join(BASE, "输出")
LEDGER = os.path.join(BASE, "账本")

# (字段键, 中文名, 定义, 查找经验, 输出契约)
FIELDS = [
    ("doi", "DOI", "论文的 DOI 字符串",
     "通常在首页页脚或文章信息栏，形如 10.1002/adma.201301244",
     '{"doi": "字符串或 null"}'),
    ("journal_year", "期刊与年份", "发表期刊名与年份",
     "首页页眉或页脚，常为缩写（Adv. Mater. / Nano Lett. 等）",
     '{"journal": "期刊名", "year": 年份数字}'),
    ("material_thickness_nm", "吸光层材料与厚度", "吸光层是什么材料、厚度多少纳米",
     "Experimental / Device fabrication 段、层数说明句、或图注；若只说了层数而没给纳米数，thickness_nm 填 null",
     '{"material": "材料名", "thickness_nm": 数字或 null}'),
    ("layer_count", "层数", "材料的层数分类",
     "摘要或结果开头常写 monolayer / bilayer / few-layer / multilayer，也有直接给层数的",
     '{"layer_count": "单层 / 双层 / 少层(3-10层) / 多层(>10层) / 体材料薄片 / 未说明"}'),
    ("channel_lw_um", "沟道长宽", "沟道长度 L 与宽度 W，单位微米",
     "器件结构描述段或 AFM / 光学显微图注",
     '{"L": 数字或 null, "W": 数字或 null}'),
    ("electrode", "电极材料与厚度", "源漏电极用什么金属、各多少纳米",
     "Experimental / Device fabrication 段，常写成 Ti/Au (10/80 nm) 这种斜杠加括号的形式",
     '{"material": "电极材料", "thickness_nm": 数字或 null}'),
    ("best_responsivity_aw", "最高响应度", "论文声称的最高光响应度，单位必须是 A/W",
     "摘要、结果段或性能对比表；务必检查单位，若原文是 mA/W 必须除以 1000 换算成 A/W",
     '{"best_responsivity_aw": 数字或 null}'),
    ("responsivity_conditions", "最高响应度的测量条件", "该最高响应度数值对应的测试条件",
     "给出该数值的同一句或紧邻句子；某一项原文没给就填 null",
     '{"wavelength_nm": 数字或 null, "optical_power": "原文表述或 null", "vds_v": 数字或 null, "vg_v": 数字或 null}'),
    ("zero_gate_responsivity_aw", "零栅压响应度", "在栅压 Vg = 0 V（零栅压、无栅压）条件下测得的响应度",
     "必须原文明确写了 Vg = 0 V 或零栅压；若全文的测量都不是在 Vg=0 下做的，就填 null，绝不能用其他偏压下的数值代替",
     '{"zero_gate_responsivity_aw": 数字或 null}'),
    ("response_time", "响应时间", "上升时间与下降时间",
     "响应速度相关段落或上升/下降沿图注，单位可能是 μs / ms / s",
     '{"rise": "原文表述或 null", "fall": "原文表述或 null"}'),
    ("device_count_and_attribution", "器件数量与性能归属", "论文里有几个独立器件，各条性能分别属于哪个器件",
     "若论文区分了不同器件（如真空/空气中、不同沟道长度），必须说明最高响应度那一行属于哪个",
     '{"count": 整数或 null, "note": "说明文字"}'),
]

FIELD_KEYS = [f[0] for f in FIELDS]

SYS = "你是二维材料光电器件领域的文献数据抽取员。你只依据用户提供的论文原文作答，不依赖任何外部知识。"

ONE_HINT = """读下面这篇论文（正文 + 补充材料）。

这次只问一个字段：{name}
定义：{definition}
查找经验：{hint}

输出要求：
1. 只输出一个 JSON 对象，形如：{contract}
2. 不要 Markdown 代码块，不要解释。
3. 原文没有明确给出的，填 null 或"未说明"，禁止推算、禁止用常识补全。

【论文原文】

@@PAPER@@
"""

ONE_NOHINT = """读下面这篇论文（正文 + 补充材料）。

这次只问一个字段：{name}
定义：{definition}

输出要求：
1. 只输出一个 JSON 对象，形如：{contract}
2. 不要 Markdown 代码块，不要解释。
3. 原文没有明确给出的，填 null 或"未说明"，禁止推算、禁止用常识补全。

【论文原文】

@@PAPER@@
"""

INDEX_PROMPT = """读下面这篇论文（正文 + 补充材料）。你不是来抽数据的，你是为后面填表的人画一张"地图"。

请针对下面 11 个字段，逐一说明"该去论文的哪一处找"，输出不超过 700 字：

{field_list}

【绝对禁止】不得写出任何具体数值、参数值或字段答案（不得出现响应度数字、厚度数字、波长数字、偏压数字、时间数字）。你只描述"去哪里找、怎么判断"，不描述"答案是什么"。

只输出这份地图，不要额外解释。

【论文原文】

@@PAPER@@
"""


def clean(txt):
    if not txt:
        return ""
    s = txt.strip()
    if "```" in s:
        parts = s.split("```")
        if len(parts) > 1:
            s = parts[1]
            if s.lstrip().lower().startswith("json"):
                s = s.lstrip()[4:]
    return s.strip()


def one_field(key, paper, with_hint, model, index_txt=None):
    spec = next(f for f in FIELDS if f[0] == key)
    _, name, definition, hint, contract = spec
    tpl = ONE_HINT if with_hint else ONE_NOHINT
    user = tpl.format(name=name, definition=definition, hint=hint, contract=contract)
    if index_txt:
        user = user.replace("【论文原文】", "【调查员画的定位地图】\n" + index_txt + "\n\n【论文原文】")
    user = user.replace("@@PAPER@@", paper)
    r = local_llm.chat(model, SYS, user, max_tokens=400)
    if "error" in r:
        return None, r
    obj = local_llm.parse_json(clean(r["content"]))
    return obj, r


def merge(parts):
    """把 11 个小对象合并成完整契约：每个字段的输出整体挂到自己那个键下"""
    out = {}
    for fk, v in parts.items():
        if not isinstance(v, dict):
            continue
        # 若模型恰好输出了 {字段名: 值}，就取内层值；否则整个对象挂在该字段下
        out[fk] = v[fk] if (len(v) == 1 and fk in v) else v
    # 补齐缺失键
    defaults = {
        "doi": None,
        "journal_year": {"journal": None, "year": None},
        "material_thickness_nm": {"material": None, "thickness_nm": None},
        "layer_count": "未说明",
        "channel_lw_um": {"L": None, "W": None},
        "electrode": {"material": None, "thickness_nm": None},
        "best_responsivity_aw": None,
        "responsivity_conditions": {"wavelength_nm": None, "optical_power": None, "vds_v": None, "vg_v": None},
        "zero_gate_responsivity_aw": None,
        "response_time": {"rise": None, "fall": None},
        "device_count_and_attribution": {"count": None, "note": None},
    }
    for k, v in defaults.items():
        if out.get(k) is None:
            out[k] = v
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default="Z13,C12,W15,C22,K15")
    ap.add_argument("--arm", required=True, choices=["B1", "B2", "B3"])
    ap.add_argument("--model", default=local_llm.DEFAULT_MODEL)
    ap.add_argument("--fields", default=",".join(FIELD_KEYS))
    args = ap.parse_args()

    os.makedirs(LEDGER, exist_ok=True)
    lp = os.path.join(LEDGER, "local_ledger.csv")
    new = not os.path.exists(lp)
    lf = open(lp, "a", encoding="utf-8", newline="")
    if new:
        lf.write("篇,臂,模型,输入字符,prompt_tokens,completion_tokens,耗时s,finish\n")

    keys = [s.strip() for s in args.papers.split(",") if s.strip()]
    fkeys = [s.strip() for s in args.fields.split(",") if s.strip()]
    with_hint = args.arm in ("B1", "B2")

    for key in keys:
        paper = open(os.path.join(MAT, key, "paper.txt"), encoding="utf-8").read()
        print(f"\n[{key}] {len(paper)} 字符  臂={args.arm}  字段={len(fkeys)}", flush=True)

        index_txt = None
        if args.arm == "B2":
            fl = "\n".join(f"{i + 1}. {f[1]}：{f[2]}" for i, f in enumerate(FIELDS))
            iu = INDEX_PROMPT.replace("{field_list}", fl).replace("@@PAPER@@", paper)
            t0 = time.time()
            r = local_llm.chat(args.model, prompts.INVESTIGATOR_SYSTEM, iu, max_tokens=1200)
            dt = time.time() - t0
            if "error" in r:
                print("  索引失败:", r["error"], flush=True)
                index_txt = ""
            else:
                index_txt = clean(r["content"])
                digits = len(re.findall(r"\d", index_txt))
                print(f"  地图 {dt:.1f}s  {len(index_txt)} 字  数字字符={digits}", flush=True)
                lf.write(f"{key},{args.arm}-index,{args.model},{len(paper)},{r['prompt_tokens']},"
                         f"{r['completion_tokens']},{dt:.1f},ok\n")
                lf.flush()
                ip = os.path.join(OUT, key)
                os.makedirs(ip, exist_ok=True)
                open(os.path.join(ip, "B2_index.txt"), "w", encoding="utf-8").write(index_txt)

        parts = {}
        t_all = time.time()
        for fk in fkeys:
            t0 = time.time()
            obj, r = one_field(fk, paper, with_hint, args.model, index_txt)
            dt = time.time() - t0
            if obj is None:
                print(f"   {fk:<28} 失败 {dt:.1f}s  {str(r.get('error') or r.get('content',''))[:80]}", flush=True)
                parts[fk] = {}
            else:
                parts[fk] = obj
                print(f"   {fk:<28} {dt:.1f}s  {json.dumps(obj, ensure_ascii=False)[:90]}", flush=True)
            lf.write(f"{key},{args.arm}-{fk},{args.model},{len(paper)},"
                     f"{r.get('prompt_tokens', 0)},{r.get('completion_tokens', 0)},{dt:.1f},"
                     f"{r.get('finish_reason', 'err')}\n")
            lf.flush()

        data = merge(parts)
        d = os.path.join(OUT, key)
        os.makedirs(d, exist_ok=True)
        payload = {"model": args.model, "arm": args.arm, "key": key, "data": data, "_parts": parts}
        json.dump(payload, open(os.path.join(d, f"{args.arm}_{args.model}_r1.json"), "w",
                                encoding="utf-8"), ensure_ascii=False, indent=2)
        print(f"  → 本臂合计 {time.time() - t_all:.1f}s", flush=True)

    lf.close()
    print("\n完成。")


if __name__ == "__main__":
    sys.exit(main())
