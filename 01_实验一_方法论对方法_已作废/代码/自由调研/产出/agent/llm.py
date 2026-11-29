# -*- coding: utf-8 -*-
"""llm.py —— DeepSeek 客户端：单入口、带重试、记录每次 usage、稳健解析 JSON。

对应前轮发现：
- F04：推理 token 计入 completion；空响应时自动放宽 max_tokens 再试一次。
- F10：system 段恒定不变，变量内容放最后，命中前缀缓存。
"""

import base64
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime


class LLMError(RuntimeError):
    pass


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _post(url, headers, body, timeout):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", "replace")


def _image_part(path):
    ext = "png"
    if str(path).lower().endswith(".jpg") or str(path).lower().endswith(".jpeg"):
        ext = "jpeg"
    b = base64.b64encode(open(path, "rb").read()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:image/{ext};base64,{b}"}}


def chat(system, user, cfg, max_tokens, tag="call", json_mode=True,
         images=None, usage_log=None, temperature=None):
    """一次 chat completion。images 为本地图片路径列表（可选）。"""
    api = cfg["api"]
    run = cfg.get("run", {})
    model = api["model"]
    temp = run.get("temperature", 0.0) if temperature is None else temperature

    if images:
        content = [{"type": "text", "text": user}]
        for p in images:
            content.append(_image_part(p))
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": content},
        ]
    else:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

    body = {
        "model": model,
        "messages": messages,
        "temperature": temp,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + api["api_key"],
    }

    last_err = None
    mt = max_tokens
    retries = api.get("max_retries", 3)
    for attempt in range(retries + 1):
        body["max_tokens"] = mt
        t0 = time.time()
        try:
            status, raw = _post(api["base_url"], headers, body, api.get("timeout", 180))
            obj = json.loads(raw)
            choice = obj["choices"][0]
            msg = choice["message"]
            text = msg.get("content") or ""
            usage = obj.get("usage", {}) or {}
            finish = choice.get("finish_reason")
            rec = {
                "time": _now(),
                "tag": tag,
                "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                "completion_tokens": int(usage.get("completion_tokens", 0)),
                "reasoning_tokens": int((usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)),
                "cached_tokens": int(usage.get("prompt_cache_hit_tokens", 0)),
                "model_returned": obj.get("model"),
                "finish_reason": finish,
                "elapsed_s": round(time.time() - t0, 1),
                "images": len(images or []),
            }
            if usage_log is not None:
                usage_log.append(rec)
            print("[LLM] %-28s in=%5d out=%5d (reason=%4d, cache=%4d) %5.1fs finish=%s"
                  % (tag, rec["prompt_tokens"], rec["completion_tokens"],
                     rec["reasoning_tokens"], rec["cached_tokens"], rec["elapsed_s"], finish))
            if finish == "length":
                print("[WARN] %s 输出被 max_tokens 截断（%d）" % (tag, mt))
            if finish == "length" and attempt < retries:
                new_mt = min(int(mt * 1.8), 16000)
                print("[WARN] %s 输出被 max_tokens 截断（%d），放宽到 %d 重试" % (tag, mt, new_mt))
                mt = new_mt
                continue
            if not text.strip() and attempt < retries:
                new_mt = min(int(mt * 1.8), 16000)
                print("[WARN] %s 空响应（推理吃满上限 %d），放宽到 %d 重试" % (tag, mt, new_mt))
                mt = new_mt
                continue
            return text
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            last_err = "HTTP %s %s" % (e.code, raw[:400])
            print("[ERR] %s %s" % (tag, last_err))
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 ** attempt)
                continue
            raise LLMError(last_err)
        except Exception as e:
            last_err = "%s %s" % (type(e).__name__, e)
            print("[ERR] %s %s" % (tag, last_err))
            if attempt < retries:
                time.sleep(2 ** attempt)
                continue
            raise LLMError(last_err)
    raise LLMError(last_err or "unknown")


def parse_json(text):
    """从模型输出里取出 JSON；失败抛 ValueError。"""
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
        raise ValueError("no json in response: " + s[:160])
    start = min(starts)
    for end in range(len(s), start, -1):
        chunk = s[start:end]
        try:
            return json.loads(chunk)
        except Exception:
            continue
    raise ValueError("unbalanced json: " + s[:160])


def usage_summary(log):
    return {
        "calls": len(log),
        "prompt_tokens": sum(u["prompt_tokens"] for u in log),
        "completion_tokens": sum(u["completion_tokens"] for u in log),
        "reasoning_tokens": sum(u.get("reasoning_tokens", 0) for u in log),
        "cached_tokens": sum(u.get("cached_tokens", 0) for u in log),
        "total_tokens": sum(u["prompt_tokens"] + u["completion_tokens"] for u in log),
    }


def dump_usage(path, log, meta=None):
    payload = {"meta": meta or {}, "per_call": log, "summary": usage_summary(log)}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
