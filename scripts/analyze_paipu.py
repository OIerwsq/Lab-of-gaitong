#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统计電脳麻将(kobalab)牌谱: 役频率 + 过程指标, 95% Clopper-Pearson 置信区间.

用法:
    python analyze_paipu.py paipu1.json [paipu2.json ...] [-o stats.json]

口径约定:
  - 役频率分母 = 和了次数(双响一局计 2 次); ドラ/赤ドラ/裏ドラ 不算役.
  - 流し満貫 在引擎中记为 pingju 的一种, 不计入和了, 单独统计.
  - 立直宣言率和副露率均以玩家局为分母，另保留每局宣言数。
  - 门前清和了: 和了者该局无任何 fulou 事件(暗杠不影响门前).
  - 役满识别: hupai[0].fanshu 为字符串 '*'/'**'; 数え役満 = 数值 fanshu>=13.
  - 玩家和了率 = 和了人次 / 玩家局，放铳率 = 放铳玩家局数 / 玩家局，双响去重。
  - 和牌局率 = 至少有一位和了者的局数 / 局数。
  - 平均打点 = Σ和了得点 / 和了次数.
  - 胡率/铳率/平均打点 的 CI 用场级 bootstrap(整场重抽样 B=2000):
    同一局内 4 个玩家局不独立, 不能按 4*局数 做二项 CI.
  - per_game 包含起家和完整首局配牌的指纹，供固定牌山实验核对。
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.stats import binomtest

DORA = {'ドラ', '赤ドラ', '裏ドラ'}
SCHEMA_VERSION = 2
MELD_RANKS = str.maketrans({'0': '5', '+': None, '-': None, '=': None})
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SELFPLAY_RESULTS = PROJECT_ROOT / 'results' / 'selfplay'
REFERENCES = PROJECT_ROOT / 'data' / 'references'

ZH = {
    '立直': '立直', 'ダブル立直': '两立直', '一発': '一发',
    '門前清自摸和': '门前清自摸和',
    '海底摸月': '海底摸月', '河底撈魚': '河底捞鱼',
    '嶺上開花': '岭上开花', '槍槓': '抢杠', '天和': '天和', '地和': '地和',
    '場風 東': '场风东', '場風 南': '场风南', '場風 西': '场风西', '場風 北': '场风北',
    '自風 東': '自风东', '自風 南': '自风南', '自風 西': '自风西', '自風 北': '自风北',
    '翻牌 白': '役牌白', '翻牌 發': '役牌发', '翻牌 中': '役牌中',
    '平和': '平和', '断幺九': '断幺九', '一盃口': '一杯口',
    '三色同順': '三色同顺', '一気通貫': '一气通贯', '混全帯幺九': '混全带幺九',
    '七対子': '七对子', '対々和': '对对和', '三暗刻': '三暗刻', '三槓子': '三杠子',
    '三色同刻': '三色同刻', '混老頭': '混老头', '小三元': '小三元',
    '混一色': '混一色', '純全帯幺九': '纯全带幺九', '二盃口': '二杯口', '清一色': '清一色',
    '国士無双': '国士无双', '国士無双十三面': '国士无双十三面',
    '四暗刻': '四暗刻', '四暗刻単騎': '四暗刻单骑',
    '大三元': '大三元', '大四喜': '大四喜', '小四喜': '小四喜',
    '字一色': '字一色', '緑一色': '绿一色', '清老頭': '清老头', '四槓子': '四杠子',
    '九蓮宝燈': '九莲宝灯', '純正九蓮宝燈': '纯正九莲宝灯',
}

# 参考数据:
# 天凤官方当月役统计 data/references/tenhou_stats.json (parse_tenhou_stats.py 生成),
#   主参照 = 一般桌南喰赤(nt=9), 副参照 = 鳳凰桌南喰赤(nt=169).
# M-League 2025-26 赛季 data/references/mleague_stats.json (gachijan.com 第三方整理, 3013 次和了)
REF_PATH = REFERENCES / 'tenhou_stats.json'
MLEAGUE_PATH = REFERENCES / 'mleague_stats.json'


