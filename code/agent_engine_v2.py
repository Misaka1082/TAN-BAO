"""
[LEGACY — v2.0 历史参考，生产版本见 agent_engine_v4.py]
合作探宝 — 集成版智能体引擎 (v2.0)
====================================
融合 Here 项目的 20 参数 ARW-PE 学习引擎 + tanbao 宝箱博弈机制。
8 个显性参数（触发对话）+ 12 个隐性参数（仅行为体现）。
此文件保留仅供版本演进参考，不再用于任何分析或生产环境。
"""
import math, random, json, os
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass, field
import numpy as np

# ============================================================
# Utility
# ============================================================
def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def sigmoid(z):
    z = max(-20, min(20, z))
    return 1.0 / (1.0 + math.exp(-z))

# ============================================================
# 1. 20 参数结构（8 显性 + 12 隐性）
# ============================================================

@dataclass
class AgentParamsV2:
    """20 参数智能体"""
    # === 显性参数（8个，触发对话）===
    alpha: float              # [0,1]  利他基准（老师维度1）
    tau: float                # [0,1]  公正需求（老师维度2）
    sigma_s: float            # [-1,1] 禀赋规模敏感 / 贫富反应（老师维度4）
    rho_pos: float            # [0,2]  正向互惠（老师维度6 正方向）
    rho_neg: float            # [-0.5,2] 负向互惠（老师维度6 负方向）
    lam: float                # [0,1]  记忆衰减 / 记恩仇时间（老师维度7）
    eps: float                # [0,1]  行为随机性（老师维度8）
    self_contrib: float       # [0,1]  自我贡献权重（老师维度3）
    # === 隐性参数（12个，无对话）===
    theta: float              # [0,1]  耐心值
    phi: float                # [0,1]  灵活程度
    W: int                    # {3,4,5} 记忆窗口
    alpha_p: float            # [0,1]  提议者角色权重
    delta_s: float            # [0,1]  策略深度
    xi: float                 # [0,1]  情绪反应性
    omega: float              # [0,1]  修复倾向
    I0: float                 # [-1,1] 初始印象
    gamma: float              # [0,1]  内疚敏感性
    nu: float                 # [0,1]  个人规范强度
    kappa: float              # [0,1]  负性偏差
    eta: float                # [0,1]  独立学习率
    # 衍生
    private_boundary: float   # [0,1]  私人边界性（老师维度5, 映射自delta_s+phi）
    E0_proposer: float = 0.0
    E0_responder: float = 0.0
    alpha_r: float = 0.0


def _iman_conover(X, target_corr, seed=42):
    """Iman-Conover 秩相关调整。X: (N, K) 原始数据矩阵。保留边际分布，引入目标Spearman秩相关。"""
    N, K = X.shape
    rng = np.random.RandomState(seed)
    # 确保正定
    eigvals = np.linalg.eigvalsh(target_corr)
    if eigvals.min() < 1e-6:
        target_corr = target_corr + np.eye(K) * (abs(eigvals.min()) + 0.01)
    # Cholesky
    L = np.linalg.cholesky(target_corr)
    # 生成目标秩相关矩阵的多元正态样本
    Z = rng.normal(0, 1, (N, K)) @ L.T
    # 对X每一列按Z各列秩排序
    X_adj = np.zeros_like(X)
    for k in range(K):
        order = np.argsort(np.argsort(Z[:, k]))  # Z秩的逆映射
        sorted_X = np.sort(X[:, k])
        X_adj[:, k] = sorted_X[order]
    return X_adj


