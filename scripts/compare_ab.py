#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""固定牌山 A/B 配对比较: 读入两份 analyze_paipu.py 的 stats JSON(含 per_game).

差值 CI 用配对 bootstrap: 整场(牌山相同的一对场)重抽样, 统计量 = Σnum/Σden,
差值 = B - A. 场为独立单元, 配对消掉牌运方差.

用法:
    python compare_ab.py stats_a.json stats_b.json [-o ab_compare.json] [--boot 4000]
"""
import argparse
import json
from pathlib import Path

import numpy as np
from analyze_paipu import PROJECT_ROOT, SCHEMA_VERSION, SELFPLAY_RESULTS, analyze, source_path

# (标签, 分子键, 分母键, 显示格式); 分母 None = 每场计数(如局数/场)
METRICS = [
    ('吃次数/局', 'chi', 'kyoku', 'num'),
    ('副露率', 'fulou_players', 'player_kyoku', 'pct'),
    ('立直宣言率(玩家局)', 'riichi', 'player_kyoku', 'pct'),
    ('和牌局率', 'hule_kyoku', 'kyoku', 'pct'),
    ('胡率(玩家局)', 'hule', 'player_kyoku', 'pct'),
    ('铳率(玩家局)', 'fangchong', 'player_kyoku', 'pct'),
    ('平均打点', 'sum_defen', 'hule', 'defen'),
    ('门前清和了占比', 'menzen_hule', 'hule', 'pct'),
    ('门清和牌中平和占比', 'menzen_pinfu', 'menzen_hule', 'pct'),
    ('自摸占比', 'tsumo', 'hule', 'pct'),
    ('流局率', 'liuju', 'kyoku', 'pct'),
    ('局数/场', 'kyoku', None, 'num'),
]


def fmt(x, kind):
    if x is None:
        return '—'
    if kind == 'pct':
        return f"{x:.2%}"
    if kind == 'defen':
        return f"{x:.0f}"
    return f"{x:.3f}"


def arr(pg, key, den):
    if den is None:
        return np.array([g[key] for g in pg], dtype=float), np.ones(len(pg))
    return (np.array([g[key] for g in pg], dtype=float),
            np.array([g[den] for g in pg], dtype=float))


def ratio(n, d):
    ds = d.sum()
    return float(n.sum() / ds) if ds > 0 else None


def paired_result(na, da, nb, db, idx, *, both_unobserved=False):
    va, vb = ratio(na, da), ratio(nb, db)
    diff = vb - va if va is not None and vb is not None else None
    ci = [None, None]
    if diff is not None and not both_unobserved:
        da_boot, db_boot = da[idx].sum(axis=1), db[idx].sum(axis=1)
        valid = (da_boot > 0) & (db_boot > 0)
        if valid.any():
            ra = na[idx].sum(axis=1)[valid] / da_boot[valid]
            rb = nb[idx].sum(axis=1)[valid] / db_boot[valid]
            ci = np.percentile(rb - ra, [2.5, 97.5]).tolist()
    return {'a': va, 'b': vb, 'diff': diff, 'ci95': ci,
            'significant': ci[0] is not None and (ci[0] > 0 or ci[1] < 0)}


def yaku_count(pg, name):
    return np.array([g['yaku'].get(name, 0) for g in pg], dtype=float)


def find_source(filename, summary):
    """解析项目根相对记录，同时兼容早期的 runs/ 和 smoke/ 路径。"""
    src = Path(str(filename).replace('\\', '/'))
    candidates = [src] if src.is_absolute() else [
        PROJECT_ROOT / src, summary.parent / src, src, summary.parent / src.name]
    if src.parent.name == 'runs':
        if src.name in ('paipu_val.json', 'ab_val.json'):
            candidates.append(PROJECT_ROOT / 'data' / 'validation' / src.name)
        elif src.match('paipu_[0-9][0-9].json'):
            candidates.append(PROJECT_ROOT / 'data' / 'paipu' / 'a' / src.name)
        elif src.match('ab_[0-9][0-9].json'):
            candidates.append(PROJECT_ROOT / 'data' / 'paipu' / 'b' / src.name)
    elif src.parent.name == 'smoke' and src.name == 'log.json':
        candidates.append(PROJECT_ROOT / 'data' / 'validation' / 'smoke' / src.name)
    for path in candidates:
        if path.is_file():
            return path
    raise SystemExit(f'旧版摘要 {summary} 对应的牌谱 {filename} 缺失，请用原始分片重新生成。')


def load_stats(filename):
    """旧版统计缺少按玩家去重的信息；使用原始分片恢复计数。"""
    path = Path(filename)
    stats = json.loads(path.read_text(encoding='utf-8'))
    if stats.get('schema_version') == SCHEMA_VERSION:
        return stats
    files = stats.get('source_files')
    if not files:
        raise SystemExit(f'{path} 缺少当前统计字段和原始牌谱路径，请用 analyze_paipu.py 重新生成。')
    games = []
    for f in files:
        src = find_source(f, path)
        games.extend(json.loads(src.read_text(encoding='utf-8')))
    if len(games) != stats.get('games'):
        raise SystemExit(f'{path} 的样本数与原始分片不一致，请用原先选取的场次重新生成。')
    print(f'已从 {len(files)} 个原始分片重算旧版摘要 {path}')
    return analyze(games)


def main():
    ap = argparse.ArgumentParser(description='固定牌山 A/B 配对比较')
    ap.add_argument('stats_a')
    ap.add_argument('stats_b')
    ap.add_argument('-o', '--output', type=Path, default=SELFPLAY_RESULTS / 'ab_compare.json')
    ap.add_argument('--boot', type=int, default=4000)
    args = ap.parse_args()

    if args.boot < 1:
        ap.error('--boot 应为正整数')
    sa = load_stats(args.stats_a)
    sb = load_stats(args.stats_b)
    pa, pb = sa['per_game'], sb['per_game']
    if len(pa) != len(pb):
        raise SystemExit(f"场数不一致: A={len(pa)} B={len(pb)}")
    if not pa:
        raise SystemExit('配对实验需要非空样本')
    ids = [g['opening_id'] for g in pa]
    if None in ids or len(set(ids)) != len(ids):
        raise SystemExit('首局指纹缺失或重复，请检查输入分片是否重复')
    mismatch = sum(1 for x, y in zip(pa, pb) if x['opening_id'] != y['opening_id'])
    print(f"配对场数 {len(pa)}  起家及完整首局配牌指纹不一致 {mismatch}")
    if mismatch:
        raise SystemExit('牌山配对校验失败, 终止')
    print(f"A: 局 {sa['kyoku']} 和了 {sa['hule']}   B: 局 {sb['kyoku']} 和了 {sb['hule']}")
    print()

    rng = np.random.default_rng(20261125)
    idx = rng.integers(0, len(pa), size=(args.boot, len(pa)))
    rows = []
    print(f"{'指标':<14}{'A':>10}{'B':>10}{'B-A':>10}{'95%CI下限':>12}{'95%CI上限':>12}  显著")
    for label, num, den, kind in METRICS:
        row = paired_result(*arr(pa, num, den), *arr(pb, num, den), idx)
        rows.append({'metric': label, **row})
        lo, hi = row['ci95']
        print(f"{label:<14}{fmt(row['a'], kind):>10}{fmt(row['b'], kind):>10}"
              f"{fmt(row['diff'], kind):>10}{fmt(lo, kind):>12}{fmt(hi, kind):>12}"
              f"  {'*' if row['significant'] else ''}")
    print()

    names = sorted({r['name'] for r in sa['yaku']} | {r['name'] for r in sb['yaku']},
                   key=lambda n: (-sum(yaku_count(pa, n)) - sum(yaku_count(pb, n)), n))
    zh = {r['name']: r['zh'] for r in sa['yaku'] + sb['yaku']}
    yrows = []
    print(f"{'役':<12}{'A频率':>9}{'B频率':>9}{'B-A':>9}{'95%CI下限':>11}{'95%CI上限':>11}  显著")
    ha = np.array([g['hule'] for g in pa], dtype=float)
    hb = np.array([g['hule'] for g in pb], dtype=float)
    for name in names:
        na, nb = yaku_count(pa, name), yaku_count(pb, name)
        row = paired_result(na, ha, nb, hb, idx, both_unobserved=not (na.any() or nb.any()))
        yrows.append({'name': name, 'zh': zh.get(name, name),
                      'count_a': int(na.sum()), 'count_b': int(nb.sum()), **row})
        lo, hi = row['ci95']
        print(f"{zh.get(name, name):<12}{fmt(row['a'], 'pct'):>9}{fmt(row['b'], 'pct'):>9}"
              f"{fmt(row['diff'], 'pct'):>9}{fmt(lo, 'pct'):>11}{fmt(hi, 'pct'):>11}"
              f"  {'*' if row['significant'] else ''}")

    out = {'schema_version': SCHEMA_VERSION, 'games': len(pa), 'pair_mismatch': mismatch,
           'pair_check': '起家及完整首局配牌 SHA-256', 'boot': args.boot,
           'ci_method': '整场配对百分位 bootstrap，逐项 95%，未作多重比较校正',
           'metrics': rows, 'yaku': yrows,
           'a_source': source_path(args.stats_a), 'b_source': source_path(args.stats_b)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"\n已写出 {args.output}  (* = 逐项配对 95% 区间不含 0，未作多重比较校正)")


if __name__ == '__main__':
    main()
