"""
[LEGACY — v3.0 历史参考，生产版本见 agent_engine_v4.py]
合作探宝 — 精简版智能体引擎 v3.0 (12参数)
=============================================
基于 AIC/BIC 分析，从20参数精简至12参数。
保留所有 ESSENTIAL+IMPORTANT+MARGINAL 参数，
将8个LOW贡献参数合并到保留参数中。

参数映射 (20→12):
  rho_neg + rho_pos → rho (统一互惠 [-0.5, 2])
  phi + theta → theta (耐心覆盖灵活)
  xi + omega → omega (修复覆盖情绪)
  gamma + nu → alpha (道德参数吸收到利他基线)
  eta → lam (学习率统一)
  delta_s, I0, private_boundary → 删除

保留: alpha, tau, sigma_s, rho, lam, eps, theta, omega,
       self_contrib, W, alpha_p, kappa (12参数)
"""
import math, random, json, os
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass
import numpy as np

def clamp(v, lo, hi): return max(lo, min(hi, v))
def sigmoid(z): z = max(-20, min(20, z)); return 1.0/(1.0+math.exp(-z))

@dataclass
class AgentParamsV3:
    alpha: float          # [0,1] 利他基准(吸收gamma+nu)
    tau: float            # [0,1] 公正需求
    sigma_s: float        # [-1,1] 贫富反应
    rho: float            # [-0.5,2] 统一互惠(负=负面互惠,正=正面互惠)
    lam: float            # [0,1] 记忆/学习率(吸收eta)
    eps: float            # [0,1] 随机性
    theta: float          # [0,1] 耐心/灵活(吸收phi)
    omega: float          # [0,1] 修复/情绪(吸收xi)
    self_contrib: float   # [0,1] 贡献权重
    W: int                # {3,4,5} 记忆窗口
    alpha_p: float        # [0,1] 提议者角色权重
    kappa: float          # [0,1] 负性偏差

def generate_agent_pool_v3(n_agents=10000, seed=42):
    """LHS + Iman-Conover 生成12参数池"""
    from scipy.stats.qmc import LatinHypercube
    from scipy.stats import beta as beta_dist
    rng = np.random.RandomState(seed)

    sampler = LatinHypercube(d=10, seed=seed+1)
    lhs = sampler.random(n=n_agents)

    def _ppf(u,a,b): return beta_dist.ppf(u,a,b)

    alpha_arr   = _ppf(lhs[:,0], 3, 3.5)  # 均值~0.46，略高于v2
    tau_arr     = _ppf(lhs[:,1], 2, 9)    # 强右偏：绝大多数宽容（均值~0.18）
    sigma_arr   = np.clip(rng.normal(0,0.25,n_agents), -1, 1)
    sigma_arr[rng.random(n_agents)<0.5] = 0.0
    theta_arr   = _ppf(lhs[:,2], 4, 2)
    omega_arr   = _ppf(lhs[:,3], 2.5, 3)
    contrib_arr = lhs[:,4]
    alpha_p_arr = _ppf(lhs[:,5], 5, 3)
    kappa_arr   = _ppf(lhs[:,6], 3, 3)
    # rho, lam, eps encoded as continuous for Iman-Conover
    rho_enc     = lhs[:,7]
    lam_enc     = lhs[:,8]
    eps_enc     = lhs[:,9]

    # Iman-Conover
    K = 12
    idx = {"alpha":0,"tau":1,"sigma":2,"theta":3,"omega":4,
           "contrib":5,"alpha_p":6,"kappa":7,"rho_enc":8,"lam_enc":9,"eps_enc":10,"W_enc":11}
    W_arr_raw = rng.choice([3,4,5], n_agents, p=[0.3,0.5,0.2])
    W_enc = (W_arr_raw - 3)/2.0

    X = np.column_stack([alpha_arr, tau_arr, sigma_arr, theta_arr, omega_arr,
                          contrib_arr, alpha_p_arr, kappa_arr, rho_enc, lam_enc, eps_enc, W_enc])

    target_corr = np.eye(K)
    pairs = [("alpha","tau",0.35),("alpha","rho_enc",0.15),("alpha","omega",0.20),
             ("sigma","alpha",0.15),("theta","omega",-0.20),("theta","tau",0.15)]
    for a,b,r in pairs:
        i,j = idx[a],idx[b]; target_corr[i,j]=r; target_corr[j,i]=r

    eigvals = np.linalg.eigvalsh(target_corr)
    if eigvals.min()<1e-6: target_corr += np.eye(K)*(abs(eigvals.min())+0.01)
    L = np.linalg.cholesky(target_corr)
    Z = rng.normal(0,1,(n_agents,K)) @ L.T
    X_adj = np.zeros_like(X)
    for k in range(K):
        order = np.argsort(np.argsort(Z[:,k]))
        X_adj[:,k] = np.sort(X[:,k])[order]

    alpha_arr = np.clip(X_adj[:,0],0,1); tau_arr = np.clip(X_adj[:,1],0,1)
    sigma_arr = np.clip(X_adj[:,2],-1,1); theta_arr = np.clip(X_adj[:,3],0,1)
    omega_arr = np.clip(X_adj[:,4],0,1); contrib_arr = np.clip(X_adj[:,5],0,1)
    alpha_p_arr = np.clip(X_adj[:,6],0,1); kappa_arr = np.clip(X_adj[:,7],0,1)

    # Discretize
    rho_vals = [-0.5,0,0.5,1,2]; lam_vals = [0.125,0.25,0.5,1]; eps_vals = [0,0.25,0.5,0.75]
    def _disc(vals, enc):
        bins = np.linspace(0,1,len(vals)); idx_arr = np.digitize(np.clip(enc,0,0.9999), bins[1:-1])
        return np.array([vals[i] for i in idx_arr])
    rho_arr = _disc(rho_vals, X_adj[:,8])
    lam_arr = _disc(lam_vals, X_adj[:,9])
    eps_arr = _disc(eps_vals, X_adj[:,10])
    W_arr = _disc([3,4,5], X_adj[:,11])

    agents = []
    for i in range(n_agents):
        agents.append(AgentParamsV3(
            alpha=round(float(alpha_arr[i]),4), tau=round(float(tau_arr[i]),4),
            sigma_s=round(float(sigma_arr[i]),4), rho=float(rho_arr[i]),
            lam=float(lam_arr[i]), eps=float(eps_arr[i]), theta=round(float(theta_arr[i]),4),
            omega=round(float(omega_arr[i]),4), self_contrib=round(float(contrib_arr[i]),4),
            W=int(W_arr[i]), alpha_p=round(float(alpha_p_arr[i]),4),
            kappa=round(float(kappa_arr[i]),4)))
    return agents