def generate_agent_pool_v2(n_agents=10000, seed=42):
    """LHS + Iman-Conover 生成 20 参数 Agent 池（含理论驱动的参数间关联）"""
    from scipy.stats.qmc import LatinHypercube
    from scipy.stats import beta as beta_dist

    rng = np.random.RandomState(seed)

    # Step 1: LHS 采样 (17 维连续参数)
    sampler = LatinHypercube(d=17, seed=seed + 1)
    lhs = sampler.random(n=n_agents)

    # 逆变换采样（保留边际分布）
    def _ppf(u, a, b): return beta_dist.ppf(u, a, b)

    alpha_arr   = _ppf(lhs[:, 0], 2.5, 5)           # 利他基准
    tau_arr     = _ppf(lhs[:, 1], 2, 6)             # 公正需求
    sigma_arr   = np.clip(rng.normal(0, 0.25, n_agents), -1, 1)
    sigma_arr[rng.random(n_agents) < 0.5] = 0.0     # 零膨胀
    theta_arr   = _ppf(lhs[:, 2], 4, 2)             # 耐心值
    phi_arr     = _ppf(lhs[:, 3], 3, 3)             # 灵活程度
    delta_arr   = _ppf(lhs[:, 4], 3, 4)             # 策略深度
    xi_arr      = _ppf(lhs[:, 5], 2.5, 3)           # 情绪反应性
    gamma_arr   = _ppf(lhs[:, 6], 2.5, 4)           # 内疚敏感性
    nu_arr      = _ppf(lhs[:, 7], 3, 3)             # 个人规范强度
    kappa_arr   = _ppf(lhs[:, 8], 3, 3)             # 负性偏差
    eta_arr     = _ppf(lhs[:, 9], 3, 3)             # 独立学习率
    contrib_arr = lhs[:, 10]                         # 自我贡献 U(0,1)
    private_arr = _ppf(lhs[:, 11], 3, 3)            # 私人边界
    alpha_p_arr = _ppf(lhs[:, 12], 5, 3)            # 提议者角色权重
    I0_arr      = np.clip(rng.normal(0.1, 0.3, n_agents), -1, 1)
    omega_arr   = lhs[:, 13]                         # 修复倾向 U(0,1)
    # rho_pos/rho_neg 先编码为连续 [0,1]（用于关联），后续离散化
    rho_pos_enc = lhs[:, 14]
    rho_neg_enc = lhs[:, 15]
    lam_enc     = lhs[:, 16]
    eps_enc     = rng.random(n_agents)

    # Step 2: Iman-Conover 关联矩阵 (K=21, 含编码离散参数)
    K = 21
    idx = {  # 列索引
        "alpha":0,"tau":1,"sigma":2,"theta":3,"phi":4,"delta":5,
        "xi":6,"gamma":7,"nu":8,"kappa":9,"eta":10,"contrib":11,
        "private":12,"alpha_p":13,"I0":14,"omega":15,
        "rhopos_enc":16,"rhoneg_enc":17,"lam_enc":18,"eps_enc":19,"W_enc":20,
    }
    W_enc = (rng.choice([3,4,5], n_agents, p=[0.3,0.5,0.2]) - 3) / 2.0  # W编码到[0,1]

    X = np.column_stack([
        alpha_arr, tau_arr, sigma_arr, theta_arr, phi_arr, delta_arr,
        xi_arr, gamma_arr, nu_arr, kappa_arr, eta_arr,
        contrib_arr, private_arr, alpha_p_arr, I0_arr, omega_arr,
        rho_pos_enc, rho_neg_enc, lam_enc, eps_enc, W_enc,
    ])

    target_corr = np.eye(K)
    corr_pairs = [
        # 老师8维框架内的关联
        ("alpha", "tau", 0.35),          # 慷慨者更宽容 (Fehr-Schmidt)
        ("alpha", "contrib", -0.20),     # 高自我贡献感→更自私 (Oliver应得效应)
        ("alpha", "rhopos_enc", 0.15),   # 慷慨者更正向互惠
        ("tau", "rhopos_enc", -0.10),    # 宽容者报复较轻
        ("private", "alpha", 0.10),      # 私人边界高→略更利他
        # Here 20参数的关联
        ("delta", "phi", 0.30),          # 策略深→更灵活 (Camerer CH)
        ("delta", "theta", 0.35),        # 策略深→更耐心
        ("xi", "tau", 0.25),             # 情绪化→更高要求
        ("xi", "theta", -0.20),          # 情绪化→更不耐
        ("gamma", "alpha", 0.30),        # 内疚感→更慷慨
        ("nu", "alpha", 0.40),           # 规范强→更慷慨
        ("nu", "tau", -0.25),            # 规范强→更低要求
        ("kappa", "xi", 0.15),           # 负性偏差→更情绪化
        ("eta", "phi", 0.25),            # 快速学习→更灵活
        ("contrib", "self_contrib", 0),  # placeholder
    ]
    for a, b, r_target in corr_pairs:
        if a in idx and b in idx:
            i, j = idx[a], idx[b]
            target_corr[i, j] = r_target
            target_corr[j, i] = r_target

    # 执行 Iman-Conover
    X_adj = _iman_conover(X, target_corr, seed=seed + 100)

    # Step 3: 提取调整后的参数
    alpha_arr   = np.clip(X_adj[:, 0], 0, 1)
    tau_arr     = np.clip(X_adj[:, 1], 0, 1)
    sigma_arr   = np.clip(X_adj[:, 2], -1, 1)
    theta_arr   = np.clip(X_adj[:, 3], 0, 1)
    phi_arr     = np.clip(X_adj[:, 4], 0, 1)
    delta_arr   = np.clip(X_adj[:, 5], 0, 1)
    xi_arr      = np.clip(X_adj[:, 6], 0, 1)
    gamma_arr   = np.clip(X_adj[:, 7], 0, 1)
    nu_arr      = np.clip(X_adj[:, 8], 0, 1)
    kappa_arr   = np.clip(X_adj[:, 9], 0, 1)
    eta_arr     = np.clip(X_adj[:, 10], 0, 1)
    contrib_arr = np.clip(X_adj[:, 11], 0, 1)
    private_arr = np.clip(X_adj[:, 12], 0, 1)
    alpha_p_arr = np.clip(X_adj[:, 13], 0, 1)
    I0_arr      = np.clip(X_adj[:, 14], -1, 1)
    omega_arr   = np.clip(X_adj[:, 15], 0, 1)
    rho_pos_enc = X_adj[:, 16]
    rho_neg_enc = X_adj[:, 17]
    lam_enc     = X_adj[:, 18]
    eps_enc     = X_adj[:, 19]

    # Step 4: 离散化
    rho_pos_vals = [0, 0.5, 1, 2]; rho_neg_vals = [-0.5, 0, 0.5, 1, 2]
    lam_vals = [1, 0.5, 0.25, 0.125]; eps_vals = [0, 0.25, 0.5, 0.75]; W_vals = [3, 4, 5]

    def _discretize(vals, targets, enc):
        bins = np.linspace(0, 1, len(targets))
        idx_arr = np.digitize(np.clip(enc, 0, 0.9999), bins[1:-1])
        return np.array([targets[i] for i in idx_arr])

    rho_pos_arr = _discretize(rho_pos_vals, rho_pos_vals, rho_pos_enc)
    rho_neg_arr = _discretize(rho_neg_vals, rho_neg_vals, rho_neg_enc)
    lam_arr = _discretize(lam_vals, lam_vals, lam_enc)
    eps_arr = _discretize(eps_vals, eps_vals, eps_enc)
    W_arr = _discretize(W_vals, W_vals, X_adj[:, 20])

    # Step 5: 组装
    agents = []
    for i in range(n_agents):
        p = AgentParamsV2(
            alpha=round(float(alpha_arr[i]), 4), tau=round(float(tau_arr[i]), 4),
            sigma_s=round(float(sigma_arr[i]), 4),
            rho_pos=float(rho_pos_arr[i]), rho_neg=float(rho_neg_arr[i]),
            lam=float(lam_arr[i]), eps=float(eps_arr[i]),
            self_contrib=round(float(contrib_arr[i]), 4),
            theta=round(float(theta_arr[i]), 4), phi=round(float(phi_arr[i]), 4),
            W=int(W_arr[i]), alpha_p=round(float(alpha_p_arr[i]), 4),
            delta_s=round(float(delta_arr[i]), 4), xi=round(float(xi_arr[i]), 4),
            omega=round(float(omega_arr[i]), 4), I0=round(float(I0_arr[i]), 4),
            gamma=round(float(gamma_arr[i]), 4), nu=round(float(nu_arr[i]), 4),
            kappa=round(float(kappa_arr[i]), 4), eta=round(float(eta_arr[i]), 4),
            private_boundary=round(float(private_arr[i]), 4),
            E0_proposer=round(float(alpha_arr[i]), 4),
            E0_responder=round(float(tau_arr[i]), 4),
            alpha_r=round(1.0 - float(alpha_p_arr[i]), 4),
        )
        agents.append(p)
    return agents


