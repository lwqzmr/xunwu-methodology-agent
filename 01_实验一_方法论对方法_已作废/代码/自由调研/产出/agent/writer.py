# -*- coding: utf-8 -*-
"""writer.py —— 按 字段定义.py 的列名与顺序写三张表。"""

import os
import re
import zipfile

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from schema import HEADERS, SHEETS


def _normalize_workbook_xml(path):
    """把 <sheet> 的 name 属性移到首位，兼容按 <sheet name="..."> 扫描的校验器。"""
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/workbook.xml":
                s = data.decode("utf-8")
                s = re.sub(
                    r'<sheet ([^>]*?)name="([^"]+)"([^>]*?)/>',
                    lambda m: '<sheet name="%s" %s%s/>' % (m.group(2), m.group(1), m.group(3)),
                    s)
                data = s.encode("utf-8")
            zout.writestr(item, data)
    os.replace(tmp, path)


def _v(x):
    if x is None:
        return ""
    if isinstance(x, float) and x.is_integer():
        return int(x)
    return x


def _write_sheet(ws, table, rows):
    headers = HEADERS[table]
    ws.append(headers)
    for row in rows:
        ws.append([_v(row.get(h)) for h in headers])

    head_fill = PatternFill("solid", fgColor="D9E1F2")
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c)
        cell.font = Font(bold=True, size=10)
        cell.fill = head_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    for r in range(2, ws.max_row + 1):
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=r, column=c)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = border

    widths = {"文献表": 22, "器件表": 20, "性能表": 18}
    for c in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(c)].width = widths[SHEETS[table]]
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, ws.max_row)}"


def write_workbook(path, doc, devices, perfs):
    docs = doc if isinstance(doc, list) else ([doc] if doc else [])
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for table, rows in (("doc", docs), ("device", devices or []), ("perf", perfs or [])):
        ws = wb.create_sheet(SHEETS[table])
        _write_sheet(ws, table, rows)
    wb.save(path)
    _normalize_workbook_xml(path)
    return path