# ======== Memory ========
def init_memory_v3(params):
    return {"R":0.1,"E_adj_proposer":params.alpha,"E_adj_responder":params.tau,
            "EWMA_offer":None,"opponent_history":[],"is_unbalanced":False,
            "emotion_state":None,"last_accepted":None,"last_round_was_rejected":False,
            "round_as_proposer":0}

# ======== Adjustments ========
def compute_adjustments_v3(params, T_public, p_self, g_self, g_other, memory):
    adj = {}
    adj['delta_risk'] = params.sigma_s*(T_public-15.0)/30.0
    private_dev = (p_self-10.0)/30.0
    adj['delta_private'] = 0  # dropped: private_boundary
    total_g = g_self+g_other
    contrib_ratio = g_self/max(abs(total_g),1e-9) if abs(total_g)>1e-9 else 0.5
    adj['delta_contrib'] = params.self_contrib*(contrib_ratio-0.5)*0.5
    R = memory.get("R",0.0)
    adj['delta_recip'] = params.rho*R*0.3 if params.rho>0 else 0
    if params.rho<0 and R<-0.05:
        adj['delta_recip'] = params.rho*abs(R)*0.3
    return adj

# ======== Propose ========
def agent_propose_v3(params, T_public, p_self, g_self, g_other, memory, round_in_partnership=1):
    adj = compute_adjustments_v3(params, T_public, p_self, g_self, g_other, memory)
    alpha_eff = params.alpha
    alpha_eff += adj['delta_risk']+adj['delta_contrib']+adj['delta_recip']
    # Norm floor (吸收nu): 规范底线
    norm_floor = params.alpha*0.5 + 0.05
    if alpha_eff < norm_floor: alpha_eff = norm_floor
    # Guilt push (吸收gamma): 低于50%时向公平回调，力度与alpha成正比
    if alpha_eff < 0.5:
        guilt_strength = params.alpha*0.6 + 0.15
        alpha_eff += guilt_strength*(0.5-alpha_eff)*0.30
    alpha_eff = clamp(alpha_eff, 0.0, 1.0)

    R = memory.get("R",0.0)
    # Repair (omega)
    if R<-0.5 and params.omega>0 and random.random()<params.omega*0.5:
        alpha_eff = max(alpha_eff, 0.5+params.omega*0.4)
    # Impatience (theta)
    if memory.get("is_unbalanced") and random.random()>params.theta:
        alpha_eff = params.alpha
    # Emotion backlash (absorbed from xi into omega)
    if memory.get("last_round_was_rejected") and params.omega>0.3:
        backlash = params.omega*(1.0-params.theta)*0.15
        alpha_eff = max(0.0, alpha_eff-backlash)
        memory["emotion_state"] = "retaliating"
    elif memory.get("emotion_state")=="retaliating":
        memory["emotion_state"] = None
    # Randomness
    if random.random()<params.eps: alpha_eff = random.random()
    alpha_eff = clamp(alpha_eff, 0.0, 1.0)

    S = T_public+20.0
    A = -10.0+alpha_eff*S; B = T_public-A
    A = max(A, -10.0); B = max(B, -10.0)
    return float(A), float(B), {'alpha_final':alpha_eff}