# ============================================================
# 2. ARW-PE 记忆系统
# ============================================================

def init_memory_v2(params: AgentParamsV2) -> Dict:
    return {
        "R": params.I0,
        "E_adjusted_proposer_share": params.alpha,
        "E_adjusted_responder_min": params.tau,
        "EWMA_offer": None,
        "EWMA_endowment": None,
        "opponent_history": [],
        "is_unbalanced": False,
        "emotion_state": None,
        "emotion_trigger_round": None,
        "expected_offer_from_opponent": None,
        "last_round_was_rejected": False,
        "last_accepted": None,
        "round_as_proposer": 0,
        "unfairness_accumulator": 0.0,
        "inferred_opponent_xi": 0.3,
        "believed_opponent_ds": 0.3,
    }


# ============================================================
# 3. 调整量计算（宝箱机制专用）
# ============================================================

def compute_adjustments(params: AgentParamsV2, T_public: float,
                         p_self: float, g_self: float, g_other: float,
                         memory: Dict) -> Dict:
    """计算五类行为调整量"""
    S = T_public + 20.0  # 正向化盈余
    adj = {}

    # 3.1 贫富反应 / 禀赋敏感 (sigma_s → 老师维度4)
    adj['delta_risk'] = params.sigma_s * (T_public - 15.0) / 30.0

    # 3.2 私人边界性 (private_boundary → 老师维度5)
    private_dev = (p_self - 10.0) / 30.0
    adj['delta_private'] = params.private_boundary * private_dev * (-0.3)

    # 3.3 自我贡献 (self_contrib → 老师维度3)
    total_g = g_self + g_other
    contrib_ratio = g_self / max(abs(total_g), 1e-9) if abs(total_g) > 1e-9 else 0.5
    adj['delta_contrib'] = params.self_contrib * (contrib_ratio - 0.5) * 0.5

    # 3.4 互惠 (rho_pos/rho_neg → 老师维度6)
    R = memory.get("R", 0.0)
    adj['delta_recip'] = 0.0
    adj['recip_direction'] = ''
    if R > 0.05:
        adj['delta_recip'] = params.rho_pos * R * 0.3
        adj['recip_direction'] = 'positive'
    elif R < -0.05:
        adj['delta_recip'] = params.rho_neg * abs(R) * (-0.3) if params.rho_neg > 0 else 0
        adj['recip_direction'] = 'negative'

    # 3.5 内疚 (gamma)
    adj['delta_guilt'] = 0.0
    base_share = params.alpha + adj['delta_risk'] + adj['delta_private'] + \
                 adj['delta_contrib'] + adj['delta_recip']
    if base_share < 0.5:
        adj['delta_guilt'] = params.gamma * (0.5 - base_share) * 0.15

    return adj


