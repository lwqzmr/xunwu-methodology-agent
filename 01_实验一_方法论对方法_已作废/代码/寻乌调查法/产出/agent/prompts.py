# -*- coding: utf-8 -*-
"""prompts.py —— 抽取提示词

设计依据（前轮发现）：
  F05 检索是词面匹配，不是语义理解 -> 提示词保留英文原词 responsivity / detectivity / rise time / excitation wavelength
  F07 指标必须带"五元组" -> 性能提示词强制 值+单位 / 波长 / 光功率 / 偏压 / 栅压 / 定义
  F08 上标与单位是高频陷阱 -> 提示词要求"照抄原文单位，不自行换算"，换算交给校验层
  另有实测：只给自然语言字段清单，模型会换成记忆里的通用模板；必须给 JSON 骨架（空值字面量）
"""
import schema

SYSTEM = (
    "你是论文数据抽取器，不是评论员。只依据用户提供的【材料】作答，禁止使用模型内部知识补全。\n"
    "铁律：\n"
    "1 材料里找不到的值，写\"未获取（文中没有）\"，不要猜、不要用常识补。\n"
    "2 数值与单位照抄原文，不要自行换算（mA/W 就写 mA/W，ms 就写 ms），换算由程序统一做。\n"
    "3 每个值都要能在材料中定位；在备注/数据出处写清页码与图表号。\n"
    "4 多器件论文先枚举器件，再逐器件抽字段；不同器件的数值不得混用。\n"
    "5 只输出一个 JSON 对象，不要解释、不要 Markdown。\n"
)


def _skel(fields):
    return {f: None for f in fields}


def _choices_block(table):
    lines = []
    for f, opts in schema.CHOICES.items():
        if f in schema.all_fields(table):
            lines.append("- %s ∈ {%s}" % (f, " | ".join(opts)))
    for f, opts in schema.MULTI.items():
        if f in schema.all_fields(table):
            lines.append("- %s（多选，逗号分隔）∈ {%s}" % (f, " | ".join(opts)))
    return "\n".join(lines)


def _help_block(table):
    lines = []
    for f in schema.all_fields(table):
        if f in schema.HELP:
            lines.append("- %s：%s" % (f, schema.HELP[f]))
    return "\n".join(lines)


def doc_prompt(pack, meta, version_hints=False):
    fields = schema.DOC_FIELDS
    hint = ""
    if version_hints:
        hint = ("\n注意：DOI 可能在 \"Published online 10.xxxx/xxxx\" 或 pubs.acs.org/doi/abs/10.xxxx 里，"
                "不要因为找不到 \"DOI:\" 标签就写未获取。第一作者写原文全名。期刊用原文写法。"
                "\"作者自述局限\"要去摘要/讨论里找作者承认的不足（如比石墨烯慢、比纳米线低），"
                "不要因为没出现 limitation 字样就填未获取。\n")
    return (
        "【任务】抽《文献表》1 行。\n"
        "【运行元信息（直接照抄，不要从论文猜）】文献简称=%s；组别=%s；负责人=%s；文献来源=%s\n"
        "【字段与口径】\n%s\n%s\n"
        "【输出骨架】严格按此键名，缺失填\"未获取（文中没有）\"：\n%s\n%s\n"
        "【材料】\n%s\n"
    ) % (
        meta["doc_short"], meta["group"], meta["owner"], meta["literature_source"],
        _help_block("doc"), (_choices_block("doc") + hint) if version_hints else "",
        _json(_skel(fields)), "" if version_hints else "",
        pack,
    )


def enum_prompt(pack):
    return (
        "【任务】只做一件事：枚举这篇论文里出现的所有**物理器件**，顺序固定。\n"
        "要求：\n"
        "1 第一行必须是正文中参数最完整的器件（有几何尺寸/厚度/性能数据的那一片），称主器件；\n"
        "2 图注提到\"另测了 N 片\"时，再补登记未单独描述的器件；若原文没说主器件是否属于这 N 片，"
        "则登记 N-1 行并注明\"总数可能为 N 或 N+1，原文未说明\"；\n"
        "3 绝不能只登记 N 行\"未描述\"器件而把主器件漏掉；也不要把同一片按角色（FET/光晶体管）拆成两行；\n"
        "4 每个器件给一句描述 + 依据（页码/图号）；未单独描述的器件要注明；\n"
        "5 不要给任何性能数值。\n"
        "【输出骨架】{\"devices\":[{\"器件编号\":\"D01\",\"器件说明\":null,\"依据\":null}]}\n"
        "【材料】\n%s\n"
    ) % pack


