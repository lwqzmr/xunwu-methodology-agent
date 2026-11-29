import os
# -*- coding: utf-8 -*-
"""探针：验证 deepseek-flash-1017 模型名与读图能力。"""
import base64
import json
import sys
import urllib.error
import urllib.request

KEY = os.environ.get("DEEPSEEK_API_KEY", "")  # 明文密钥已删除，请用环境变量注入
URL = "https://api.deepseek.com/v1/chat/completions"


def post(body, timeout=180):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        URL, data=data,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + KEY},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return -1, "%s: %s" % (type(e).__name__, e)


def text_probe(model):
    body = {"model": model, "messages": [
        {"role": "user", "content": "Reply with JSON only: {\"ok\":true}"}],
        "max_tokens": 50, "temperature": 0}
    st, raw = post(body, 60)
    print("\n=== TEXT model=%s -> HTTP %s" % (model, st))
    print(raw[:800])
    return st, raw


def image_probe(model):
    # 造一张 64x64 白底黑字 'TEST-42' 的图，看模型能否读出
    png = make_test_png()
    b64 = base64.b64encode(png).decode()
    body = {"model": model, "messages": [
        {"role": "user", "content": [
            {"type": "text", "text": "图里写了什么？只回答文字内容。"},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}},
        ]}], "max_tokens": 200, "temperature": 0}
    st, raw = post(body, 120)
    print("\n=== IMAGE model=%s -> HTTP %s" % (model, st))
    print(raw[:1200])
    return st, raw


def make_test_png():
    try:
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (320, 120), "white")
        d = ImageDraw.Draw(img)
        d.text((20, 40), "TEST-42", fill="black")
        import io
        b = io.BytesIO()
        img.save(b, format="PNG")
        return b.getvalue()
    except Exception as e:
        print("PIL missing: %s" % e)
        # 1x1 png fallback (invalid content test)
        return base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


if __name__ == "__main__":
    models = sys.argv[1:] or ["deepseek-flash-1017", "deepseek-flash"]
    for m in models:
        text_probe(m)
    image_probe(models[0])