# ============================================================
# 4. 提议函数 (Agent as proposer in chest game)
# ============================================================

def agent_propose_v2(params: AgentParamsV2, T_public: float,
                      p_self: float, g_self: float, g_other: float,
                      memory: Dict, contribution_share: Optional[float] = None,
                      round_in_partnership: int = 1) -> Tuple[float, float, Dict]:
    """Agent 作为提议者，返回 (A给对手, B给自己, debug_info)

    A + B = T_public, A >= -10, B >= -10
    """
    adj = compute_adjustments(params, T_public, p_self, g_self, g_other, memory)

    # Step 1: 基准 (alpha → 给对手的份额)
    alpha_eff = params.alpha

    # Step 2: 情境调整
    alpha_eff += adj['delta_risk'] + adj['delta_private'] + \
                 adj['delta_contrib'] + adj['delta_recip']

    # 宝箱贡献感 (类似 Event E)
    if contribution_share is not None:
        alpha_eff += (0.5 - contribution_share) * 0.3

    # Step 2.5: 规范底线 (nu)
    nu_floor = params.nu * 0.2
    if alpha_eff < nu_floor:
        alpha_eff = nu_floor

    # Step 3: 策略深度引导 (delta_s)
    target = alpha_eff
    if params.delta_s < 0.1:
        alpha_strategic = target
    else:
        remaining = max(2, 22 - round_in_partnership + 1)
        step = params.delta_s * (target - 0.5) / remaining
        alpha_strategic = clamp(0.5 + step * round_in_partnership, 0.0, 1.0)

    # Step 4: 内疚 (gamma)
    if alpha_strategic < 0.5 and params.gamma > 0:
        guilt_push = params.gamma * (0.5 - alpha_strategic) * 0.15
        alpha_strategic = clamp(alpha_strategic + guilt_push, 0.0, 1.0)

    # Step 5: 修复 (omega)
    R = memory.get("R", 0.0)
    if R < -0.5 and params.omega > 0 and random.random() < params.omega:
        alpha_strategic = max(alpha_strategic, 0.5 + params.omega * 0.4)

    # Step 6: 激进 (theta)
    if memory.get("is_unbalanced") and random.random() > params.theta:
        alpha_strategic = alpha_eff

    # Step 7: 情绪反冲 (xi)
    if memory.get("last_round_was_rejected") and params.xi > 0.3:
        backlash = params.xi * (1.0 - params.theta) * 0.15
        alpha_strategic = max(0.0, alpha_strategic - backlash)
        memory["emotion_state"] = "retaliating"
    elif memory.get("emotion_state") == "retaliating":
        memory["emotion_state"] = "cooling"
    elif memory.get("emotion_state") == "cooling":
        memory["emotion_state"] = None

    # Step 8: 随机 (eps)
    if random.random() < params.eps:
        alpha_final = random.random()
    else:
        alpha_final = alpha_strategic

    alpha_final = clamp(alpha_final, 0.0, 1.0)

    # Step 9: 输出 (A = 给对手, B = 给自己)
    S = T_public + 20.0
    A = -10.0 + alpha_final * S
    B = T_public - A
    A = max(A, -10.0)
    B = max(B, -10.0)

    debug = {**adj, 'alpha_final': alpha_final, 'surplus': S,
             'offer_share': (A + 10.0) / max(S, 1e-9),
             'absolute_offer_to_opponent': float(A)}
    return float(A), float(B), debug


