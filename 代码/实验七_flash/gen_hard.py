# -*- coding: utf-8 -*-
"""gen_hard.py —— 难度升级版仓库：每条规则 1 个正确实现 + 3 个近似干扰

原版是 18 条规则 × 2（正确 + 1 个干扰）= 36 函数，flash 直接 36/36 顶天花板。
这里扩到 18 × 4 = 72 函数，题型不变，只是"正确的那一个"周围多了两个同样像的假象。

额外干扰由机械变异产生（翻比较符、换 pop 方向、换 min/max、改阈值、改精度），
每个变异都改变语义，但都保持语法有效。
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
import random
import re

from gen_repos import FILES, RULES

# BASE 已在文件头由 _find_root() 定义
OUT = os.path.join(BASE, "合成仓库_难")

# (名称, 正则, 替换)  按优先级排列，每个变异只改第一处
MUTATIONS = [
    ("cmp_ge", r">=", ">"),
    ("cmp_gt", r"(?<![<>!=])>(?!=)", ">="),
    ("cmp_le", r"<=", "<"),
    ("cmp_lt", r"(?<![<>=])<(?![=])", "<="),
    ("pop0", r"\.pop\(0\)", ".pop()"),
    ("poplast", r"\.pop\(\)", ".pop(0)"),
    ("minmax", r"\bmin\(", "max("),
    ("maxmin", r"\bmax\(", "min("),
    ("prec", r", 4\)", ", 2)"),
    ("prec2", r", 2\)", ", 4)"),
    ("roundint", r"round\(", "int("),
    ("rev", r"for lot in batches", "for lot in reversed(batches)"),
]


def mutate(src, which):
    """按 which 序号轮换尝试变异，成功返回新源码，失败返回 None"""
    n = len(MUTATIONS)
    for k in range(n):
        name, pat, rep = MUTATIONS[(which + k) % n]
        m = re.search(pat, src)
        if not m:
            continue
        new = src[:m.start()] + rep + src[m.end():]
        if new.strip() != src.strip() and len(new) > 20:
            return new, name
    return None, None


def num_shift(src, factor):
    """把第一个 ≥100 的整数常量按倍数改掉"""
    m = re.search(r"\b(\d{3,})\b", src)
    if not m:
        return None, None
    v = int(m.group(1))
    nv = int(v * factor)
    if nv == v:
        return None, None
    return src[:m.start()] + str(nv) + src[m.end():], f"num{v}->{nv}"


def build_variants():
    """每条规则返回 [正确, 干扰0(原设计), 干扰1, 干扰2]"""
    out = []
    for i, (rid, desc, body, mut) in enumerate(RULES):
        variants = [(body, "correct"), (mut, "orig_mutant")]
        used = {body.strip(), mut.strip()}
        w = i
        for _ in range(2):
            cand = None
            for attempt in range(len(MUTATIONS) * 2):
                new, nm = mutate(body if attempt % 2 == 0 else mut, w + attempt)
                if new and new.strip() not in used:
                    cand = (new, nm)
                    break
                if attempt >= len(MUTATIONS):
                    ns, nm2 = num_shift(body, 1.5 if attempt % 2 else 0.6)
                    if ns and ns.strip() not in used:
                        cand = (ns, nm2)
                        break
            if not cand:
                cand = (mut, "dup_fallback")
            variants.append(cand)
            used.add(cand[0].strip())
            w += 3
        out.append((rid, desc, variants))
    return out


def gen_hard(seed, hard):
    rnd = random.Random(seed)
    n_func = len(hard) * 4
    names = [f"h_{i:02d}" for i in range(1, n_func + 1)]
    rnd.shuffle(names)

    mapping, bodies = {}, {f: [] for f in FILES}
    pool = []
    for rid, desc, variants in hard:
        for j, (code, tag) in enumerate(variants):
            pool.append((rid, code, tag == "correct"))
    rnd.shuffle(pool)

    for (rid, code, is_correct), fname in zip(pool, names):
        if is_correct:
            mapping[rid] = fname
        f = FILES[rnd.randrange(len(FILES))]
        bodies[f].append(f'def {fname}(*args, **kwargs):\n    """returns object"""\n' + code + "\n")

    files = {f: "# -*- coding: utf-8 -*-\n\n\n" + "\n\n".join(bodies[f]).rstrip() + "\n"
             for f in FILES}

    start = seed % len(hard)
    picks, used = [], set()
    for i in range(6):
        idx = (start + i) % len(hard)
        if hard[idx][0] not in used:
            used.add(hard[idx][0])
            picks.append(hard[idx])
    questions = [{"rid": rid, "desc": desc, "answer": mapping[rid]} for rid, desc, _ in picks]
    return files, mapping, questions


def main():
    os.makedirs(OUT, exist_ok=True)
    hard = build_variants()
    nf = sum(1 for _, _, v in hard for _, t in v if t == "dup_fallback")
    print(f"规则 {len(hard)} 条，每条 4 个实现；退化变异 {nf} 个")

    index = {"train": [], "test": []}
    for i in range(12):
        files, mapping, questions = gen_hard(7000 + i * 11, hard)
        key = f"H{i:02d}"
        d = os.path.join(OUT, key)
        os.makedirs(d, exist_ok=True)
        for fn, src in files.items():
            open(os.path.join(d, fn), "w", encoding="utf-8").write(src)
        json.dump({"questions": questions},
                  open(os.path.join(d, "questions.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        index["train" if i < 6 else "test"].append(key)
        print(f"{key}: {sum(len(s) for s in files.values())} 字符, {len(mapping)*4} 函数, 6 题")

    json.dump(index, open(os.path.join(OUT, "_index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("划分：", index)


if __name__ == "__main__":
    main()
