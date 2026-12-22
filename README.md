# A scale break in a public proxy voting panel

Zirun Nie · Qiuzhen College, Tsinghua University · 22 December 2026 · Version 2.0

[Article](https://ghoulrabbit.github.io/loaned-votes-scale/) · [PDF](paper.pdf) · [Version 2.0](https://github.com/GhoulRabbit/loaned-votes-scale/tree/v2.0) · [Version 1.0](https://github.com/GhoulRabbit/loaned-votes-scale/tree/v1.0) · [Data and definitions](DATA.md) · [Replication record](REPRODUCED.txt)

**Can reported shares on loan exceed estimated holdings?** At Pinnacle West, a public Form N-PX panel has 972,257 shares out for an index fund. Its nearby Form N-PORT statement implies 88,387. The former is exactly eleven times the latter. In the prior year the multiple at the same company is nine. Across 82 positive loans for that fund, a rule fitted to earlier filings reduces the median discrepancy with index peers from about 270% to 0.56%. One exact multiple fails badly.

**What changed in version 2?** The comparison fund also changes scale. Halving the iShares loan counts in spring 2026 reduces the median absolute relative discrepancy with 59 portfolio-based estimates from 3.35% to 0.32%. In the first version the comparator was held fixed. Applying the adjustment to both funds preserves the reversal of the pooled comparison but changes the last year's conclusion. The [matched gaps](results/joint.csv) retain all four calculations.

The paper gives bounds on how much vote mass must be missing from a match to an independent extraction if a published proposal combines multiple blocks. With a 10% threshold on block size, eleven blocks would require over 49.71% unaccounted votes on each positive SPDR proposal in the last reporting year. This restricts one possible mechanism. The work studies a research panel and leaves the original loan fields and record-date holdings open to reconciliation.

**How much can the ranking change with two unknown scales?** Section 9 identifies five necessary exceptions and an exact rectangle for the two scales. Section 10 checks all positive real choices. At a relative tolerance factor of 1.10 the minimum number of exceptions is five to fit the position ratios, 22 to put SPDR at or below iShares with common loan scales, and 13 to do so if each exceptional pair may also change scales by a factor of two. The [minimum counts](results/minimum_exceptions.csv) come with checkable rational examples. The tolerances are sensitivity assumptions.

**代理投票数据中借出股数的尺度变化**　同一基金的借出股数为什么会超过推算的持仓？在基金之间比较借出比例时，若对照基金也换了计量单位，排名会变吗？第二版对照两套投票数据和六个季度的持仓，逐项检验合并投票记录的解释，算出让排名改变最少得放宽多少场会议的条件。

## Reproduction of the results

Use 64-bit CPython 3.12 and run the commands from the repository root. The main run uses only the standard library, two included portfolio extracts and three public downloads totaling about 11.3 MB. A warm cache works offline. No files from the two downloaded code repositories are executed. The voting data, parser and extracted lots use the checksums in [ledger.py](ledger.py), [blocks.py](blocks.py) and [the lot manifest](data/lotfiles.json).

```text
python -B -S tests.py
python -B -S replicate.py --cache cache
python -B -S verify.py --cache cache
python -B -S replicate.py --cache cache --output rebuilt
```

The second command compares all 25 result CSVs and the generated LaTeX exhibits byte for byte. The third rereads the raw votes and checks each of 114 minima with a different subdivision and dynamic program. It needs the archived table and the cached panel. The fourth creates a new output directory from inputs alone. The directory must be absent. Keep assertions enabled.

To rebuild both portfolio extracts, use DuckDB 1.4.4 in a Python 3.12 environment. This optional check needs 24 more files totaling 1,544,643,120 bytes. [nport.py](nport.py) checks every file against [the N-PORT manifest](data/nport.json). It can share the same cache.

```text
python -m pip install duckdb==1.4.4
python -B nport.py --cache cache
python -B nport.py --cache cache --output rebuilt-holdings
```

Build [paper.tex](paper.tex) with [exhibits.tex](exhibits.tex) in the same directory. Run `xelatex -no-shell-escape -halt-on-error paper.tex` three times. The reference build used TeX Live 2024 with Times New Roman and TeX Gyre Termes Math. PDF metadata may vary.

## Data and replication files

- [ledger.py](ledger.py), [design.py](design.py) and [analysis.py](analysis.py) reproduce the original screens, scan, peer estimates, losses, S-only ranking and one-sided caps. [exhibits.py](exhibits.py) supplies the original table rows and figure.
- [units.py](units.py) checks the comparator against portfolio statements and outside peers. It gives the four matched rankings, the two shortfall exclusions and the effect of changing the comparator on the pooled bounds.
- [blocks.py](blocks.py) checks the counts and links the four 2026 lot exports. [Uncovered vote shares](results/uncovered.csv) are signed lower bounds, with positive values informative.
- [geometry.py](geometry.py) checks the five-exception rectangle, its corners and the projection bounds through eight exceptions. [frontier.py](frontier.py) verifies the full table. [verify.py](verify.py) imports no analysis code. [tests.py](tests.py) includes exhaustive small comparisons and boundary tests.

## Citation

Nie, Zirun (2026). *A scale break in a public proxy voting panel*. Version 2.0. [Fixed release](https://github.com/GhoulRabbit/loaned-votes-scale/tree/v2.0).

Astra, an AI assistant from OpenAI, identified the discrepancies, developed the tests and proofs, inspected the sources, wrote and ran the analysis and verification programs, and prepared and revised the manuscript. Both implementations were run by the same assistant.
