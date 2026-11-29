# -*- coding: utf-8 -*-
"""logutil.py —— 把整个 run 的 stdout/stderr 落到日志文件

用途：每次运行生成 `_logs/run_v<N>_<时间>.log`，包含
  1 运行头（时间、参数、模型、解析器版本）
  2 每个阶段（S3-doc / S3-enum / S3-device / S3-perf / S4-repair / S5-image）的起止与耗时
  3 llm.py 每次调用的 tokens、字符数、耗时
  4 异常栈
"""
import os
import sys
import time


class Tee:
    def __init__(self, path, stream):
        self.path = path
        self.stream = stream
        self.f = open(path, "a", encoding="utf-8")
        self.f.write("")

    def write(self, s):
        self.stream.write(s)
        self.f.write(s)
        self.f.flush()

    def flush(self):
        self.stream.flush()
        self.f.flush()

    def isatty(self):
        return False


_TEES = []
_ORIG = {"out": None, "err": None}


def start_run(version, logdir, argv=None):
    os.makedirs(logdir, exist_ok=True)
    path = os.path.join(logdir, "run_v%d_%s.log" % (version, time.strftime("%Y%m%d_%H%M%S")))
    _ORIG["out"], _ORIG["err"] = sys.stdout, sys.stderr
    _TEES.append(Tee(path, sys.stdout))
    _TEES.append(Tee(path, sys.stderr))
    sys.stdout = _TEES[-2]
    sys.stderr = _TEES[-1]
    print("=" * 78)
    print("[RUN START] %s  version=v%d" % (time.strftime("%Y-%m-%d %H:%M:%S"), version))
    print("[ARGV] %s" % (" ".join(argv) if argv else ""))
    print("[CWD] %s" % os.getcwd())
    print("=" * 78)
    return path


def close():
    print("\n[RUN END] %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    for t in _TEES:
        try:
            t.flush()
            t.f.close()
        except Exception:
            pass
    # 还原原始流，避免解释器退出时 flush 已关闭的 Tee 触发 "Exception ignored"
    if _ORIG["out"] is not None:
        sys.stdout = _ORIG["out"]
    if _ORIG["err"] is not None:
        sys.stderr = _ORIG["err"]


class step:
    """with logutil.step('S3-doc'): ... 打印起止与耗时"""

    def __init__(self, name):
        self.name = name
        self.t0 = None

    def __enter__(self):
        self.t0 = time.time()
        print("\n[STEP START] %s  %s" % (self.name, time.strftime("%H:%M:%S")))
        return self

    def __exit__(self, exc_type, exc, tb):
        dt = time.time() - self.t0
        if exc_type:
            print("[STEP FAIL ] %s  %.1fs  %s: %s" % (self.name, dt, exc_type.__name__, exc))
        else:
            print("[STEP END  ] %s  %.1fs" % (self.name, dt))
        return False