def source_path(filename):
    """项目内的来源保存为相对项目根目录的路径，外部文件保存绝对路径。"""
    path = Path(filename).resolve()
    if path.is_relative_to(PROJECT_ROOT):
        return path.relative_to(PROJECT_ROOT).as_posix()
    return path.as_posix()


def load_mleague_ref():
    if MLEAGUE_PATH.exists():
        d = json.loads(MLEAGUE_PATH.read_text(encoding='utf-8'))
        return ({k: v / d['total_hule'] for k, v in d['yaku'].items()},
                {'source': d['source'], 'season': d['season'],
                 'total_hule': d['total_hule']})
    return {}, None


MLEAGUE_REF, MLEAGUE_META = load_mleague_ref()
# 引擎役名 -> 天凤役名
ENGINE2TENHOU = {'翻牌 白': '役牌 白', '翻牌 發': '役牌 發', '翻牌 中': '役牌 中',
                 'ダブル立直': '両立直', '国士無双十三面': '国士無双１３面'}


def load_tenhou_ref(table=9):
    if not REF_PATH.exists():
        return {}, {}, None
    data = json.loads(REF_PATH.read_text(encoding='utf-8'))
    refs = {}
    for nt in (9, 169):
        t = data['tables'].get(str(nt))
        if t:
            refs[nt] = ({name: v['pct'] / 100 for name, v in t['yaku'].items()},
                        t)
    main_ref, main_meta = refs.get(table, ({}, None))
    phx_ref, _ = refs.get(169, ({}, None))
    meta = {'updated': data['updated'], 'table': main_meta['label'] if main_meta else None,
            'total_hule': main_meta['total_hule'] if main_meta else None}
    return main_ref, phx_ref, meta


def cp_ci(k, n):
    if n == 0:
        return (0.0, 1.0)
    ci = binomtest(k, n).proportion_ci(confidence_level=0.95, method='exact')
    return (float(ci.low), float(ci.high))


def game_bootstrap_ci(per_game, num_key, den_key, B=2000, seed=20261125):
    """整场重抽样的比率 CI: ratio = Σnum / Σden, 场为独立单元."""
    num = np.array([g[num_key] for g in per_game], dtype=float)
    den = np.array([g[den_key] for g in per_game], dtype=float)
    if not den.sum():
        return [None, None]
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(per_game), size=(B, len(per_game)))
    d = den[idx].sum(axis=1)
    ratios = np.where(d > 0, num[idx].sum(axis=1) / np.where(d > 0, d, 1), np.nan)
    lo, hi = np.nanpercentile(ratios, [2.5, 97.5])
    return [float(lo), float(hi)]


def score_tier(han, fu):
    """本项目采用天凤规则，禁切上满贯，启用累计役满。"""
    if han >= 13:
        return '数え役満'
    if han >= 11:
        return '三倍満'
    if han >= 8:
        return '倍満'
    if han >= 6:
        return '跳満'
    if han >= 5 or fu * 2 ** (han + 2) >= 2000:
        return '満貫'
    return '未満'


