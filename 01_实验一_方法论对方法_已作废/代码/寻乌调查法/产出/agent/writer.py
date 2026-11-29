# -*- coding: utf-8 -*-
"""writer.py —— 按 schema 的表头写 xlsx（三 sheet，表头不改）"""
import os
import zipfile

import openpyxl
from openpyxl.styles import Font, Alignment
from openpyxl.utils import get_column_letter

import schema
import validate


def _cell_value(field, v, missing):
    if validate.is_empty(v):
        return missing
    if field in schema.NUMERIC and isinstance(v, (int, float)):
        return v
    return str(v)


def _normalize_workbook_xml(path):
    """openpyxl 3.1.5 会把 xmlns:r 写在每个 <sheet> 的 name 前，导致按 '<sheet name=' 读表名的
    校验器读不到（返回 []）。把 r 命名空间提到 workbook 根，sheet 上只留 name/sheetId/state/r:id。"""
    ns = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/workbook.xml":
                s = data.decode("utf-8")
                head = s.split(">", 1)[0]
                if ns not in head:
                    s = s.replace("<workbook ", "<workbook %s " % ns, 1)
                s = s.replace("<sheet %s " % ns, "<sheet ")
                data = s.encode("utf-8")
            zout.writestr(item, data)
    os.replace(tmp, path)
    return path


def write(out_path, doc_rows, device_rows, perf_rows, missing_token=validate.MISSING_IN_TEXT):
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    wb = openpyxl.Workbook()
    sheets = [
        ("文献表", schema.DOC_FIELDS, doc_rows),
        ("器件表", schema.DEVICE_FIELDS, device_rows),
        ("性能表", schema.PERF_FIELDS, perf_rows),
    ]
    for si, (name, fields, rows) in enumerate(sheets):
        ws = wb.active if si == 0 else wb.create_sheet()
        ws.title = name
        ws.append(fields)
        for c in ws[1]:
            c.font = Font(bold=True)
            c.alignment = Alignment(horizontal="center")
        for r in rows:
            ws.append([_cell_value(f, r.get(f), missing_token) for f in fields])
        # 列宽
        for ci, f in enumerate(fields, 1):
            width = max(8, min(42, len(f) * 2 + 4))
            ws.column_dimensions[get_column_letter(ci)].width = width
        ws.freeze_panes = "A2"
        ws.row_dimensions[1].height = 28
    wb.save(out_path)
    _normalize_workbook_xml(out_path)
    return out_path
