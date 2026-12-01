# -*- coding: utf-8 -*-
"""三种 95% 置信区间方法对比图：Wald(正态近似) / Poisson精确 / Clopper-Pearson精确二项。
默认绘制报告中的三组历史结果，输出到 results/figures/ci_comparison.png。"""
import argparse
from math import sqrt
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from scipy.stats import binomtest, chi2, norm

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

THEORY = 12859078207674 / 4250305029168216000
Z = norm.ppf(0.975)
RUNS = [(2, 10**6, "100万"), (33, 10**7, "1000万"), (62, 2 * 10**7, "2000万")]
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "results" / "figures" / "ci_comparison.png"


def intervals(k, n):
    if not 0 <= k <= n or n <= 0:
        raise ValueError("样本量必须大于零，命中数必须在零到样本量之间")
    p = k / n
    w = Z * sqrt(p * (1 - p) / n)
    poisson_lo = chi2.ppf(0.025, 2 * k) / (2 * n) if k else 0.0
    return {
        "Wald（正态近似）": (p - w, p + w),
        "Poisson 精确（χ²）": (poisson_lo,
                               chi2.ppf(0.975, 2 * (k + 1)) / (2 * n)),
        "Clopper-Pearson（精确二项）": tuple(
            binomtest(k, n).proportion_ci(0.95, method="exact")),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    colors = {"Wald（正态近似）": "#d62728",
              "Poisson 精确（χ²）": "#ff7f0e",
              "Clopper-Pearson（精确二项）": "#1f77b4"}
    fig, axes = plt.subplots(1, 3, figsize=(13.8, 4.6))
    for ax, (k, n, label) in zip(axes, RUNS):
        iv = intervals(k, n)
        p_hat = k / n
        for y, (name, (lo, hi)) in enumerate(iv.items()):
            lo6, hi6 = lo * 1e6, hi * 1e6
            ax.barh(y, hi6 - lo6, left=lo6, height=0.52,
                    color=colors[name], alpha=0.85, zorder=3)
            ax.plot(p_hat * 1e6, y, "k|", ms=14, mew=2, zorder=4)
            ax.text(lo6, y + 0.36, f"{lo6:.2f}", ha="center", fontsize=8.5)
            ax.text(hi6, y + 0.36, f"{hi6:.2f}", ha="center", fontsize=8.5)
            if lo6 < 0:  # Wald 负下界：标出无效区域
                ax.barh(y, -lo6, left=lo6, height=0.52, color="none",
                        edgecolor="black", hatch="//", linewidth=0.8, zorder=5)
                ax.text(lo6 / 2, y - 0.42, "下界为负，无效", ha="center",
                        fontsize=8.5, color="#d62728")
        ax.axvline(THEORY * 1e6, color="green", ls="--", lw=1.5, zorder=2)
        ax.axvspan(-10, 0, color="red", alpha=0.05, zorder=0)
        ax.set_yticks(range(3), list(iv.keys()), fontsize=9.5)
        ax.set_ylim(-0.75, 2.85)
        ax.set_xlabel("概率 ($\\times 10^{-6}$)")
        ax.set_title(f"n = {label}，命中 k = {k}\n"
                     f"$\\hat{{p}}$ = {p_hat * 1e6:.2f}$\\times 10^{{-6}}$，"
                     f"期望 np = {THEORY * n:.1f}",
                     fontsize=10.5)
        ax.grid(axis="x", alpha=0.3, zorder=0)
        all_lo = min(lo for lo, _ in iv.values()) * 1e6
        all_hi = max(hi for _, hi in iv.values()) * 1e6
        pad = (all_hi - all_lo) * 0.12
        ax.set_xlim(min(all_lo - pad, -0.4 if k == 2 else all_lo - pad),
                    all_hi + pad)
    handles = [Patch(color=c, label=name) for name, c in colors.items()]
    handles.append(plt.Line2D([], [], color="green", ls="--",
                              label=f"理论值 {THEORY * 1e6:.3f}$\\times 10^{{-6}}$"))
    handles.append(plt.Line2D([], [], color="black", marker="|", ls="",
                              ms=12, label="点估计 $\\hat{p}$"))
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=9.5,
               bbox_to_anchor=(0.5, -0.02), frameon=False)
    fig.suptitle("天和概率估计：三种 95% 置信区间方法对比", fontsize=14)
    fig.tight_layout(rect=[0, 0.05, 1, 0.96])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"已保存 {args.output}")


if __name__ == "__main__":
    main()
