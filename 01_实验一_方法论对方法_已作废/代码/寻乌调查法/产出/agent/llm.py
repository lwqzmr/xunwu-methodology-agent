# -*- coding: utf-8 -*-
"""llm.py —— deepseek 客户端：单入口、重试、读图、token 账本

对应前轮发现：
  F11 成本大头是重复摘要 -> 同一 run 内 system 段固定不变，靠前缀缓存省钱；每次调用都记账
  F02 解析器差异 -> 本模块不解析 PDF，字符数由 prep.py 提供并写入流水最后一列
"""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.request

LAST_RAW = {}


class LLMError(RuntimeError):
    pass


def _post(url, headers, body, timeout):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", "replace")


def image_part(png_path):
    with open(png_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}}


class LLM:
    def __init__(self, cfg, ledger_path=None):
        self.cfg = cfg
        self.api = cfg["api"]
        self.run = cfg.get("run", {})
        self.ledger = ledger_path
        self.calls = []
        self._cum = 0

    def _log(self, stage, pin, pout, chars):
        self._cum += pin + pout
        self.calls.append({"stage": stage, "prompt_tokens": pin,
                           "completion_tokens": pout, "chars": chars})
        if not self.ledger:
            return
        os.makedirs(os.path.dirname(os.path.abspath(self.ledger)), exist_ok=True)
        new = not os.path.exists(self.ledger)
        with open(self.ledger, "a", encoding="utf-8-sig", newline="") as f:
            import csv
            w = csv.writer(f)
            if new:
                # F02：字符数进流水（最后一列），用于核对解析器固定后的信息量
                w.writerow(["时间", "阶段", "输入tokens", "输出tokens", "累计", "输入字符数"])
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), stage, pin, pout,
                        self._cum, chars])

    def chat(self, system, user, stage, max_tokens=6000, json_mode=True, images=None, chars=0):
        body = {
            "model": self.api["model"],
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": self._content(user, images)},
            ],
            "temperature": self.run.get("temperature", 0.0),
            "max_tokens": max_tokens,
            "stream": False,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Content-Type": "application/json",
                   "Authorization": "Bearer " + self.api["api_key"]}

        last_err = None
        mt = max_tokens
        t0 = time.time()
        print("[CALL] %-24s start  model=%s max_tokens=%d images=%d chars=%d"
              % (stage, self.api["model"], mt, len(images or []), chars))
        for attempt in range(self.api.get("max_retries", 3) + 1):
            body["max_tokens"] = mt
            try:
                status, raw = _post(self.api["base_url"], headers, body,
                                    self.api.get("timeout", 180))
                obj = json.loads(raw)
                choice = obj["choices"][0]
                text = choice["message"]["content"]
                usage = obj.get("usage", {}) or {}
                pin = usage.get("prompt_tokens", 0)
                pout = usage.get("completion_tokens", 0)
                self._log(stage, pin, pout, chars)
                LAST_RAW[stage] = raw
                print("[CALL] %-24s done   %.1fs in=%d out=%d finish=%s"
                      % (stage, time.time() - t0, pin, pout, choice.get("finish_reason")))
                if choice.get("finish_reason") == "length":
                    print("[WARN] %s 被 max_tokens 截断（%d）" % (stage, mt))
                if not (text or "").strip() and attempt < self.api.get("max_retries", 3):
                    mt = min(int(mt * 1.8), 20000)
                    print("[WARN] %s 空响应，放宽到 %d 重试" % (stage, mt))
                    continue
                return text
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", "replace")
                last_err = "HTTP %s %s" % (e.code, raw[:500])
                print("[ERR ] %-24s HTTP %s %s" % (stage, e.code, raw[:300]))
                if e.code in (429, 500, 502, 503, 504) and attempt < self.api.get("max_retries", 3):
                    time.sleep(2 ** attempt)
                    continue
                raise LLMError(last_err)
            except Exception as e:
                last_err = "%s %s" % (type(e).__name__, e)
                print("[ERR ] %-24s %s" % (stage, last_err[:300]))
                if attempt < self.api.get("max_retries", 3):
                    time.sleep(2 ** attempt)
                    continue
                raise LLMError(last_err)
        raise LLMError(last_err or "unknown")

    def _content(self, user, images):
        if not images:
            return user
        parts = [{"type": "text", "text": user}]
        for p in images:
            parts.append(image_part(p))
        return parts

    def summary(self):
        pin = sum(c["prompt_tokens"] for c in self.calls)
        pout = sum(c["completion_tokens"] for c in self.calls)
        return {"calls": len(self.calls), "prompt_tokens": pin,
                "completion_tokens": pout, "total_tokens": pin + pout}


def parse_json(text):
    if not text:
        raise ValueError("empty response")
    s = text.strip()
    s = re.sub(r"^```(?:json)?", "", s).strip()
    s = re.sub(r"```$", "", s).strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    starts = [i for i in (s.find("{"), s.find("[")) if i >= 0]
    if not starts:
        raise ValueError("no json: " + s[:150])
    start = min(starts)
    dec = json.JSONDecoder()
    for i in range(start, len(s)):
        if s[i] in "{[":
            try:
                obj, _ = dec.raw_decode(s[i:])
                return obj
            except Exception:
                continue
    raise ValueError("unbalanced json: " + s[:150])
