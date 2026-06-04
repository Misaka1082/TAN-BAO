# 合作探宝 — 统计分析方案

> **更新**: v4.3 参数体系适配 | 2026-06-04 | 基于 agent_engine_v4.py + dialogue_engine_v5.py

## 一、数据预处理

### 1.1 数据质量筛选

| 剔除标准 | 阈值 | 理由 |
|:---|:---|:---|
| 理解测验未通过 | < 4/5 | 未理解规则 |
| 有效轮数不足 | < 15 轮 | 数据量不足以建模 |
| 反应时异常 | 3+ 轮 < 500ms | 随机点击 |
| 极端拒绝率 | 100% 或 0% (>10轮) | 策略单一到可疑 |

### 1.2 变量工程

```python
# 关键衍生变量
df['surplus'] = df['T_public'] + 20
df['offer_share_to_proposer'] = (df['offer_to_proposer'] + 10) / df['surplus']
df['offer_share_to_responder'] = (df['offer_to_responder'] + 10) / df['surplus']
df['private_advantage'] = (df['p_human'] - df['p_agent']) / 30
df['contribution_ratio_human'] = df['g_human'] / (df['g_human'] + df['g_agent'])
df['round_in_session_z'] = (df['round_in_session'] - df['round_in_session'].mean()) / df['round_in_session'].std()
df['post_round5'] = (df['round_in_partnership'] > 5).astype(int)
df['termination_hazard'] = np.where(df['round_in_partnership'] >= 6,
                                     np.minimum((df['round_in_partnership'] - 5) * 0.05, 0.40), 0)
```

---

## 二、描述统计

### 2.1 样本概况

- 被试数、年龄/性别/教育分布
- 每名被试的平均轮数、合作段数
- 总轮数、接受率、拒绝率

### 2.2 关键行为分布

| 图表 | 变量 | 分组 |
|:---|:---|:---|
| 提议份额直方图 | offer_share (human) | — |
| 接受率曲线 | accept ~ offer_share | agent_rho 四分位 |
| 合作时长分布 | round_in_partnership | termination_reason |
| 出价随时间变化 | offer_share ~ round_in_partnership | partnership_id |
| 智能体消息字数分布 | len(agent_message) | — |

### 2.3 智能体参数与行为的相关矩阵

```
           alpha  tau   sigma_s  rho   lam   eps   self_contrib  omega
human_offer  .xx   .xx   .xx     .xx   .xx   .xx   .xx           .xx
human_accept .xx   .xx   .xx     .xx   .xx   .xx   .xx           .xx
rej_rate     .xx   .xx   .xx     .xx   .xx   .xx   .xx           .xx
```

---

## 三、验证性分析（预注册假设）

### H1: 被试能察觉智能体的互惠性并做出策略反应

**模型**：
```
human_offer_share ~ agent_R_lag1 * agent_rho +
                    T_public + round_in_partnership +
                    private_advantage + contribution_ratio +
                    (1 + agent_R_lag1 | participant_id)
```

**预测**：`agent_R_lag1:agent_rho` 交互项显著为正。即面对高互惠(高rho)智能体时，被试的出价对智能体关系印象R更敏感。

### H2: 终止概率上升改变出价行为

**模型**：
```
human_offer_share ~ post_round5 * round_in_partnership +
                    T_public + (1 | participant_id)
```

**预测**：`post_round5` 主效应为负（终止风险出现后更利己）；或断点回归在 partner_round=6 处检测到出价份额的结构性变化。

### H3: 智能体接受阈值与被试出价正相关

**模型**：
```
human_offer_share ~ agent_tau + T_public +
                    round_in_partnership + (1 | participant_id)
```

**预测**：`agent_tau` 系数 > 0（被试学会给高公正需求(tau)智能体更多，以避免被拒绝）。

---

## 四、探索性分析

### 4.1 被试行为聚类（有限混合模型）

使用 Fischbacher et al. (2013) 的方法，基于：
- 提议份额均值
- 提议份额方差
- 接受阈值（推断）
- 出价对 T_public 的敏感性

预期发现 3-5 种行为类型（公平型、策略型、剥削型、波动型）。

### 4.2 智能体"毒性"分析

对拒绝率最高的 5% 智能体做聚类，识别导致高频拒绝的参数组合特征。

### 4.3 对话效应

比较有/无对话轮次或不同对话风格后的行为变化（在试点中如果设了静默对照组则直接比较）。

### 4.4 SVO 调节效应

```
human_offer_share ~ (agent_alpha + agent_tau + agent_rho) * SVO_type + (1 | participant_id)
```

检验社会价值取向是否调节被试对智能体核心参数(alpha利他/tau公正/rho互惠)的敏感度。

---

## 五、样本量功效分析

```
假设：
  - 中等效应量 (d = 0.3-0.4)
  - 混合效应模型，被试数 = 150
  - 每被试约 25 轮 ≈ 3750 观测
  - ICC ≈ 0.3-0.5（重复测量）
  
功效：
  - 检测 agent_rho × agent_R 交互: power > 0.80 (α = 0.05)
  - 检测 small effect (d = 0.2): power ≈ 0.65-0.75
  - 检测 medium effect (d = 0.35): power > 0.95
```

建议样本量：**N ≥ 120**（保守）、**N = 150**（目标）。

---

## 六、结果报告清单

- [ ] 被试流程图（招募 → 排除 → 最终样本）
- [ ] 描述统计表（Table 1）
- [ ] 各假设模型结果表（固定效应 + 随机效应 + 模型比较）
- [ ] 行为聚类 profile 图
- [ ] 关键交互效应的 marginal effects 图
- [ ] 合作时长 Kaplan-Meier 曲线（按智能体类型分组）
- [ ] 断点回归图（partner_round=6 附近）
- [ ] 补充材料：全部模型规格和完整输出

---

*文档版本: v2.0 (v4.3参数体系适配) | 2026-06-04*
