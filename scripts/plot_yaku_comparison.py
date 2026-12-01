#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""画 AI自对战 vs 天凤(一般/鳳凰南喰赤) vs M-League 的役频率对比图.

用法: python scripts/plot_yaku_comparison.py 统计结果.json
默认输出到 results/figures/yaku_comparison.png。
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from analyze_paipu import ENGINE2TENHOU, cp_ci

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei']
plt.rcParams['axes.unicode_minus'] = False

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REFERENCES = PROJECT_ROOT / 'data' / 'references'
DEFAULT_OUTPUT = PROJECT_ROOT / 'results' / 'figures' / 'yaku_comparison.png'
ZH = {'立直': '立直', '門前清自摸和': '门前清自摸和', '断幺九': '断幺九', '平和': '平和',
      '一発': '一发', '役牌 白': '役牌白', '役牌 發': '役牌发', '役牌 中': '役牌中',
      '七対子': '七对子', '混一色': '混一色', '三色同順': '三色同顺', '一気通貫': '一气通贯',
      '対々和': '对对和', '三暗刻': '三暗刻', '混全帯幺九': '混全带幺九', '一盃口': '一杯口',
      '清一色': '清一色', '純全帯幺九': '纯全带幺九', '小三元': '小三元', '混老頭': '混老头',
      '二盃口': '二杯口', '三色同刻': '三色同刻', '両立直': '两立直', '嶺上開花': '岭上开花',
      '海底摸月': '海底摸月', '河底撈魚': '河底捞鱼', '四暗刻': '四暗刻', '小四喜': '小四喜'}

ORDER = ['立直', '門前清自摸和', '断幺九', '平和', '一発', '役牌 白', '役牌 發', '役牌 中',
         '七対子', '混一色', '三色同順', '一気通貫', '対々和', '三暗刻', '混全帯幺九',
         '一盃口', '清一色', '純全帯幺九', '小三元', '混老頭', '二盃口', '三色同刻']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stats', help='analyze_paipu.py 输出的 JSON')
    ap.add_argument('-o', '--output', type=Path, default=DEFAULT_OUTPUT)
    args = ap.parse_args()

    st = json.loads(Path(args.stats).read_text(encoding='utf-8'))
    if not st['hule']:
        ap.error('样本中没有和牌，无法估计役频率')
    ai = {ENGINE2TENHOU.get(r['name'], r['name']): r for r in st['yaku']}
    th = json.loads((REFERENCES / 'tenhou_stats.json').read_text(encoding='utf-8'))
    ml = json.loads((REFERENCES / 'mleague_stats.json').read_text(encoding='utf-8'))
    gen = th['tables']['9']['yaku']
    phx = th['tables']['169']['yaku']
    ml_rate = {ENGINE2TENHOU.get(name, name): count / ml['total_hule']
               for name, count in ml['yaku'].items()}

    rows = []
    _, zero_hi = cp_ci(0, st['hule'])
    for name in ORDER:
        a = ai.get(name)
        rows.append({
            'name': name,
            'ai': a['rate'] if a else 0.0,
            'lo': a['ci95'][0] if a else 0.0,
            'hi': a['ci95'][1] if a else zero_hi,
            'gen': gen[name]['pct'] / 100 if name in gen else np.nan,
            'phx': phx[name]['pct'] / 100 if name in phx else np.nan,
            'ml': ml_rate.get(name, np.nan),
        })

    y = np.arange(len(rows))
    h = 0.2
    fig, ax = plt.subplots(figsize=(11, 9))
    sources = [
        ('gen', 1.5, '#ff7f0e', f"天凤一般南喰赤（n={th['tables']['9']['total_hule']:,}）"),
        ('phx', 0.5, '#2ca02c', f"天凤凤凰南喰赤（n={th['tables']['169']['total_hule']:,}）"),
        ('ml', -0.5, '#d62728', f"M League {ml['season']}（n={ml['total_hule']:,}）"),
    ]
    for key, offset, color, label in sources:
        values = np.array([r[key] * 100 for r in rows])
        positions = y + offset * h
        present = np.isfinite(values)
        ax.barh(positions[present], values[present], h, label=label, color=color)
        ax.scatter(np.zeros((~present).sum()), positions[~present], marker='x',
                   color=color, s=18, linewidths=1, clip_on=False, zorder=3)
    ai_vals = [r['ai'] * 100 for r in rows]
    xerr = [[(r['ai'] - r['lo']) * 100 for r in rows],
            [(r['hi'] - r['ai']) * 100 for r in rows]]
    ax.barh(y - 1.5 * h, ai_vals, h, xerr=xerr, capsize=2,
            label=f"电脑自对战南喰赤（n={st['hule']:,}）", color='#1f77b4')

    ax.set_yticks(y)
    ax.set_yticklabels([ZH.get(r['name'], r['name']) for r in rows])
    ax.invert_yaxis()
    ax.set_xlabel('占全部和了次数的比例 (%)')
    ax.set_title('电脑自对战、天凤与 M League 的役种频率\n'
                 f"天凤快照 {th['updated']}　× 表示来源未列该项")
    ax.grid(axis='x', alpha=0.3)
    ax.legend(loc='lower right', fontsize=9)
    fig.text(0.5, 0.01, '误差线为电脑组逐役的 95% Clopper–Pearson 区间，按各次和牌独立近似计算。',
             ha='center', fontsize=9)
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=150)
    plt.close(fig)
    print(f"已保存 {args.output}")

    print("\n电脑自对战与天凤一般桌的役频率差（电脑减天凤，单位为百分点）")
    for r in rows:
        if not np.isfinite(r['gen']):
            continue
        print(f"  {ZH.get(r['name'], r['name']):<8} AI {r['ai']*100:6.2f}% "
              f"[{r['lo']*100:5.2f}, {r['hi']*100:5.2f}]  天凤 {r['gen']*100:6.2f}%  "
              f"差值 {(r['ai']-r['gen'])*100:+6.2f}")


if __name__ == '__main__':
    main()