# ======== Respond ========
def agent_respond_v3(params, offer_to_agent, T_public, p_self, g_self, g_other, memory, round_in_partnership=1):
    adj = compute_adjustments_v3(params, T_public, p_self, g_self, g_other, memory)
    beta_eff = params.tau
    beta_eff += adj['delta_risk']+adj['delta_contrib']
    R = memory.get("R",0.0)
    if params.rho>0 and R>0.05: beta_eff -= params.rho*R*0.15
    elif params.rho<0 and R<-0.05: beta_eff += abs(params.rho)*abs(R)*0.08
    # Emotional activation (omega)
    if memory.get("expected_offer_from_opponent") is not None:
        exp = memory["expected_offer_from_opponent"]
        S = T_public+20.0
        gap = (exp+10.0)/max(S,1e-9)-(offer_to_agent+10.0)/max(S,1e-9)
        if gap>0.1: beta_eff += params.omega*gap*0.8
    # Randomness
    if random.random()<params.eps: accept = random.random()<0.5
    else:
        S_v = T_public+20.0
        offered = clamp((offer_to_agent+10.0)/max(S_v,1e-9),0.0,1.0)
        # 更宽容的阈值天花板
        beta_clamped = clamp(beta_eff, 0.0, 0.75+params.alpha*0.1)
        accept = offered >= beta_clamped
    return accept, not accept, {'beta_eff':clamp(beta_eff,0.0,0.85)}

# ======== ARW-PE ========
def update_expectation_v3(round_data, params, memory):
    role = round_data["opponent_role"]; obs = round_data["opponent_behavior"]
    endow = round_data.get("endowment",15.0)
    if role=="proposer": expected = 1.0-memory["E_adj_proposer"]
    else:
        est = memory["E_adj_responder"]
        if est<=0: expected = 0.99
        else:
            z = 15.0*(round_data.get("offer_to_opponent",0)-est*abs(endow))/max(abs(endow),1e-6)
            expected = sigmoid(z)
    PE = obs-expected; A_w = 1.0+params.kappa if PE<0 else 1.0
    w = params.alpha_p if role=="proposer" else (1-params.alpha_p)
    memory["R"] = clamp(memory["R"]+params.lam*w*A_w*PE, -1.0, 1.0)
    memory["R"] *= 0.99
    recent = [h.get("behavior",0.5) for h in memory["opponent_history"][-params.W:]]
    if len(recent)>=3:
        mean_b = sum(recent)/len(recent)
        var_b = sum((b-mean_b)**2 for b in recent)/len(recent)
        cv = math.sqrt(var_b)/(mean_b+1e-6)
        if cv<0.3 and role=="proposer":
            memory["E_adj_proposer"]=params.theta*memory["E_adj_proposer"]+(1-params.theta)*(1-mean_b)
    memory["is_unbalanced"] = abs(memory["E_adj_proposer"]-params.alpha)>0.2
    memory["opponent_history"].append({"role":role,"behavior":obs,"offer":round_data.get("offer_to_opponent",0),"endowment":endow})
    if len(memory["opponent_history"])>20: memory["opponent_history"].pop(0)
    if role=="proposer":
        memory["EWMA_offer"] = params.lam*obs+(1-params.lam)*(memory.get("EWMA_offer") or obs)
        memory["expected_offer_from_opponent"] = expected*abs(endow)
    return memory

class AgentV3:
    def __init__(self, agent_id, params): self.id=agent_id; self.params=params; self._rng=np.random.RandomState(agent_id)
    def init_memory(self): return init_memory_v3(self.params)
    def select_chest(self, chest_values): return int(self._rng.randint(0,len(chest_values)))
    def propose(self, T,p,g1,g2,mem,r=1): return agent_propose_v3(self.params,T,p,g1,g2,mem,r)
    def respond(self,o,T,p,g1,g2,mem,r=1): return agent_respond_v3(self.params,o,T,p,g1,g2,mem,r)

# ======== Quick test ========
if __name__=="__main__":
    pool = generate_agent_pool_v3(100,42)
    print(f"Generated {len(pool)} agents")
    a = AgentV3(0,pool[0]); mem = a.init_memory()
    A,B,_ = a.propose(15,10,12,8,mem)
    accept,term,_ = a.respond(A,15,10,12,8,mem)
    print(f"alpha={pool[0].alpha:.2f} propose: A={A:.1f} B={B:.1f} respond: accept={accept}")
    print("v3 engine OK")
