# -*- coding: utf-8 -*-
"""probe_local.py —— 探测 LM Studio 本地模型的真实能力边界"""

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
import time
import urllib.request

BASE = "http://localhost:1234/v1"


def req(path, payload=None, timeout=600):
    url = BASE + path
    data = json.dumps(payload).encode() if payload else None
    r = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        body = json.loads(resp.read().decode())
    return body, time.time() - t0


def main():
    models, _ = req("/models")
    print("模型列表：")
    for m in models.get("data", []):
        print("  -", m.get("id"))

    mid = models["data"][0]["id"]

    # 1) 短问 + 测速
    print("\n[1] 短问测速")
    body, dt = req("/chat/completions", {
        "model": mid,
        "messages": [{"role": "user", "content": "用一句话说明什么是二重积分。"}],
        "max_tokens": 200,
        "temperature": 0,
    })
    u = body.get("usage", {})
    ct = u.get("completion_tokens", 0)
    print(f"  耗时 {dt:.1f}s  输出 {ct} tokens  → {ct / dt:.1f} tok/s")
    print("  回答：", body["choices"][0]["message"]["content"][:120].replace("\n", " "))

    # 2) 长上下文：构造 ~24k 字符的填充 + 结尾埋一个事实
    print("\n[2] 长上下文 + 末尾埋点（查 lost-in-the-middle）")
    filler = "这是无关的填充文本，用于占位。" * 900
    needle = "【关键事实】该器件的响应度为 3141 A/W。"
    prompt = filler + "\n" + needle + "\n" + filler[:2000] + "\n\n问：该器件的响应度是多少？只回答数字。"
    print(f"  输入约 {len(prompt)} 字符")
    try:
        body, dt = req("/chat/completions", {
            "model": mid,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 100,
            "temperature": 0,
        })
        u = body.get("usage", {})
        print(f"  耗时 {dt:.1f}s  输入 {u.get('prompt_tokens')} 输出 {u.get('completion_tokens')} tokens")
        print("  回答：", body["choices"][0]["message"]["content"][:150].replace("\n", " "))
    except Exception as e:
        print("  失败：", type(e).__name__, e)

    # 3) JSON 合规性
    print("\n[3] JSON 输出合规性")
    body, dt = req("/chat/completions", {
        "model": mid,
        "messages": [
            {"role": "system", "content": "你只输出 JSON，不要任何解释。"},
            {"role": "user", "content": '输出一个 JSON 对象，含三个键：a(整数 1)、b(字符串 "x")、c(数组 [1,2,3])。'},
        ],
        "max_tokens": 300,
        "temperature": 0,
    })
    txt = body["choices"][0]["message"]["content"]
    print(f"  耗时 {dt:.1f}s")
    print("  原始输出：", txt[:300].replace("\n", " "))
    try:
        s = txt[txt.index("{"): txt.rindex("}") + 1]
        json.loads(s)
        print("  → JSON 可解析")
    except Exception as e:
        print("  → JSON 解析失败：", e)

    # 4) 32k 上限探测
    print("\n[4] 32k 上下文上限探测")
    big = "填充。" * 11000  # 约 33k 字符
    try:
        body, dt = req("/chat/completions", {
            "model": mid,
            "messages": [{"role": "user", "content": big + "\n回答：好"}],
            "max_tokens": 20,
            "temperature": 0,
        }, timeout=900)
        u = body.get("usage", {})
        print(f"  通过。输入 {u.get('prompt_tokens')} tokens，耗时 {dt:.1f}s")
    except Exception as e:
        print("  失败：", type(e).__name__, str(e)[:300])


if __name__ == "__main__":
    main()
