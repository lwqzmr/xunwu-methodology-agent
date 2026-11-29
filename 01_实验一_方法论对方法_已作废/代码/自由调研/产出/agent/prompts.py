# -*- coding: utf-8 -*-
"""prompts.py —— 固定 system 段 + 三阶段 JSON 骨架 + 读图提示词。

对应前轮发现：
- F05：先给完整 JSON 骨架（键齐全、值为 null），再给填写口径。
- F10：system 段一字不改，骨架放在 user 消息最前，证据放最后，便于前缀缓存。
- F11：强制数据出处精确到 Fig. X / Table X / SI Fig. SX / 正文 px。
- F12：器件阶段先枚举器件数量，再逐器件填。
"""

import json

SYSTEM = """你是二维材料光电器件论文的字段抽取器。你只做“照原文抄录 + 按口径归档”，不做推断，不做评价。

铁律：
1. 只能使用【证据】中出现的原文。不得使用你的记忆、常识、领域知识或外部资料补任何值。
2. 不得虚构。原文没有的字段，字符串写“未获取（文中没有）”，数值写“未获取”。
   如果该页/该段根本没有送入你（证据里看不到），写“未获取（未送入模型）”。
3. 输出必须是 JSON 对象（不要 markdown 代码块），键名与给定骨架完全一致，不得增删键、不得改键名。
4. 数值列只写数字：不带单位、不带≈、不带空格；科学计数法写 1.2e-3。
   若原文给的是 mA/W、ms、μW 等，请按该字段要求的单位换算后再写（骨架里会注明）。
5. 每个性能行必须给出“数据出处”（Fig. X / Table X / SI Fig. SX / 正文 px）与“数值来源”
   （正文或表格直接给出 / 从图中读取 / 自行计算）。没有出处的值不要填。
6. 宁可“未获取”，也不要猜。置信度按证据强度给：正文明确数字=高，图注/图上读=中，推断=低。
"""

DOC_SKELETON_HINT = """输出骨架（键不可改，值先置 null）：
{
  "文献简称": null, "DOI": null, "标题": null, "第一作者": null,
  "通讯作者/课题组": null, "期刊": null, "年份": null, "组别": null,
  "负责人": null, "文献来源": null, "关键创新点": null,
  "设计策略标签": null, "性能权衡": null, "作者自述局限": null
}"""

DEVICE_SKELETON_HINT = """输出骨架（键不可改）：
{
  "device_count": 1,
  "devices": [
    {
      "器件编号": null, "器件说明": null, "吸光层材料": null, "层数": null,
      "厚度_nm": null, "制备方法": null, "带隙_eV": null, "带隙类型": null,
      "器件类型": null, "是否异质结": null, "器件堆叠结构": null, "衬底": null,
      "栅介质": null, "电极材料": null, "接触类型": null, "沟道长度_μm": null,
      "沟道宽度_μm": null, "有效面积_μm²": null, "工作机制": null,
      "特殊设计": null, "是否柔性": null, "备注": null
    }
  ]
}"""

PERF_SKELETON_HINT = """输出骨架（键不可改）：
{
  "performances": [
    {
      "性能编号": null, "是否文中最优值": null, "波长_nm": null,
      "光功率密度_mW/cm²": null, "原文光功率表述": null, "偏压Vds_V": null,
      "栅压Vg_V": null, "温度_K": null, "响应度_A/W": null, "电压响应度_V/W": null,
      "EQE_%": null, "比探测率_Jones": null, "D*获取方式": null,
      "NEP_W/Hz^0.5": null, "上升时间_μs": null, "下降时间_μs": null,
      "响应时间定义": null, "3dB带宽_Hz": null, "暗电流_A": null,
      "光暗电流比": null, "线性动态范围_dB": null, "光谱响应下限_nm": null,
      "光谱响应上限_nm": null, "缺失条件": null, "光电导增益": null,
      "偏振各向异性比": null, "神经形态指标": null, "稳定性": null,
      "置信度": null, "数据出处": null, "数值来源": null, "备注": null
    }
  ]
}"""


def doc_prompt(evidence, hint=""):
    return f"""{DOC_SKELETON_HINT}

填写口径：
- DOI：正文可能没有“DOI:”标签，注意 “Published online 10.xxxx/...” 或 “pubs.acs.org/doi/abs/10.xxxx/...”。
- 期刊：按原文页眉/logo 的写法填写（不要自行改写成影响因子更高的刊名）。
- 年份：四位数字。
- 第一作者：写全名（Given Family，按原文顺序）。
- 通讯作者/课题组：写“姓名（邮箱）；单位”。
- 文献简称、组别、负责人、文献来源：这四项由程序统一生成，你必须填 null，不要猜。
- 关键创新点：≤80 字，只写原文明确声称的“首次/最高/更好”。
- 设计策略标签：只能从白名单里选（提高响应度/降低暗电流/提高比探测率/提升响应速度/拓宽光谱范围/…），逗号分隔。
- 性能权衡：写“为了 A 牺牲了 B”或“通过 X 换到 Y”，必须有原文依据。
- 作者自述局限：只抄作者自己承认的局限，不要写你的评价。

【证据】
{evidence}
"""
    + (("\n补充提示：\n" + hint) if hint else "")