# ============================================================
# 5. 响应函数 (Agent as responder)
# ============================================================

def agent_respond_v2(params: AgentParamsV2, offer_to_agent: float,
                      T_public: float, p_self: float,
                      g_self: float, g_other: float,
                      memory: Dict, round_in_partnership: int = 1) -> Tuple[bool, Dict]:
    """Agent 作为回应者，返回 (accept, debug_info)"""
    adj = compute_adjustments(params, T_public, p_self, g_self, g_other, memory)

    # Step 1: 基准接受阈值
    beta_eff = params.tau

    # Step 2: 情境调整
    beta_eff += adj['delta_risk'] + adj['delta_private'] + \
                adj['delta_contrib']
    # 互惠影响阈值（反向：慷慨对手→降低要求）
    R = memory.get("R", 0.0)
    if R > 0.05:
        beta_eff -= params.rho_pos * R * 0.15
    elif R < -0.05:
        if params.rho_neg > 0:
            beta_eff += params.rho_neg * abs(R) * 0.08  # 软化的报复

    # Step 3: 规范天花板 (nu)
    nu_ceil = 0.8 + params.nu * 0.2  # nu=1→ceiling=1.0, nu=0→ceiling=0.8
    if beta_eff > nu_ceil:
        beta_eff = nu_ceil

    # Step 4: 情绪激活 (xi)
    if memory.get("expected_offer_from_opponent") is not None:
        exp_offer = memory["expected_offer_from_opponent"]
        S = T_public + 20.0
        expected_share = (exp_offer + 10.0) / max(S, 1e-9)
        offered_share_val = (offer_to_agent + 10.0) / max(S, 1e-9)
        unfairness_gap = expected_share - offered_share_val
        if unfairness_gap > 0.1:
            anger = params.xi * unfairness_gap * 2.0
            beta_eff += anger * 0.4 if anger > 0 else 0

    # Step 5: 随机 (eps)
    if random.random() < params.eps:
        accept = random.random() < 0.5
    else:
        S = T_public + 20.0
        offered_share = clamp((offer_to_agent + 10.0) / max(S, 1e-9), 0.0, 1.0)
        accept = offered_share >= clamp(beta_eff, 0.0, 1.0)

    # 拒绝 = 终止合作（设计规则）
    should_terminate = not accept

    debug = {**adj, 'beta_eff': clamp(beta_eff, 0.0, 0.85),
             'surplus': T_public + 20.0, 'should_terminate': should_terminate}
    return accept, should_terminate, debug


