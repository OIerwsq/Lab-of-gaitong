#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从同目录下的 prof.js 和 yaku.js 解析天凤官方役统计，写出 tenhou_stats.json。

数据来源: https://tenhou.net/sc/prof.html (每月重置, 抓取时为当月数据)
nt = 桌别码|模式码: 桌别 0一般/128上級/32特上/160鳳凰;
模式 1東喰赤/3東喰/7東/9南喰赤/11南喰/15南/17三東喰赤/25三南喰赤.
行格式: [YD[i], 割合%, 飜, 複合飜, %*飜, %*複] —— 取第1列(割合%)为役频率.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
TAKU = {0: '一般', 1: '上級', 2: '特上', 3: '鳳凰'}
MODE = {1: '東喰赤', 3: '東喰', 5: '東赤', 7: '東',
        9: '南喰赤', 11: '南喰', 13: '南赤', 15: '南'}


def label(nt):
    if nt in (0, 16):
        return '役満/四人' if nt == 0 else '役満/三人'
    taku = TAKU[((nt & 0x20) >> 4) | ((nt & 0x80) >> 7)]
    s = taku + MODE.get(nt & 0x0F, f'?{nt & 0x0F}')
    return ('三' + s) if nt & 0x10 else s


def main():
    yaku_js = (HERE / 'yaku.js').read_text(encoding='utf-8')
    names = re.findall(r'"([^"]+)"', yaku_js)

    prof_js = (HERE / 'prof.js').read_text(encoding='utf-8')
    updated = re.search(r'updated="([^"]+)"', prof_js).group(1)
    totals = {int(k): int(v) for k, v in re.findall(r'total\[(\d+)\]=(\d+)', prof_js)}

    tables = {}
    for nt, body in re.findall(r'prof\[(\d+)\]=(\[\[.*?\]\]);', prof_js, re.S):
        nt = int(nt)
        rows = re.findall(
            r"\[YD\[(\d+)\],'([^']*)','([^']*)','([^']*)','([^']*)','([^']*)'\]",
            body)
        yaku = {}
        for i, pct, han, fukugo, pct_han, pct_fuku in rows:
            yaku[names[int(i)]] = {
                'pct': float(pct), 'avg_han': float(han),
                'avg_fukugo_han': float(fukugo),
            }
        tables[nt] = {'label': label(nt), 'total_hule': totals.get(nt),
                      'yaku': yaku}

    out = {'source': 'https://tenhou.net/sc/prof.html', 'updated': updated,
           'tables': tables}
    (HERE / 'tenhou_stats.json').write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')

    print(f"updated: {updated}")
    for nt in sorted(tables):
        t = tables[nt]
        print(f"  nt={nt:>3} {t['label']:<8} 和了数 {t['total_hule']}")
    for nt in (1, 9, 169):
        if nt not in tables:
            continue
        t = tables[nt]
        print(f"\n{t['label']} (和了 {t['total_hule']}):")
        for name in ['立直', '断幺九', '平和', '七対子', '門前清自摸和', '一発',
                     '混一色', '対々和', '三暗刻', '一気通貫', '三色同順', '清一色']:
            if name in t['yaku']:
                print(f"  {name:<8} {t['yaku'][name]['pct']:.2f}%")


if __name__ == '__main__':
    main()
