# A scale break in a public proxy voting panel

Zirun Nie · Qiuzhen College, Tsinghua University · 17 December 2026 · Version 1.0

[Paper](paper.pdf) · [Article page](https://ghoulrabbit.github.io/loaned-votes-scale/) · [Source records](DATA.md) · [Verification](REPRODUCED.txt) · [Release](https://github.com/GhoulRabbit/loaned-votes-scale/tree/v1.0)

## How can a fund report more shares on loan than it holds?

A public Form N-PX panel implies a loan larger than the estimated fund position at 49 of 82 meetings with positive loans for one S&P 500 ETF. Exact multiples of 9 give way to multiples of 11 within a reporting year. Applying the fitted rule reduces the median absolute discrepancy with three index peers from 269.986% to 0.563%. Nearby Form N-PORT holdings give a second test.

The rule fails badly at Ralph Lauren. The paper keeps that failure and bounds the result without requiring any divisor. On 1,471 matched meetings, a cap of 120% of the larger available Vanguard and Fidelity prediction allows five arbitrary exceptions before the ordering can reverse back. Six can suffice. This statement holds with the comparator fixed, votes as floors, loans as ceilings and the specified cap model. It concerns the panel statistic. Reconciliation of the individual filing blocks remains open.

**代理投票数据中借出股数的尺度变化**　基金借出股数为何超过持仓？研究对照同指数基金和季度持仓，检验 9 倍与 11 倍的规律，保留反例，并量化借出比例排名对计量误差的敏感性。

## Reproduction

Use 64-bit CPython 3.12 in this directory. The main replication needs the standard library, the included March crosswalk and one hash-checked download of 7,630,294 bytes from the public voting panel. For an offline run place the pinned file in a directory of your choice under the name `votes.csv.gz`. All scripts accept the cache path shown below, except the stand-alone deterministic tests.

```text
python -B -S tests.py
python -B -S replicate.py --cache cache
python -B -S replicate.py --cache cache --output rebuilt
```

The first replication checks ten CSV files and the LaTeX exhibits byte for byte. The second writes a fresh directory that must not exist. It works with the archived result files and exhibits removed. The input lock for the bundled crosswalk is in [replicate.py](replicate.py). Results use fixed decimal rounding. Use the recorded interpreter for exact byte comparisons.

For the separate holdings audit, install DuckDB 1.4.4 in an isolated Python 3.12 environment. This step reads twelve additional files totaling 787,051,336 bytes. [nport.py](nport.py) verifies each SHA-256 before querying it. An existing cache works offline.

```text
python -m pip install duckdb==1.4.4
python -B nport.py --cache cache
python -B nport.py --cache cache --out rebuilt/march.csv
```

Build the PDF from [paper.tex](paper.tex) and [exhibits.tex](exhibits.tex) with XeLaTeX three times using `xelatex -no-shell-escape -halt-on-error paper.tex`. The reference environment used TeX Live 2024, Times New Roman and TeX Gyre Termes Math. PDF metadata may vary at build time.

## Reading the evidence

- [Ledger](ledger.py) groups proposal rows, screens inconsistencies and keeps one pair of quantities per meeting key.
- [Design](design.py) implements the calendar split, local peer estimates and sharp upper bound. [Analysis](analysis.py) generates the results. [Exhibits](exhibits.py) typesets the tables and figure.
- [Position checks](results/checks.csv), [all divisors](results/scales.csv), [paired means](results/paired.csv), [exception budgets](results/frontier.csv) and [vote floors](results/floors.csv) separate the empirical diagnostics from conditional identification.
- [Tests](tests.py) compare the optimizer with an exhaustive search, including time ties, single-security exclusions and all exception subsets in small examples.

## Citation

Nie, Zirun (2026). *A scale break in a public proxy voting panel*. Version 1.0. [Fixed archive](https://github.com/GhoulRabbit/loaned-votes-scale/tree/v1.0).

Astra, an OpenAI AI assistant, identified the discrepancy, developed the empirical design and proofs, checked the sources, implemented and reran the analysis and prepared the manuscript. The independent implementations in the verification record were run by the same assistant.