def analyze(games, tenhou_ref=None, phoenix_ref=None):
    tenhou_ref = tenhou_ref or {}
    phoenix_ref = phoenix_ref or {}
    s = Counter()
    yaku = Counter()
    pingju_detail = Counter()
    tiers = Counter()
    per_game = []

    for g in games:
        s['games'] += 1
        pg = {'kyoku': 0, 'hule': 0, 'tsumo': 0, 'fangchong': 0, 'sum_defen': 0,
              'riichi': 0, 'fulou_players': 0, 'chi': 0, 'menzen_hule': 0,
              'liuju': 0, 'hule_kyoku': 0, 'menzen_pinfu': 0,
              'yaku': {}, 'baopai0': None, 'opening_id': None}
        for kyoku in g['log']:
            s['kyoku'] += 1
            pg['kyoku'] += 1
            fulou_players = set()
            discarding_losers = set()
            n_hule_kyoku = 0
            for ev in kyoku:
                ((k, v),) = ev.items()
                if k == 'qipai':
                    if pg['opening_id'] is None:
                        pg['baopai0'] = v.get('baopai')
                        opening = json.dumps([g.get('qijia'), v], sort_keys=True,
                                             separators=(',', ':'), ensure_ascii=False)
                        pg['opening_id'] = hashlib.sha256(opening.encode('utf-8')).hexdigest()
                elif k == 'dapai':
                    if str(v.get('p', '')).endswith('*'):
                        s['riichi'] += 1
                        pg['riichi'] += 1
                elif k == 'fulou':
                    fulou_players.add(v['l'])
                    s['fulou_events'] += 1
                    digits = v['m'][1:].translate(MELD_RANKS)
                    if len(digits) == 3 and len(set(digits)) == 3:
                        s['chi_events'] += 1
                        pg['chi'] += 1
                    elif len(digits) == 4:
                        s['gang_events'] += 1
                elif k == 'gang':
                    s['gang_events'] += 1
                elif k == 'hule':
                    n_hule_kyoku += 1
                    s['hule'] += 1
                    s['sum_defen'] += v['defen']
                    pg['hule'] += 1
                    pg['sum_defen'] += v['defen']
                    if v.get('baojia') is None:
                        s['tsumo'] += 1
                        pg['tsumo'] += 1
                    else:
                        discarding_losers.add(v['baojia'])
                    names = [hp['name'] for hp in v['hupai']]
                    if v['l'] not in fulou_players:
                        s['menzen_hule'] += 1
                        pg['menzen_hule'] += 1
                        if '平和' in names:
                            pg['menzen_pinfu'] += 1
                    if '立直' in names or 'ダブル立直' in names:
                        s['riichi_hule'] += 1
                    for hp in v['hupai']:
                        if hp['name'] not in DORA:
                            yaku[hp['name']] += 1
                            pg['yaku'][hp['name']] = pg['yaku'].get(hp['name'], 0) + 1
                    if isinstance(v['hupai'][0]['fanshu'], str):
                        s['yakuman_hule'] += 1
                        s['yakuman_units'] += v.get('damanguan', 1)
                        tiers['役満'] += 1
                    else:
                        han, fu = v['fanshu'], v['fu']
                        tiers[score_tier(han, fu)] += 1
                        if han >= 13:
                            s['kazoe_yakuman'] += 1
                        else:
                            s['sum_han'] += han
                            s['sum_fu'] += fu
                elif k == 'pingju':
                    name = v.get('name') or '荒牌流局'
                    pingju_detail[name] += 1
                    pg['liuju'] += 1
                    if name == '流し満貫':
                        s['nagashi'] += 1
                    else:
                        s['pingju'] += 1
            s['fulou_player_kyoku'] += len(fulou_players)
            pg['fulou_players'] += len(fulou_players)
            s['fangchong'] += len(discarding_losers)
            pg['fangchong'] += len(discarding_losers)
            if n_hule_kyoku:
                s['hule_kyoku'] += 1
                pg['hule_kyoku'] += 1
            if n_hule_kyoku >= 2:
                s['double_ron_kyoku'] += 1
        pg['player_kyoku'] = 4 * pg['kyoku']
        per_game.append(pg)

    n_hule = s['hule']
    n_kyoku = s['kyoku']
    n_normal = n_hule - s['yakuman_hule'] - s['kazoe_yakuman']

    yaku_rows = []
    # 研究关注的役满即使零观测也保留计数及二项工作模型区间。
    tracked_yakuman = ('天和', '地和', '四暗刻', '四暗刻単騎', '国士無双', '国士無双十三面')
    for name in tracked_yakuman:
        yaku.setdefault(name, 0)
    for name, k in yaku.most_common():
        lo, hi = cp_ci(k, n_hule)
        tname = ENGINE2TENHOU.get(name, name)
        yaku_rows.append({
            'name': name, 'zh': ZH.get(name, name), 'count': k,
            'rate': k / n_hule if n_hule else 0.0,
            'ci95': [lo, hi],
            'tenhou_ref': tenhou_ref.get(tname),
            'phoenix_ref': phoenix_ref.get(tname),
            'mleague_ref': MLEAGUE_REF.get(name),
        })

    stats = {
        'schema_version': SCHEMA_VERSION,
        'games': s['games'], 'kyoku': n_kyoku,
        'hule': n_hule, 'tsumo': s['tsumo'], 'ron': n_hule - s['tsumo'],
        'hule_kyoku': s['hule_kyoku'],
        'pingju': s['pingju'], 'nagashi': s['nagashi'],
        'pingju_detail': dict(pingju_detail),
        'double_ron_kyoku': s['double_ron_kyoku'],
        'riichi': s['riichi'], 'riichi_hule': s['riichi_hule'],
        'fulou_events': s['fulou_events'], 'chi_events': s['chi_events'],
        'fangchong': s['fangchong'],
        'fulou_player_kyoku': s['fulou_player_kyoku'],
        'gang_events': s['gang_events'],
        'menzen_hule': s['menzen_hule'],
        'yakuman_hule': s['yakuman_hule'], 'yakuman_units': s['yakuman_units'],
        'kazoe_yakuman': s['kazoe_yakuman'],
        'rates': {
            'hule_per_kyoku': n_hule / n_kyoku if n_kyoku else 0,
            'hule_kyoku_ratio': s['hule_kyoku'] / n_kyoku if n_kyoku else 0,
            'hule_rate_player': n_hule / (4 * n_kyoku) if n_kyoku else 0,
            'fangchong_rate_player': s['fangchong'] / (4 * n_kyoku) if n_kyoku else 0,
            'pingju_per_kyoku': (s['pingju'] + s['nagashi']) / n_kyoku if n_kyoku else 0,
            'riichi_per_kyoku': s['riichi'] / n_kyoku if n_kyoku else 0,
            'riichi_rate_player': s['riichi'] / (4 * n_kyoku) if n_kyoku else 0,
            'fulou_rate': s['fulou_player_kyoku'] / (4 * n_kyoku) if n_kyoku else 0,
            'tsumo_ratio': s['tsumo'] / n_hule if n_hule else 0,
            'menzen_ratio': s['menzen_hule'] / n_hule if n_hule else 0,
            'pinfu_given_menzen': (sum(g['menzen_pinfu'] for g in per_game) / s['menzen_hule']
                                   if s['menzen_hule'] else None),
            'riichi_hule_ratio': s['riichi_hule'] / n_hule if n_hule else 0,
            'mangan_plus_ratio': (n_hule - tiers['未満']) / n_hule if n_hule else 0,
        },
        'avg': {
            'han_non_yakuman': s['sum_han'] / n_normal if n_normal else 0,
            'fu_non_yakuman': s['sum_fu'] / n_normal if n_normal else 0,
            'defen_per_hule': s['sum_defen'] / n_hule if n_hule else 0,
            'kyoku_per_game': n_kyoku / s['games'] if s['games'] else 0,
        },
        'tiers': dict(tiers),
        'yaku': yaku_rows,
        'ci95_game': {
            'hule_rate_player': game_bootstrap_ci(per_game, 'hule', 'player_kyoku'),
            'fangchong_rate_player': game_bootstrap_ci(per_game, 'fangchong', 'player_kyoku'),
            'defen_per_hule': game_bootstrap_ci(per_game, 'sum_defen', 'hule'),
        },
        'per_game': per_game,
    }
    return stats