def export_round_snapshot(params: AgentParamsV2, memory: Dict, round_num: int,
                           role: str) -> Dict:
    """导出每轮 Agent 内部状态快照（学习轨迹）"""
    return {
        "round": round_num, "role": role,
        "agent_R": round(memory.get("R", 0.0), 4),
        "agent_E_adj_proposer": round(memory.get("E_adjusted_proposer_share", params.alpha), 4),
        "agent_E_adj_responder": round(memory.get("E_adjusted_responder_min", params.tau), 4),
        "agent_emotion": memory.get("emotion_state"),
        "agent_is_unbalanced": memory.get("is_unbalanced", False),
        "agent_EWMA_offer": round(memory.get("EWMA_offer", params.alpha), 4) if memory.get("EWMA_offer") is not None else None,
    }


# ============================================================
# 6. ARW-PE 预期更新（移植自 Here）
# ============================================================

def update_expectation_v2(round_data: Dict, params: AgentParamsV2,
                           memory: Dict) -> Dict:
    """ARW-PE 更新对手印象 R 和调整预期 E_adjusted"""
    opponent_role = round_data["opponent_role"]
    observed = round_data["opponent_behavior"]
    endowment = round_data.get("endowment", 15.0)
    shock_type = round_data.get("shock_type")

    # Compute expected
    if opponent_role == "proposer":
        expected = 1.0 - memory["E_adjusted_proposer_share"]
    else:
        est_mao = memory["E_adjusted_responder_min"]
        if est_mao <= 0:
            expected = 0.99
        else:
            offer = round_data.get("offer_to_opponent", 0)
            endow_abs = max(abs(endowment), 1e-6)
            z = 15.0 * (offer - est_mao * endow_abs) / endow_abs
            expected = sigmoid(z)

    PE = observed - expected
    A_w = 1.0 + params.kappa if PE < 0 else 1.0
    w = params.alpha_p if opponent_role == "proposer" else params.alpha_r
    memory["R"] = clamp(memory["R"] + params.eta * w * A_w * PE, -1.0, 1.0)

    # Anchor regression
    memory["R"] = memory["R"] * 0.99

    # Flexibility (phi)
    recent = [h.get("behavior", 0.5) for h in memory["opponent_history"][-params.W:]]
    if len(recent) >= 3:
        mean_b = sum(recent) / len(recent)
        var_b = sum((b - mean_b) ** 2 for b in recent) / len(recent)
        cv = math.sqrt(var_b) / (mean_b + 1e-6)
        if cv < 0.3 and opponent_role == "proposer":
            opp_keep = 1.0 - mean_b
            memory["E_adjusted_proposer_share"] = \
                params.phi * opp_keep + (1.0 - params.phi) * memory["E_adjusted_proposer_share"]

    # Unbalance check
    gap_p = abs(memory["E_adjusted_proposer_share"] - params.E0_proposer)
    gap_r = abs(memory["E_adjusted_responder_min"] - params.E0_responder)
    memory["is_unbalanced"] = gap_p > 0.2 or gap_r > 0.2

    # Record
    memory["opponent_history"].append({
        "role": opponent_role, "behavior": observed,
        "offer": round_data.get("offer_to_opponent", 0),
        "endowment": endowment,
    })
    if len(memory["opponent_history"]) > 20:
        memory["opponent_history"].pop(0)

    # EWMA
    if opponent_role == "proposer":
        if memory["EWMA_offer"] is None:
            memory["EWMA_offer"] = observed
        else:
            memory["EWMA_offer"] = params.lam * observed + (1.0 - params.lam) * memory["EWMA_offer"]
        memory["expected_offer_from_opponent"] = expected * abs(endowment)

    return memory