def device_prompt(evidence, enumerate_devices=True, hint=""):
    enum_block = """
器件枚举（先做，再填表）：
- 先数清楚原文提到几只器件/几种结构。凡是 “three single-layer MoS2 phototransistors”“devices”“arrays” 这类复数，必须展开成多行。
- 只被集体测量、没有单独参数的器件也要保留一行，在“备注”写“仅集体测量，无单独参数”；不得把它们压扁成一只器件。
- device_count 必须等于 devices 数组长度。
""" if enumerate_devices else ""
    return f"""{DEVICE_SKELETON_HINT}
{enum_block}
填写口径：
- 器件编号：由程序统一编号，你必须填 null。
- 吸光层材料/层数/制备方法/带隙类型/器件类型/是否异质结/衬底/栅介质/接触类型/
  工作机制/特殊设计/是否柔性：只能填白名单原词；拿不准就写“未获取（文中没有）”。
- 厚度_nm/带隙_eV/沟道长度_μm/沟道宽度_μm：只写数字。原文给 cm、nm、μm 的请换算到字段单位。
- 有效面积_μm²：由程序按 L×W 计算，你必须填 null。
- 器件堆叠结构：自下而上写 “衬底/介质/吸光层/电极”，每层带厚度。
- 电极材料：写“Ti/Au”这类元素/合金，并可在备注补各层厚度。
- 工作机制：可多选（光电导效应/光栅控效应(photogating)/光伏效应/…），逗号分隔。
- 备注：写原文给出的迁移率、开关比、退火条件、以及“仅集体测量”等限定。

【证据】
{evidence}
"""
    + (("\n补充提示：\n" + hint) if hint else "")


def perf_prompt(device_label, evidence, hint=""):
    return f"""当前只抽 {device_label} 的性能。其他器件不要写进本表。

{PERF_SKELETON_HINT}

填写口径：
- 性能编号：由程序统一编号（D1-P1 格式），你必须填 null。
- 按“测量条件”分行：同一器件在不同 Vg / Vds / Plight / 波长下，必须各占一行，不得合并。
- 无任何量化指标、且条件少于两项的碎片行不要成行（例如只有一句“响应很快”）。
- 响应度_A/W：原文 mA/W 请除以 1000 后写数字（7.5 mA/W → 0.0075）。
- 上升时间_μs / 下降时间_μs：原文 ms 请乘 1000（50 ms → 50000）。
- 光功率密度_mW/cm²：若原文给 Plight 与光斑面积，请换算后写数字；算不出就写“未获取”。
- 原文光功率表述：照抄原文，如 “80 μW, spot ~10×10 μm²”。
- 偏压Vds_V / 栅压Vg_V / 温度_K：只写数字；室温可写 300，并在备注注明“原文 room temperature”。
- 是否文中最优值：全文最高响应度/最快响应所在行写“文中最优值”，其余写“一般测量条件”。
- D*获取方式：文中没提比探测率就写“未报道D*”。
- 响应时间定义：原文只写 switching duration 的，写“其他”，并在备注抄原句。
- 缺失条件：该行缺哪些条件就写哪些（波长/偏压/栅压/光功率/无）。
- 数据出处：精确到 Fig. X / Table X / SI Fig. SX / 正文 px；写“正文 p1”不算合格。
- 数值来源：正文或表格直接给出 / 从图中读取 / 自行计算。
- 稳定性：只抄原文的循环次数、时长、衰减幅度。

【证据】
{evidence}
"""
    + (("\n补充提示：\n" + hint) if hint else "")


VISION_SYSTEM = """你是论文图表读数助手。只读图上真实可见的坐标轴刻度、数据点、标注文字。
不许用记忆或常识补数；看不清就写“看不清”。输出 JSON：{"readings":[…], "unit":…, "confidence":"高/中/低", "notes":"…"}。"""


def vision_prompt(kind, caption, question):
    return f"""图：{caption}
任务：{kind}
具体问题：{question}
要求：
1. 先写清横轴、纵轴范围与单位；
2. 逐点读值，注明对应条件（如 Vg=0 V、Plight=80 μW）；
3. 若图上没有该信息，明确写“图上未见”；
4. 输出 JSON：{{"readings":[{{"condition":"…","value":…,"unit":"…"}}],"confidence":"高/中/低","notes":"…"}}"""


def simple_prompt(stage, evidence):
    """无骨架版本（用于 v1/v2，复现 F05：只给字段清单会被换成通用模板）。"""
    fields = {"doc": "文献简称, DOI, 标题, 第一作者, 通讯作者/课题组, 期刊, 年份, 组别, 负责人, 文献来源, 关键创新点, 设计策略标签, 性能权衡, 作者自述局限",
              "device": "器件编号, 器件说明, 吸光层材料, 层数, 厚度_nm, 制备方法, 带隙_eV, 带隙类型, 器件类型, 是否异质结, 器件堆叠结构, 衬底, 栅介质, 电极材料, 接触类型, 沟道长度_μm, 沟道宽度_μm, 有效面积_μm², 工作机制, 特殊设计, 是否柔性, 备注",
              "perf": "性能编号, 是否文中最优值, 波长_nm, 光功率密度_mW/cm², 原文光功率表述, 偏压Vds_V, 栅压Vg_V, 温度_K, 响应度_A/W, 电压响应度_V/W, EQE_%, 比探测率_Jones, D*获取方式, NEP_W/Hz^0.5, 上升时间_μs, 下降时间_μs, 响应时间定义, 3dB带宽_Hz, 暗电流_A, 光暗电流比, 线性动态范围_dB, 光谱响应下限_nm, 光谱响应上限_nm, 缺失条件, 光电导增益, 偏振各向异性比, 神经形态指标, 稳定性, 置信度, 数据出处, 数值来源, 备注"}[stage]
    return f"""请按以下字段清单从论文中抽取值，输出 JSON：
{fields}

查不到写“未获取”。数值不要带单位。

【证据】
{evidence}
"""


def repair_prompt(table, row_json, violations):
    return f"""下面是一行已抽取的数据，但选项/单位不合口径。请只修这些项，其他键原样保留。
表：{table}
违规项：{violations}

待修行（JSON）：
{row_json}

只输出修正后的同一结构 JSON，不要解释。"""


def dumps_skeleton(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)
