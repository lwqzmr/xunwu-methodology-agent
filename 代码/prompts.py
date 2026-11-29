# -*- coding: utf-8 -*-
"""prompts.py —— 三个臂共用的固定契约。除“附加材料”一段外，逐字一致。"""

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


# ---------- 抽取任务的输出契约 ----------

SCHEMA_BLOCK = """你需要输出一个 JSON 对象，键名固定如下（不得增删键）：

{
  "doi": "论文 DOI 字符串；找不到写 null",
  "journal_year": {"journal": "期刊名", "year": 年份数字},
  "material_thickness_nm": {"material": "吸光层材料", "thickness_nm": 数字或 null},
  "layer_count": "单层 / 双层 / 少层(3-10层) / 多层(>10层) / 体材料薄片 / 未说明",
  "channel_lw_um": {"L": 数字或 null, "W": 数字或 null},
  "electrode": {"material": "电极材料", "thickness_nm": 数字或 null},
  "best_responsivity_aw": 数字或 null,
  "responsivity_conditions": {"wavelength_nm": 数字或 null, "optical_power": "原文表述或 null", "vds_v": 数字或 null, "vg_v": 数字或 null},
  "zero_gate_responsivity_aw": 数字或 null,
  "response_time": {"rise": "原文表述或 null", "fall": "原文表述或 null"},
  "device_count_and_attribution": {"count": 整数或 null, "note": "若论文含多个器件，说明各条性能分别属于哪个器件"}
}

硬性规则：
1. 只输出 JSON 本身，不要 Markdown 代码块标记，不要任何解释文字。
2. 原文没有明确给出的，一律填 null 或"未说明"，禁止推算、禁止用常识补全。
3. 数值不要带单位，不要用 ≈、~、约。
4. best_responsivity_aw 指论文声称的最高响应度；其测量条件必须填在 responsivity_conditions 里。
5. device_count_and_attribution 必须指出：论文里出现了几个独立器件，最高响应度那一行属于哪个器件。
"""

TASK_SYSTEM = "你是二维材料光电器件领域的文献数据抽取员。你只依据用户提供的论文原文作答，不依赖任何外部知识。"

A0_USER = """下面是一篇论文的正文与补充材料（纯文本，来自 PDF 字符层）。

请按固定契约抽取字段。

""" + SCHEMA_BLOCK + """

【论文原文】

@@PAPER@@
"""

ARM_USER = """下面是一篇论文的正文与补充材料（纯文本，来自 PDF 字符层）。

请按固定契约抽取字段。

""" + SCHEMA_BLOCK + """

【附加材料：另一位调查员为本篇论文准备的调查报告】
@@ARTIFACT@@

【论文原文】

@@PAPER@@
"""


# ---------- 产物生成（调查）提示 ----------

INVESTIGATOR_SYSTEM = "你是一名调查员。你的产出会交给另一个人去填表，你自己不做填表工作。"

A1_PROMPT = """读下面这篇论文（正文 + 补充材料）。你的任务不是抽取数据，而是为后续填表的人画一张"地图"。

输出一份不超过 1200 字的中文调查报告，必须包含这五栏：

一、结构定位：器件结构、制备、电学测量分别在哪一节/哪一页/哪张图；
二、性能在哪：响应度、响应时间、光谱、探测率分别出现在正文、表格还是图里，是否只在 SI；
三、判据：填表时用什么标准判断"这条性能属于哪个器件""条件是否齐全"；
四、易错点：本篇最容易被读错的地方（单位、正负号、器件数量、只在图内标注的数值、SI 与正文冲突）；
五、未知项：正文与 SI 都没有明确给出的信息有哪些。

【绝对禁止】不得写出任何具体数值、参数值或字段答案（不得出现响应度数字、厚度数字、波长数字、偏压数字、时间数字等）。你只描述"去哪里找、怎么判断"，不描述"答案是什么"。

只输出调查报告本身。

【论文原文】

@@PAPER@@
"""

A2_PROMPT = """读下面这篇论文（正文 + 补充材料），替后续填表的人先把这张表填一遍。

输出不超过 1200 字的中文报告：逐项给出下列 11 个字段的取值，并标注出处（第几页/哪张图/正文还是 SI）。
遇到原文没有明确给出的，写"未报告"，不要推算。

11 个字段：DOI、期刊与年份、吸光层材料与厚度、层数、沟道长宽、电极材料与厚度、最高响应度、该响应度的测量条件（波长/光功率/偏压/栅压）、零栅压响应度、响应时间（上升/下降）、器件数量与性能归属。

只输出报告本身，不要额外解释。

【论文原文】

@@PAPER@@
"""

