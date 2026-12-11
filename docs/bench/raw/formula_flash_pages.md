1.3 因子构造方法

● 等权加权:Wit = 1/|Gg|

·市值加权:Wit = MVit/∑j∈GgMVjt

## 定义 1.13(多空收益（Long-Short Return））

因子的多空收益为最高组与最低组的收益差:

![Formula block](doc:8e23f0e/tier:flash/page:16/block:6)

这是一个零投资组合（买入G组同时卖出1组)，其收益反映了因子的纯收益。

笔记在中国市场，由于做空限制，实际操作中多空收益通常仅计算做多端相对于基准的超额收益。基准通常选择沪深300指数或中证500指数。

## 1.3.3 回归法(Cross-sectional Regression)

回归法通过横截面回归直接估计因子收益。最经典的方法是Fama-MacBeth两步回归法。

## 1.3.3.1 Fama-MacBeth 两步法

## 定义 1.14 (Fama-MacBeth 回归)

第一步:在每个时期t，进行横截面回归:

![Formula block](doc:8e23f0e/tier:flash/page:16/block:14)

其中 Xk,i,t-1 为股票i 在 t − 1 期的第 k 个因子值，γkt 为第 k 个因子在时期 t 的因子收益估计。

第二步:对T个时期的因子收益估计值取时间序列平均:

![Formula block](doc:8e23f0e/tier:flash/page:16/block:17)

因子收益的标准误通过时间序列的标准差计算:

![Formula block](doc:8e23f0e/tier:flash/page:16/block:19)

## 1.3.4 百分位标准化与 Z-score 标准化

原始因子值的量纲和分布差异很大，标准化处理是因子构造中不可或缺的步骤。

## 1.3.4.1 百分位标准化 (Percentile Normalization)

百分位标准化将因子值映射到[0,1]区间:

![Formula block](doc:8e23f0e/tier:flash/page:16/block:24)

其中Φ-¹为标准正态分布的逆CDF。这一步也称为”正态得分变换”(normal score transform)，可以将任何分布转化为标准正态分布。

## 1.3.4.2 Z-score 标准化

Z-score标准化将因子值转化为均值为0、标准差为1的变量:

![Formula block](doc:8e23f0e/tier:flash/page:16/block:28)

11