# 合作探宝：多轮交替博弈实验

> 基于8参数ARW-PE v4.4学习引擎的异质性Agent合作博弈研究平台
> v4.1: Agent vs Agent 第三人称观察模式 | 正态分布宝箱 | 贡献归因重构 | 损失厌恶守卫

## 项目概述

**v4.3 (原版)**: 人类参与者与AI Agent进行多轮交替合作博弈。

**v4.1 (新版)**: 第三人称观察模式 — 红方与蓝方两个Agent自动对战，人类观察并预测回应者的决策。

每轮双方从公共宝箱和私人宝箱中**盲选**财富，由提议者提出分配方案，回应者决定接受或拒绝。拒绝则合作终止、匹配新Agent。核心研究问题：**人在合作中如何学习推断对手的"好 vs 坏"，并据此做出适应性回应？**

---

## 文件结构

```
tanbao/
├── README.md                          # 本文档
├── docs/                              # 文档
│   ├── 合作探宝——完整项目手册.md        # ★★★ v4.3 终极主文档（全部技术路线+数学关系+验证数据）
│   ├── 技术路线.md                     # v4.3 版本演进与优化全史
│   ├── 实验研究完整报告.md              # v4.3 完整报告
│   ├── 20参数理论核查.md               # [历史] 每个参数的理论/文献/算法
│   └── 设计文档.md                     # [历史] 原始实验设计规范(v2.0)
├── New/                               # ★ v4.1 新实验范式
│   ├── experiment_server_4.1_obstwoagent.py  # Agent vs Agent 第三人称观察服务器
│   ├── play_v4.1.html                        # v4.1 前端（红蓝双Agent观战+预测）
│   └── welcome_v4.1.html                     # v4.1 欢迎页（观察者知情同意）
├── code/                              # 代码
│   ├── agent_engine_v4.py              # ★ v4.4 8参数引擎（贡献归因重构+eps边界+软上限）
│   ├── dialogue_engine_v5.py           # ★ v5.0 7维连续语言特征+语境感知+行为一致性
│   ├── experiment_server_v4.py         # v4.3 Flask服务器（Human vs Agent）
│   ├── 10_validate_params.py           # 参数→行为因果验证
│   ├── 11_personality_detect.py        # Agent性格检测（分半信度+可区分性+R²）
│   ├── 15_final_analysis.py            # 终极分析（AIC/BIC+PCA+梯度聚类）
│   ├── agent_engine_v2.py              # [LEGACY] v2 20参数原始引擎
│   ├── dialogue_engine_v2.py           # [LEGACY] v2 对话引擎
│   ├── dialogue_engine_v4.py           # [LEGACY] v4 6-tone离散对话
│   ├── agent_engine_v3.py              # [LEGACY] v3 12参数引擎
│   ├── experiment_server.py            # [LEGACY] v2 Flask服务器
│   └── templates/                      # Web前端
│       ├── welcome.html                # 欢迎+知情同意+规则 (v4.3)
│       ├── register.html               # 人口学+单题SVO
│       ├── play.html                   # 核心游戏 (v4.3)
│       ├── play_v4.1.html              # ★ 核心游戏 (v4.1 观察者模式)
│       ├── welcome_v4.1.html           # ★ 欢迎页 (v4.1)
│       ├── survey.html                 # 4题Likert+开放题
│       ├── thanks.html                 # 结束页
│       └── admin_dashboard.html        # 管理仪表盘
├── analysis/
│   └── analysis_plan.md                # v4.3 统计分析方案
└── outputs/                            # 数据输出
    └── final_optimized_analysis.json    # v4.3 完整分析（AIC/BIC+PCA+5000 Agent坐标）
```

---

## 快速开始

### 依赖安装

```bash
pip install flask numpy scipy scikit-learn
```

### 运行

```bash
# === v4.3: Human vs Agent 模式 ===
cd code
python experiment_server_v4.py
# -> 玩家: http://localhost:8092
# -> 管理: http://localhost:8092/admin/login

# === v4.1: Agent vs Agent 第三人称观察模式 ===
cd New
python experiment_server_4.1_obstwoagent.py
# -> 玩家: http://localhost:8092 (观察红蓝双方对战并预测)
# -> 管理: http://localhost:8092/admin/login

# 环境变量（可选）:
#   TANBAO_PORT=8092             服务器端口
#   TANBAO_ADMIN_PASSWORD=1082   管理密码（生产环境务必修改）
#   TANBAO_DEBUG=true            Flask debug模式（生产环境设为false）

# 分析脚本
cd code
python 10_validate_params.py      # 参数-行为验证
python 11_personality_detect.py   # 性格检测
python 15_final_analysis.py       # 终极分析（AIC/BIC+PCA+梯度）
```

### v4.1 vs v4.3 核心差异

| 特性 | v4.3 | v4.1 |
|------|------|------|
| 参与模式 | 人类 vs Agent | Agent vs Agent（人类观察预测） |
| 宝箱分布 | Uniform(-5, 25) | Normal(10,5) 公共 / Normal(5,2.5) 私人 |
| 贡献归因 | cr = (g+5)/(T+10) | g/T 直接比例收敛 |
| Agent 数量 | 1 | 2（红方/蓝方独立学习） |
| 出价精度 | 浮点数 | 整数（取整后保证 A+B=T） |
| alpha 饱和防护 | 无 | 软上限(>0.85渐进压缩) |
| B<0 防护 | 无 | 损失厌恶守卫 + eps物理边界 |

