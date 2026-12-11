1.3 因子构造方法

\- 等权加权: $w_{it} = 1 / |\mathcal{G}_g|$

\- 市值加权: $w_{it} = MV_{it} / \sum_{j \in \mathcal{G}_g} MV_{jt}$

## 定义 1.13 (多空收益（Long-Short Return）)

因子的多空收益为最高组与最低组的收益差:

$$
R _ {L S, t + 1} = R _ {G, t + 1} - R _ {1, t + 1}\tag{1.20}
$$

这是一个零投资组合（买入 G 组同时卖出 1 组），其收益反映了因子的纯收益。

笔记 在中国市场，由于做空限制，实际操作中多空收益通常仅计算做多端相对于基准的超额收益。基准通常选择沪深300指数或中证500指数。

## 1.3.3 回归法（Cross-sectional Regression）

回归法通过横截面回归直接估计因子收益。最经典的方法是 Fama-MacBeth 两步回归法。

## 1.3.3.1 Fama-MacBeth 两步法

## 定义 1.14 (Fama-MacBeth 回归)

第一步:在每个时期 t，进行横截面回归:

$$
R _ {i t} = \gamma_ {0 t} + \gamma_ {1 t} X _ {1, i, t - 1} + \gamma_ {2 t} X _ {2, i, t - 1} + \dots + \gamma_ {K t} X _ {K, i, t - 1} + \varepsilon_ {i t}\tag{1.21}
$$

其中  $X_{k,i,t-1}$  为股票 i 在 t-1 期的第 k 个因子值， $\gamma_{kt}$  为第 k 个因子在时期 t 的因子收益估计。

第二步:对 T 个时期的因子收益估计值取时间序列平均:

$$
\hat {\gamma} _ {k} = \frac {1}{T} \sum_ {t = 1} ^ {T} \hat {\gamma} _ {k t}\tag{1.22}
$$

因子收益的标准误通过时间序列的标准差计算:

$$
\mathrm{SE} (\hat {\gamma} _ {k}) = \frac {\mathrm{Std} (\hat {\gamma} _ {k t})}{\sqrt {T}}\tag{1.23}
$$

## 1.3.4 百分位标准化与Z-score标准化

原始因子值的量纲和分布差异很大，标准化处理是因子构造中不可或缺的步骤。

## 1.3.4.1 百分位标准化（Percentile Normalization）

百分位标准化将因子值映射到 [0,1] 区间:

$$
\tilde {X} _ {i t} = \Phi^ {- 1} \left(\frac {\mathrm{Rank} (X _ {i t}) - 0 . 5}{N _ {t}}\right)\tag{1.24}
$$

其中  $\Phi^{-1}$  为标准正态分布的逆 CDF。这一步也称为“正态得分变换”（normal score transform），可以将任何分布转化为标准正态分布。

## 1.3.4.2 Z-score 标准化

Z-score 标准化将因子值转化为均值为 0、标准差为 1 的变量:

$$
Z _ {i t} = \frac {X _ {i t} - \bar {X} _ {t}}{\sigma_ {X _ {t}}}\tag{1.25}
$$

11