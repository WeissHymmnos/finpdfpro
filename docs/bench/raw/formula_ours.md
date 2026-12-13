---
title: formula p[16]
source: /home/wh/Documents/finance/KnowledgeBase/Quant/WH/Articles/quant_knowledge_panorama.pdf
mode: fast
---
<!-- page: 16 -->

1.3因子构造方法

等权加权：$w_{it}= 1/|G_{g}|$

市值加权：$w_{it}= MV_{it}/\sum$

j∈GgMVjt 定义1.13 (多空收益（Long-Short Return）) 因子的多空收益为最高组与最低组的收益差：

♣

$$
R_{LS,t+1} = R_{G,t+1} -R_{1,t+1}
$$

这是一个零投资组合（买入G组同时卖出1组），其收益反映了因子的纯收益。

♣


笔记在中国市场，由于做空限制，实际操作中多空收益通常仅计算做多端相对于基准的超额收益。基准通常选择沪深300指数或中证500指数。

1.3.3回归法（Cross-sectional Regression）

回归法通过横截面回归直接估计因子收益。最经典的方法是Fama-MacBeth 两步回归法。

1.3.3.1 Fama-MacBeth 两步法

定义1.14 (Fama-MacBeth 回归) 第一步：在每个时期t，进行横截面回归：

$$
R_{it}= \gamma _{0t}+ \gamma _{1t}X_{1,i,t-1} + \gamma _{2t}X_{2,i,t-1} + \cdots  + \gamma _{Kt}X_{K,i,t-1} + \varepsilon _{it}
$$

其中$X_{k,i,t-1}$ 为股票i在$t-1$ 期的第k个因子值，$\gamma _{kt}$为第k个因子在时期t的因子收益估计。

第二步：对T个时期的因子收益估计值取时间序列平均：

$$
\hat{\gamma}_{k}= \frac{1}{T} \sum_{t=1}^{T} \hat{\gamma}_{kt}
$$

因子收益的标准误通过时间序列的标准差计算：

$$
SE( \hat{\gamma} _{k}) = \frac{Std( \hat{\gamma} _{kt})}{\sqrt{T}}
$$

♣

1.3.4百分位标准化与Z-score 标准化

原始因子值的量纲和分布差异很大，标准化处理是因子构造中不可或缺的步骤。

1.3.4.1百分位标准化（Percentile Normalization）

百分位标准化将因子值映射到$[0, 1]$ 区间：

$$
\tilde{X}_{it}= \Phi ^{-1} \frac{Rank(X_{it}) -0.5}{N_{t}}
$$

其中$\Phi ^{-1}$为标准正态分布的逆CDF。这一步也称为” 正态得分变换”（normal score transform），可以将任何分布转化为标准正态分布。

1.3.4.2 Z-score 标准化

Z-score 标准化将因子值转化为均值为0、标准差为1的变量：

$$
Z_{it}= \frac{X_{it}-\bar{X}_{t}}{\sigma _{Xt}}
$$