---

## 核心参数速查

| 项目 | 值 |
|------|-----|
| **引擎版本** | **v4.3**（8参数+自适应E_adj+private宝箱+优化分布） |
| Agent池 | 2,000（服务器）/ 10,000（分析） |
| 参数数 | 8（alpha, tau, sigma_s, rho, lam, eps, self_contrib, omega） |
| 公共宝箱 | 9个（双方各盲选1） |
| 私人宝箱 | 3个/人（双方各盲选1） |
| 宝箱价值 | Uniform(-5, 25) 整数 |
| 最大负收益 | -10 |
| 总轮数 | 30轮/会话 |
| 终止 | 拒绝=终止；第6轮起随机终止 p=(r-5)×5%, 上限40% |
| 学习引擎 | ARW-PE（Rescorla-Wagner预测误差，3倍PE放大，0.995衰减） |
| 采样方法 | LHS + Iman-Conover秩相关（alpha-tau关联ρ=0.35） |
| 对话系统 | 7维连续语言特征 + 语境感知 + 行为一致性约束 |

### v4.3 Private宝箱效应（alpha-moderated）

| alpha范围 | p_self高 → | p_self低 → | 机制 |
|-----------|-----------|-----------|------|
| > 0.5 (亲社会) | 更慷慨 | 更谨慎 | House money effect (Thaler & Johnson 1990) |
| < 0.5 (自私) | 更贪婪 | 收敛自私 | Windfall greed + 怕被拒 |

系数: 提议者 0.35 / 回应者 0.25。无需新参数 — alpha决定效应方向。

---

## 模型架构

```
AgentParamsV4 (8参数)
├── alpha         [0,1]   利他基准 → mean_offer (r=+0.860)
├── tau           [0,1]   公正需求 → accept_rate (r=-0.823)
├── sigma_s       [-1,1]  贫富反应 → first_offer (r=-0.347)
├── rho           [-0.5,2] 统一互惠 → sensitivity (r=+0.293)
├── lam           {离散}   记忆/学习率 → 动态R积累速度
├── eps           {离散}   随机性 → offer_std (r=+0.781)
├── self_contrib  [0,1]   贡献权重 → 5/5 behaviors (最强跨维度参数)
└── omega         [0,1]   修复/情绪 → R<-0.3时触发修复机制

propose(): alpha_eff = α + sigma_s*(T-15)/30 - self_contrib*(cr-0.5)*0.5
                      + 0.35*(α-0.5)*(p-10)/30  [private chest]
                      + rho*R*0.3 + norm_floor + guilt_push + omega_repair + eps
respond(): beta_eff  = τ + sigma_s*(T-15)/30 + self_contrib*(cr-0.5)*0.5
                      - 0.25*(α-0.5)*(p-10)/30  [private chest]
                      + rho*R + omega_emotion + eps
ARW-PE:    R_new = clamp(R_old + λ*w*PE*3.0, -1,1) * 0.995
           E_adj += λ*0.08*((1-obs)-E_adj)  [v4.3: 自适应基准期望]
           sigmoid factor: 5 (was 15)  [v4.3: 修复天花板效应]
Memory:    expected_offer = share*(T+20)-10  [v4.3 fix: 正确份额→金额转换]
Pool:      tau~Beta(2.5,3.5)  rho加权分布[-0.5:10%, 0:10%, 0.5:35%, 1:30%, 2:15%]
           sigma_s: 30%零膨胀 N(0,0.35)
```

---

## 关键指标 (v4.3)

| 指标 | 值 | 来源 |
|------|-----|------|
| α → mean_offer r | **+0.860** | 10_validate_params.py |
| τ → accept_rate r | **-0.823** | 10_validate_params.py |
| ε → offer_std r | **+0.781** | 10_validate_params.py |
| rho → sensitivity r | **+0.293** | 10_validate_params.py |
| 跨情境一致性 (split-half r) | **~0.88-0.94** | 11_personality_detect.py |
| 可区分性 (行为→参数) | **~0.76x** | 11_personality_detect.py |
| 多元R² (参数→行为) | **~0.54-0.66** | 11+15 |
| AIC/BIC 5/5参数 | **alpha + self_contrib** | 15_final_analysis.py |
| PCA PC1-3累积方差 | **75.2%** | 15_final_analysis.py |
| 最优聚类 (Silhouette) | **k=2** (0.420) | 15_final_analysis.py |
| 全参数有效性 | **8/8** (无死参数) | 全部脚本 |

---

## 理论支柱

| 理论 | 文献 | 对应参数/机制 |
|------|------|-------------|
| 不公平厌恶 | Fehr & Schmidt (1999) QJE | alpha, tau |
| 意图互惠 | Rabin (1993) AER | rho |
| 双系统理论 | Kahneman (2011) | eps（系统1随机性） |
| House money effect | Thaler & Johnson (1990) MgmtSci | private chest效应（α-moderated） |
| 应得效应 | Oliver (2024) | self_contrib |
| 关系修复 | Gottman (1999) | omega |
| 自我监控 | Snyder (1974) JPSP | Socially Responsive vs Internally Guided |
| Rescorla-Wagner学习 | Rescorla & Wagner (1972) | ARW-PE (lam) |

---

## 许可证

MIT License — 详见 [LICENSE](LICENSE) 文件。

## 引用

如使用本项目的引擎或实验设计，请引用：

> 合作探宝: 基于异质性Agent的多轮交替博弈实验平台. v4.3. (2026).
