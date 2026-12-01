# -*- coding: utf-8 -*-
"""天和概率的蒙特卡洛模拟：每次从 136 张牌中不放回随机抽 14 张，判断是否和牌。

用法: python scripts/tenhou_sim.py [--n 1000000] [--seed 42] [-o PATH]
默认输出到 results/tenhou/tenhou_sim_latest.json。
"""
import argparse
import json
import random
import time
from datetime import datetime
from pathlib import Path

from scipy.stats import binomtest

DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "results" / "tenhou" / "tenhou_sim_latest.json"

# 牌种编号 0..33: 0-8 万, 9-17 索, 18-26 筒, 27-33 字(東南西北白發中)
# 实体牌编号 0..135: 牌种 = 实体牌 // 4
ORPHANS = (0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33)
THEORY_P = 12859078207674 / 4250305029168216000  # 来自 tenhou_count.py


def mentsu_ok(cnt):
    """剩余牌能否全部拆成面子（刻子/顺子）。"""
    for i in range(34):
        if cnt[i]:
            break
    else:
        return True
    if cnt[i] >= 3:  # 刻子
        cnt[i] -= 3
        ok = mentsu_ok(cnt)
        cnt[i] += 3
        if ok:
            return True
    if i < 27 and i % 9 < 7 and cnt[i + 1] and cnt[i + 2]:  # 顺子(不跨花色)
        cnt[i] -= 1; cnt[i + 1] -= 1; cnt[i + 2] -= 1
        ok = mentsu_ok(cnt)
        cnt[i] += 1; cnt[i + 1] += 1; cnt[i + 2] += 1
        if ok:
            return True
    return False


def agari_type(cnt):
    """返回 'chiitoi' / 'kokushi' / 'standard' / None。一手牌只计一次。"""
    if sum(1 for c in cnt if c == 2) == 7:  # 七对子(4张同种不算两对)
        return "chiitoi"
    if all(cnt[i] for i in ORPHANS) and sum(cnt[i] for i in ORPHANS) == 14:
        return "kokushi"  # 国士无双
    for i in range(34):  # 一般型: 枚举雀头
        if cnt[i] >= 2:
            cnt[i] -= 2
            ok = mentsu_ok(cnt)
            cnt[i] += 2
            if ok:
                return "standard"
    return None


def hand_from_kinds(spec):
    """spec: {牌种: 张数} -> 34 维计数向量（自检用）。"""
    cnt = [0] * 34
    for k, v in spec.items():
        cnt[k] = v
    return cnt


def self_test():
    cases = [
        ({0: 3, 1: 3, 2: 3, 3: 3, 4: 2}, "standard"),          # 11122233344455m
        ({0: 2, 8: 2, 9: 2, 17: 2, 18: 2, 26: 2, 27: 2}, "chiitoi"),
        ({i: 1 for i in ORPHANS} | {0: 2}, "kokushi"),          # 国士+重复1m
        ({0: 2, 1: 2, 2: 2, 3: 2, 4: 2, 5: 2, 6: 2}, "chiitoi"),  # 两杯口型七对子
        ({0: 4, 1: 4, 2: 4, 3: 2}, "standard"),                 # 11112222333344m 非七对子
        ({0: 3, 1: 3, 2: 3, 18: 1, 19: 1, 20: 1, 27: 2}, "standard"),  # 含111222333歧义拆法
        ({0: 1, 2: 1, 4: 1, 6: 1, 8: 1, 9: 1, 11: 1, 13: 1, 15: 1, 17: 1,
          18: 1, 20: 1, 22: 1, 24: 1}, None),                   # 无雀头, 不和
        ({0: 1, 1: 1, 2: 1, 3: 1, 4: 1, 5: 1, 6: 1, 7: 1, 8: 1,
          9: 1, 10: 1, 11: 1, 12: 1, 13: 1}, None),             # 123456789m12345s 无雀头
    ]
    for spec, expect in cases:
        got = agari_type(hand_from_kinds(spec))
        assert got == expect, f"{spec}: 期望 {expect}, 得到 {got}"
    print(f"自检通过 ({len(cases)} 组牌型)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1_000_000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT)
    args = ap.parse_args()
    if args.n <= 0:
        ap.error("--n 必须是正整数")

    self_test()
    rng = random.Random(args.seed)
    sample = rng.sample
    hits = {"standard": 0, "chiitoi": 0, "kokushi": 0}
    t0 = time.perf_counter()
    for k in range(1, args.n + 1):
        cnt = [0] * 34
        for tile in sample(range(136), 14):
            cnt[tile >> 2] += 1
        typ = agari_type(cnt)
        if typ:
            hits[typ] += 1
        if k % 200_000 == 0:
            print(f"  {k:>9,} 次  累计和牌 {sum(hits.values())}  "
                  f"({time.perf_counter() - t0:.1f}s)")
    elapsed = time.perf_counter() - t0

    n = args.n
    k = sum(hits.values())
    p_hat = k / n
    ci = binomtest(k, n).proportion_ci(0.95, method="exact")  # Clopper-Pearson
    result = {
        "n": n, "seed": args.seed, "hits": hits, "total_hits": k,
        "p_hat": p_hat, "ci95_low": ci.low, "ci95_high": ci.high,
        "theory_p": THEORY_P, "theory_expected_hits": THEORY_P * n,
        "theory_in_ci": ci.low <= THEORY_P <= ci.high,
        "elapsed_sec": elapsed, "time": datetime.now().isoformat(timespec="seconds"),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n模拟次数      : {n:,}")
    print(f"和牌次数      : {k}  {hits}")
    print(f"频率估计 p̂    : {p_hat:.3e}" + (f"  ≈ 1/{1 / p_hat:,.0f}" if k else ""))
    print(f"95% 精确置信区间: [{ci.low:.3e}, {ci.high:.3e}] (Clopper-Pearson)")
    print(f"理论值        : {THEORY_P:.3e}  ≈ 1/330,530")
    print(f"理论期望命中  : {THEORY_P * n:.2f} 次")
    print(f"理论值在区间内: {'是' if result['theory_in_ci'] else '否'}")
    print(f"耗时          : {elapsed:.1f}s")
    print(f"结果文件      : {args.output}")


if __name__ == "__main__":
    main()
