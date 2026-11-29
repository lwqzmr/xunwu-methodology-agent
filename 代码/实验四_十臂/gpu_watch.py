# -*- coding: utf-8 -*-
"""gpu_watch.py —— 生成期间采样 GPU 利用率，判断是否真的在显卡上跑"""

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
import subprocess
import threading
import time
import urllib.request

BASE = "http://localhost:1234/v1"
samples = []
stop = False


def watch():
    while not stop:
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5)
            samples.append(out.stdout.strip())
        except Exception:
            pass
        time.sleep(0.8)


th = threading.Thread(target=watch, daemon=True)
th.start()

payload = {
    "model": "qwen2.5-7b-instruct",
    "messages": [{"role": "user", "content": "写一段 400 字左右的科普文字，介绍二维材料。"}],
    "max_tokens": 500,
    "temperature": 0,
}
r = urllib.request.Request(BASE + "/chat/completions",
                           data=json.dumps(payload).encode(),
                           headers={"Content-Type": "application/json"})
t0 = time.time()
with urllib.request.urlopen(r, timeout=600) as resp:
    body = json.loads(resp.read().decode())
dt = time.time() - t0
stop = True
time.sleep(1.2)

u = body.get("usage", {})
ct = u.get("completion_tokens", 0)
pt = u.get("prompt_tokens", 0)
print(f"输出 {ct} tokens / {dt:.1f}s = {ct / dt:.1f} tok/s（输入 {pt}）")
print("GPU 采样（util%, 显存 MiB）：")
for s in samples:
    print("  ", s)