def device_prompt(pack, devices, version_hints=False):
    hint = ""
    if version_hints:
        hint = ("\n注意：材料/层数/带隙/制备方法/衬底/栅介质/电极材料/接触类型/器件类型/工作机制 "
                "是全文共用的工艺与结构描述，可以填，并在备注注明\"按 Methods 通用描述，未逐片确认\"；"
                "只有 厚度/L/W/有效面积/性能 是器件专属，绝对不得把主器件的这些值复制到别的器件。"
                "数值字段只写数字+单位，不要把解释、页码、括号备注写进数值格（解释写进\"备注\"）。"
                "如果两行其实是同一片器件，合并成一行并在备注写明合并理由。\n")
    return (
        "【任务】按已枚举的器件清单，逐个填《器件表》。\n"
        "【器件清单】%s\n"
        "【字段与口径】\n%s\n%s\n"
        "【输出骨架】数组，每个器件一个对象，键名固定：\n{\"devices\":[%s]}\n%s\n"
        "【材料】\n%s\n"
    ) % (
        "；".join("%s=%s" % (d.get("器件编号"), d.get("器件说明")) for d in devices),
        _help_block("device"), _choices_block("device"),
        _json(_skel(schema.DEVICE_FIELDS)), hint,
        pack,
    )


def perf_prompt(pack, devices, version_hints=False):
    """一次抽全部器件的性能。性能表本身没有器件编号列，用 'D01-P01' 形式把归属写进性能编号。"""
    hint = ""
    if version_hints:
        hint = ("\n注意：每条性能必须自带四要素——波长、光功率、偏压 Vds、栅压 Vg；"
                "原文没给的条件填\"未获取（文中没有）\"，并在\"缺失条件\"里标出缺的是哪一项；"
                "图注只写 Figure 5C 时，条件要去正文或图注里找，不要默认继承上一条。\n"
                "性能编号写成 '<器件编号>-P01'，把归属锁进编号。没有独立性能数据的器件返回空数组。"
                "只登记有明确指标名的行；纯光电流数值（Iph）写进相关行的备注，不要单开一行。"
                "数值字段只写数字+单位，解释写进\"备注\"。光谱扫描的仪器范围（如 400–1000 nm）"
                "不是器件的响应上下限，不要塞进 波长_nm 或 光谱响应下限/上限。"
                "开关时间/稳定性这类条目若图注没标波长，用正文声明的恒定激发波长，并在备注写"
                "\"图注未标波长，按正文恒定波长记\"；不要因此把 波长_nm 留空。"
                "正文常有 'constant excitation wavelength at … nm' 这类句子，必须去正文找到它，"
                "不能因为图注没写就填未获取。\n")
    dev_desc = "；".join("%s=%s" % (d.get("器件编号"), d.get("器件说明")) for d in devices)
    return (
        "【任务】抽《性能表》：下列器件的全部可量化性能，一条测量条件一行。\n"
        "【器件清单】%s\n"
        "【字段与口径】\n%s\n%s\n"
        "【输出骨架】数组，键名固定：\n{\"perf\":[%s]}\n%s\n"
        "【材料】\n%s\n"
    ) % (
        dev_desc,
        _help_block("perf"), _choices_block("perf"),
        _json(_skel(schema.PERF_FIELDS)), hint,
        pack,
    )


def image_prompt(page, questions):
    q = "\n".join("- " + x for x in questions)
    return (
        "【任务】这是同一篇论文第 %d 页的渲染图。只读图上能看见的东西，禁止用记忆补。\n"
        "要读的目标：\n%s\n"
        "读不出就写\"读不出\"，不要猜。数值要给单位；坐标轴要说明是线性还是对数。\n"
        "【输出骨架】{\"page\":%d,\"readings\":[{\"target\":null,\"value\":null,\"unit\":null,"
        "\"axis_note\":null,\"confidence\":\"高/中/低\"}]}\n"
    ) % (page, q, page)


def repair_prompt(table, rows, issues):
    return (
        "【任务】下面的《%s》抽取结果没有通过程序校验。请只修这些问题，不要重抽、不要改没被点名的值。\n"
        "【校验问题】\n%s\n"
        "【当前结果】\n%s\n"
        "【要求】\n"
        "1 单位不统一：按字段要求的单位写（响应度 A/W、时间 μs、长度 μm/nm），程序也会再换算；\n"
        "2 选项不在白名单：改成白名单里的值；确实没有对应项就写\"未获取（文中没有）\"；\n"
        "3 缺必填：回材料里找，找不到写\"未获取（文中没有）\"；\n"
        "4 禁止把同表其他行的数值复制到本行（尤其是 L/W/厚度/电极厚度）；某器件没有的参数"
        "保持\"未获取（文中没有）\"，不要用另一片的数据补；\n"
        "5 只输出同结构的 JSON。\n"
    ) % (table, "\n".join("- " + i for i in issues), _json(rows))


def _json(obj):
    import json
    return json.dumps(obj, ensure_ascii=False, indent=1)
