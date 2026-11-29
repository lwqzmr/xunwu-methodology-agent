# -*- coding: utf-8 -*-
"""config_loader.py —— 读 config.json"""
import json


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)
