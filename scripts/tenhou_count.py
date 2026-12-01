# -*- coding: utf-8 -*-
"""天和概率的精确计数（天凤规则：136 张牌，庄家起手 14 张）。

方法：按 万/索/筒/字 四组分解。每组张数 t 只能取
{0,2,3,5,6,8,9,11,12,14}（= 3*面子数 + 2*是否含雀头）。
对每个 t，枚举该组所有"可分解为面子(+雀头)"的牌型多重集，
每种牌型按实体牌选法 prod C(4, c_i) 加权。按多重集枚举保证
一般型内部不重复计数（如 111222333 只算一次）。
最后：总数 = 一般型 + 七对子 + 国士无双 - (七对子 ∩ 一般型)。
重叠部分即"两杯口+雀头"型（如 11223344556677m），单独精确计数。

验证目标（tomohxx 麻将算法书）：
    12859078207674 / 4250305029168216000 ≈ 1/330530
"""
from math import comb, prod
from fractions import Fraction
from functools import lru_cache
from itertools import product

VALID_T = (0, 2, 3, 5, 6, 8, 9, 11, 12, 14)
C4 = [comb(4, k) for k in range(5)]  # 每种牌 4 张实体牌，取 k 张的选法


def can_form(counts, need_pair, shuntsu_only=False, allow_shuntsu=True):
    """counts 能否分解为若干面子(+一个雀头)。shuntsu_only=True 时只允许顺子；
    allow_shuntsu=False 用于字牌（字牌不能组顺子）。"""
    @lru_cache(maxsize=None)
    def rec(cs, pair):
        i = next((k for k, c in enumerate(cs) if c > 0), None)
        if i is None:
            return not pair
        c = list(cs)
        if pair and c[i] >= 2:  # 若最小牌是雀头，在这一分支消去两张
            c[i] -= 2
            if rec(tuple(c), False):
                return True
            c[i] += 2
        if not shuntsu_only and c[i] >= 3:  # 刻子
            c[i] -= 3
            if rec(tuple(c), pair):
                return True
            c[i] += 3
        if allow_shuntsu and i + 2 < len(c) and c[i] >= 1 and c[i + 1] >= 1 and c[i + 2] >= 1:  # 顺子
            c[i] -= 1; c[i + 1] -= 1; c[i + 2] -= 1
            if rec(tuple(c), pair):
                return True
        return False
    return rec(tuple(counts), need_pair)


def suit_table(n_ranks, shuntsu_only=False, max_count=4, allow_shuntsu=True,
               even_counts=False):
    """返回 {(t, 是否含雀头): (牌型种数, 实体牌加权计数)}。
    even_counts=True 时每种牌只取 0 或 2 张（用于七对子重叠计数）。"""
    table = {}
    values = (0, 2) if even_counts else range(max_count + 1)
    for counts in product(values, repeat=n_ranks):
        t = sum(counts)
        if t not in VALID_T:
            continue
        need_pair = (t % 3 == 2)
        if can_form(counts, need_pair, shuntsu_only, allow_shuntsu):
            key = (t, need_pair)
            n, w = table.get(key, (0, 0))
            table[key] = (n + 1, w + prod(C4[c] for c in counts))
    return table


def combine(tables, pair_flags):
    """四组张数合计 14、恰有一组含雀头的组合加权求和。"""
    total = 0
    for ts in product(VALID_T, repeat=4):
        if sum(ts) != 14:
            continue
        for p in range(4):
            if not pair_flags[p]:
                continue
            ok = True
            w = 1
            for i in range(4):
                key = (ts[i], i == p)
                if key not in tables[i]:
                    ok = False
                    break
                w *= tables[i][key][1]
            if ok:
                total += w
    return total


def main():
    print("枚举数牌表（万/索/筒相同）...")
    num = suit_table(9)
    print("枚举字牌表 ...")
    hon = suit_table(7, allow_shuntsu=False)

    print("\n每个 t 的牌型种数（不含雀头 / 含雀头）：")
    print("  t |  数牌(无雀头)  数牌(有雀头) |  字牌(无雀头)  字牌(有雀头)")
    for t in VALID_T:
        row = [num.get((t, p), (0, 0))[0] for p in (False, True)]
        row += [hon.get((t, p), (0, 0))[0] for p in (False, True)]
        print(f"{t:>3} | {row[0]:>10} {row[1]:>12} | {row[2]:>10} {row[3]:>12}")

    # 一般型：恰一组含雀头（该组 t ≡ 2 mod 3，其余 ≡ 0）
    std = combine([num, num, num, hon], [True, True, True, True])

    # 七对子：34 种牌选 7 种，每种取 2 张
    chiitoi = comb(34, 7) * comb(4, 2) ** 7

    # 国士无双：13 种幺九牌各至少 1 张，其中一种取 2 张
    kokushi = 13 * comb(4, 2) * 4 ** 12

    # 七对子 ∩ 一般型：7 个互异对子且能分解为 4 顺子 + 雀头
    # （每种牌至多 2 张 => 不可能有刻子，字牌只能当雀头）
    num2 = suit_table(9, shuntsu_only=True, even_counts=True)
    hon2 = suit_table(7, shuntsu_only=True, allow_shuntsu=False, even_counts=True)
    overlap = combine([num2, num2, num2, hon2], [True, True, True, True])

    total = std + chiitoi + kokushi - overlap
    denom = comb(136, 14)
    p = Fraction(total, denom)

    print(f"\n一般型（四面子一雀头）: {std:,}")
    print(f"七对子              : {chiitoi:,}")
    print(f"国士无双            : {kokushi:,}")
    print(f"重叠（两杯口型七对子）: {overlap:,}")
    print(f"和牌 14 张组合总数    : {total:,}")
    print(f"C(136,14)           : {denom:,}")
    print(f"\n天和概率 = {total}/{denom}")
    print(f"         ≈ {float(p):.6e}  ≈ 1/{denom / total:,.1f}")

    expect_num, expect_den = 12859078207674, 4250305029168216000
    print(f"\n对照精确值 {expect_num}/{expect_den}: "
          + ("一致 ✓" if p == Fraction(expect_num, expect_den) else "不一致 ✗"))


if __name__ == "__main__":
    main()