# ============================================================
# 7. Agent 封装类
# ============================================================

class AgentV2:
    """20 参数 ARW-PE 智能体，含宝箱选择和随机触发"""

    def __init__(self, agent_id: int, params: AgentParamsV2):
        self.id = agent_id
        self.params = params
        self._rng = np.random.RandomState(agent_id)

    def init_memory(self) -> Dict:
        return init_memory_v2(self.params)

    def get_effective_params(self, pool=None) -> Tuple[AgentParamsV2, bool]:
        """维度 8: eps 触发时随机替换参数"""
        if self._rng.random() < self.params.eps:
            if pool is not None and len(pool) > 1:
                idx = self._rng.randint(0, len(pool))
                return pool[idx], True
        return self.params, False

    def select_chest(self, chest_values: List[float]) -> int:
        """盲选宝箱（不偷看价值，随机选）——探宝的核心规则"""
        return int(self._rng.randint(0, len(chest_values)))

    def propose(self, T_public, p_self, g_self, g_other, memory,
                contribution_share=None, round_in_partnership=1):
        return agent_propose_v2(self.params, T_public, p_self, g_self, g_other,
                                 memory, contribution_share, round_in_partnership)

    def respond(self, offer_to_agent, T_public, p_self, g_self, g_other,
                memory, round_in_partnership=1):
        return agent_respond_v2(self.params, offer_to_agent, T_public, p_self,
                                 g_self, g_other, memory, round_in_partnership)

    def update_memory(self, offer, T_public, memory):
        """更新 EWMA 和 ARW-PE"""
        S = T_public + 20.0
        if S > 0:
            G_t = clamp((offer + 10.0) / S, 0.0, 1.0)
        else:
            G_t = 0.5
        prev = memory.get("EWMA_generosity", 0.5)
        memory["EWMA_generosity"] = self.params.lam * G_t + (1.0 - self.params.lam) * prev
        return memory


# ============================================================
# 8. 快速测试
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("Agent V2 Quick Test")
    print("=" * 60)

    pool = generate_agent_pool_v2(n_agents=100, seed=42)
    print(f"Generated {len(pool)} agents")

    agent = AgentV2(0, pool[0])
    mem = agent.init_memory()

    print(f"\nAgent #0: alpha={agent.params.alpha:.2f}, tau={agent.params.tau:.2f}, "
          f"xi={agent.params.xi:.2f}, delta_s={agent.params.delta_s:.2f}")

    # Test propose
    A, B, dbg = agent.propose(T_public=15, p_self=10, g_self=12, g_other=8, memory=mem)
    print(f"\nPropose (T=15, p=10, g_self=12, g_other=8):")
    print(f"  A(to opponent)={A:.1f}, B(to self)={B:.1f}, sum={A+B:.1f}")
    print(f"  alpha_final={dbg['alpha_final']:.3f}")

    # Test respond
    accept, dbg2 = agent.respond(offer_to_agent=3, T_public=15, p_self=10,
                                  g_self=10, g_other=5, memory=mem)
    print(f"\nRespond (offer=3, T=15): accept={accept}, beta_eff={dbg2['beta_eff']:.3f}")

    # Test ARW-PE
    rd = {"opponent_role": "proposer", "opponent_behavior": 0.4,
          "offer_to_opponent": 6, "endowment": 15, "shock_type": None}
    mem = update_expectation_v2(rd, agent.params, mem)
    print(f"\nARW-PE update: R={mem['R']:.3f}")

    print("\nAll OK")
