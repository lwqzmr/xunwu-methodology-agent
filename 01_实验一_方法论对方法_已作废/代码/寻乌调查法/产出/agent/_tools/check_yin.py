# -*- coding: utf-8 -*-
"""check_yin.py —— 对 03-Yin结果.xlsx 做 10 个核对面自动核对"""
import os
import sys

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
BOOK = os.path.join(HERE, "..", "..", "03-Yin结果.xlsx")


def rows(wb, name):
    ws = wb[name]
    h = [c.value for c in ws[1]]
    return [dict(zip(h, r)) for r in ws.iter_rows(min_row=2, values_only=True)]


def main():
    wb = openpyxl.load_workbook(os.path.abspath(BOOK))
    D = rows(wb, "文献表")[0]
    V = rows(wb, "器件表")
    P = rows(wb, "性能表")
    checks = []

    def add(no, item, ok, got):
        checks.append((no, item, bool(ok), got))

    add(1, "DOI", D.get("DOI") == "10.1021/nn2024557", D.get("DOI"))
    add(2, "期刊/年份", D.get("期刊") == "ACS Nano" and str(D.get("年份")) == "2012",
        "%s / %s" % (D.get("期刊"), D.get("年份")))
    add(3, "第一作者/通讯/单位",
        "Zongyou Yin" in str(D.get("第一作者")) and "Hua Zhang" in str(D.get("通讯作者/课题组"))
        and "Nanyang Technological University" in str(D.get("通讯作者/课题组")),
        str(D.get("通讯作者/课题组"))[:80])
    v = next((x for x in V if x.get("器件编号") == "D01"), {})
    add(4, "吸光层/层数/厚度",
        "MoS" in str(v.get("吸光层材料")) and v.get("层数") == "单层" and abs(float(v.get("厚度_nm")) - 0.8) < 1e-6,
        "%s / %s / %s nm" % (v.get("吸光层材料"), v.get("层数"), v.get("厚度_nm")))
    add(5, "沟道 L/W", abs(float(v.get("沟道长度_μm")) - 2.1) < 1e-6 and
        abs(float(v.get("沟道宽度_μm")) - 2.6) < 1e-6,
        "%s / %s μm" % (v.get("沟道长度_μm"), v.get("沟道宽度_μm")))
    add(6, "电极/衬底/介质",
        "Ti/Au" in str(v.get("电极材料")) and "3 nm" in str(v.get("电极材料")) and
        "50 nm" in str(v.get("电极材料")) and v.get("衬底") == "SiO₂/Si" and
        v.get("栅介质") == "SiO₂",
        "%s / %s / %s" % (v.get("电极材料"), v.get("衬底"), v.get("栅介质")))
    p_best = next((x for x in P if x.get("是否文中最优值") == "文中最优值"), {})
    add(7, "最优响应度与条件",
        abs(float(p_best.get("响应度_A/W")) - 0.0075) < 1e-9 and
        "80 μW" in str(p_best.get("原文光功率表述")) and
        abs(float(p_best.get("栅压Vg_V")) - 50) < 1e-9 and
        abs(float(p_best.get("偏压Vds_V")) - 1) < 1e-9,
        "R=%s A/W, P=%s, Vg=%s, Vds=%s" % (p_best.get("响应度_A/W"), p_best.get("原文光功率表述"),
                                          p_best.get("栅压Vg_V"), p_best.get("偏压Vds_V")))
    p_zero = next((x for x in P if str(x.get("栅压Vg_V")) == "0"), {})
    add(8, "零栅压响应度", abs(float(p_zero.get("响应度_A/W")) - 0.00042) < 1e-12,
        "%s A/W" % p_zero.get("响应度_A/W"))
    p_time = next((x for x in P if isinstance(x.get("上升时间_μs"), (int, float))), {})
    add(9, "波长/开关时间",
        abs(float(p_best.get("波长_nm")) - 550) < 1e-9 and
        abs(float(p_time.get("上升时间_μs")) - 50000) < 1e-6 and
        abs(float(p_time.get("下降时间_μs")) - 50000) < 1e-6,
        "%s nm / %s μs" % (p_best.get("波长_nm"), p_time.get("上升时间_μs")))
    add(10, "带隙/类型/器件类型/机制",
        abs(float(v.get("带隙_eV")) - 1.83) < 1e-9 and v.get("带隙类型") == "直接" and
        v.get("器件类型") == "光晶体管(三端)" and v.get("工作机制") == "光电导效应",
        "%s eV / %s / %s / %s" % (v.get("带隙_eV"), v.get("带隙类型"),
                                  v.get("器件类型"), v.get("工作机制")))

    ok_n = 0
    for no, item, ok, got in checks:
        print("%2d  %-4s %-22s %s" % (no, "PASS" if ok else "FAIL", item, got))
        ok_n += 1 if ok else 0
    print("\n%d/%d PASS" % (ok_n, len(checks)))
    return 0 if ok_n == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