def print_report(st):
    r, a = st['rates'], st['avg']
    print(f"对局数 {st['games']}  局数 {st['kyoku']}  和了 {st['hule']} "
          f"(自摸 {st['tsumo']} / 荣和 {st['ron']}, 双响局 {st['double_ron_kyoku']})")
    if not st['kyoku']:
        print('输入牌谱没有可统计的局。')
        return
    print(f"流局 {st['pingju']}  流し満貫 {st['nagashi']}  明细: {st['pingju_detail']}")
    print(f"立直宣言 {st['riichi']}  副露事件 {st['fulou_events']}  杠 {st['gang_events']}")
    print()
    print("过程指标:")
    print(f"  和牌局率 {r['hule_kyoku_ratio']:.2%}   流局率 {r['pingju_per_kyoku']:.2%}")
    cg = st['ci95_game']
    print(f"  胡率(玩家局) {r['hule_rate_player']:.2%} "
          f"[{cg['hule_rate_player'][0]:.2%}, {cg['hule_rate_player'][1]:.2%}]   "
          f"铳率(玩家局) {r['fangchong_rate_player']:.2%} "
          f"[{cg['fangchong_rate_player'][0]:.2%}, {cg['fangchong_rate_player'][1]:.2%}]")
    if st['hule']:
        print(f"  平均打点 {a['defen_per_hule']:.0f} "
              f"[{cg['defen_per_hule'][0]:.0f}, {cg['defen_per_hule'][1]:.0f}] "
              f"(场级 bootstrap 95% CI)")
    print(f"  立直宣言率(玩家局) {r['riichi_rate_player']:.2%}   副露率 {r['fulou_rate']:.2%}")
    print(f"  自摸率 {r['tsumo_ratio']:.2%}   门前清和了率 {r['menzen_ratio']:.2%}")
    print(f"  立直和了占比 {r['riichi_hule_ratio']:.2%}   满贯以上占比 {r['mangan_plus_ratio']:.2%}")
    print(f"  平均番数(非役满) {a['han_non_yakuman']:.2f}   "
          f"平均符数 {a['fu_non_yakuman']:.1f}")
    print(f"  平均局数/场 {a['kyoku_per_game']:.2f}")
    print(f"打点分布: {st['tiers']}")
    print(f"役满和了 {st['yakuman_hule']} 次(合计 {st['yakuman_units']} 倍役满), "
          f"数え役満 {st['kazoe_yakuman']} 次")
    print()
    n = st['hule']
    ref = st.get('tenhou_ref_meta') or {}
    ref_desc = (f"天凤{ref.get('table')} {ref.get('updated', '')} "
                f"{ref.get('total_hule')}次和了" if ref.get('table') else '无天凤参照')
    print(f"役频率 (分母 = 和了次数 {n}, 95% Clopper-Pearson CI 假定和了相互独立; 参照: {ref_desc}):")
    print(f"{'役':<12}{'次数':>7}{'频率':>9}{'CI下限':>9}{'CI上限':>9}"
          f"{'天凤参考':>9}{'M-League':>10}")
    for row in st['yaku']:
        t = f"{row['tenhou_ref']:.2%}" if row['tenhou_ref'] is not None else '-'
        m = f"{row['mleague_ref']:.2%}" if row['mleague_ref'] is not None else '-'
        print(f"{row['zh']:<12}{row['count']:>7}{row['rate']:>9.2%}"
              f"{row['ci95'][0]:>9.2%}{row['ci95'][1]:>9.2%}{t:>9}{m:>10}")


def main():
    ap = argparse.ArgumentParser(description='電脳麻将牌谱统计')
    ap.add_argument('files', nargs='+', help='牌谱 JSON(可多个分片)')
    ap.add_argument('-o', '--output', type=Path, default=SELFPLAY_RESULTS / 'paipu_stats.json',
                    help='统计结果输出')
    ap.add_argument('--ref-table', type=int, default=9,
                    help='天凤参照桌别 nt (9=一般南喰赤, 169=鳳凰南喰赤)')
    args = ap.parse_args()

    games = []
    for f in args.files:
        data = json.loads(Path(f).read_text(encoding='utf-8'))
        games.extend(data)
        print(f"读入 {f}: {len(data)} 场")

    tenhou_ref, phoenix_ref, ref_meta = load_tenhou_ref(args.ref_table)
    st = analyze(games, tenhou_ref, phoenix_ref)
    st['source_files'] = [source_path(f) for f in args.files]
    st['tenhou_ref_meta'] = ref_meta
    st['mleague_ref_meta'] = MLEAGUE_META
    print()
    print_report(st)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"\n已写出 {args.output}")


if __name__ == '__main__':
    main()
