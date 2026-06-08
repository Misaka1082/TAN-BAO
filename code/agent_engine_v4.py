"""
合作探宝 — 极简版智能体引擎 v4.3 (8参数 + 自适应期望 + 优化分布 + private对话)
============================================================================
v4.3 新增优化:
  - E_adj自适应: Agent缓慢更新对对手的长期基准期望（不再永远停留初始值）
  - 响应者期望修复: sigmoid factor 15→5，Agent从接受中也学到信息
  - 参数分布优化: rho零互惠20%→10%, sigma_s零膨胀50%→30%+分布加宽
  - 对话引擎: 私人宝箱价值触发自然语言（好宝箱→喜气/贪婪, 差宝箱→抱怨）
"""
import math, random
from typing import Dict, List, Tuple
from dataclasses import dataclass
import numpy as np

def clamp(v, lo, hi): return max(lo, min(hi, v))
def sigmoid(z): z = max(-20, min(20, z)); return 1.0/(1.0+math.exp(-z))

# 贡献归因全局系数: 控制 self_contrib 将 alpha_eff/beta_eff 推向 g_self/T 的速度
COEFF_CONTRIB = 0.5

@dataclass
class AgentParamsV4:
    alpha: float          # [0,1] 利他基准
    tau: float            # [0,1] 公正需求
    sigma_s: float        # [-1,1] 贫富反应
    rho: float            # [-0.5,2] 统一互惠
    lam: float            # [0,1] 记忆/学习率
    eps: float            # [0,1] 随机性
    self_contrib: float   # [0,1] 贡献权重
    omega: float          # [0,1] 修复/情绪

def generate_agent_pool_v4(n_agents=10000, seed=42):
    from scipy.stats.qmc import LatinHypercube
    from scipy.stats import beta as beta_dist
    rng = np.random.RandomState(seed)

    sampler = LatinHypercube(d=6, seed=seed+1)
    lhs = sampler.random(n=n_agents)
    def _ppf(u,a,b): return beta_dist.ppf(u,a,b)

    alpha_arr   = _ppf(lhs[:,0], 3, 3.5)
    tau_arr     = _ppf(lhs[:,1], 2.5, 3.5)    # v4.3: 原Beta(2,9)过偏→更平衡的分布
    sigma_arr   = np.clip(rng.normal(0,0.35,n_agents), -1, 1)
    sigma_arr[rng.random(n_agents)<0.30] = 0.0   # 30% zero-inflation (was 50%)
    omega_arr   = _ppf(lhs[:,2], 2.5, 3)
    contrib_arr = lhs[:,3]
    rho_enc     = lhs[:,4]
    eps_enc     = lhs[:,5]

    # Simple correlation induction (alpha-tau)
    K=8; X=np.column_stack([alpha_arr,tau_arr,sigma_arr,omega_arr,contrib_arr,rho_enc,eps_enc,
          rng.choice([0.125,0.25,0.5,1],n_agents,p=[0.15,0.35,0.3,0.2])])
    tgt=np.eye(K); tgt[0,1]=tgt[1,0]=0.35
    ev=np.linalg.eigvalsh(tgt)
    if ev.min()<1e-6: tgt+=np.eye(K)*(abs(ev.min())+0.01)
    L=np.linalg.cholesky(tgt); Z=rng.normal(0,1,(n_agents,K))@L.T
    Xa=np.zeros_like(X)
    for k in range(K):
        order=np.argsort(np.argsort(Z[:,k]))
        Xa[:,k]=np.sort(X[:,k])[order]

    alpha_arr=np.clip(Xa[:,0],0,1); tau_arr=np.clip(Xa[:,1],0,1)
    sigma_arr=np.clip(Xa[:,2],-1,1); omega_arr=np.clip(Xa[:,3],0,1)
    contrib_arr=np.clip(Xa[:,4],0,1)

    rho_vals=[-0.5,0,0.5,1,2]; eps_vals=[0,0.25,0.5,0.75]
    def _disc(vals,enc):
        bins=np.linspace(0,1,len(vals)+1)[1:-1]; idx=np.digitize(np.clip(enc,0,0.9999),bins)
        return np.array([vals[i] for i in idx])
    # v4.3: rho使用加权分布 (零互惠仅10%, 正互惠80%)
    rho_probs=[0.10,0.10,0.35,0.30,0.15]
    rho_bins=np.cumsum(rho_probs)[:-1]  # [0.1, 0.2, 0.55, 0.85]
    rho_idx=np.digitize(np.clip(Xa[:,5],0,0.9999),rho_bins)
    rho_arr=np.array([rho_vals[i] for i in rho_idx])
    eps_arr=_disc(eps_vals,Xa[:,6])
    lam_arr=_disc([0.125,0.25,0.5,1],Xa[:,7])

    agents=[]
    for i in range(n_agents):
        agents.append(AgentParamsV4(
            alpha=round(float(alpha_arr[i]),4), tau=round(float(tau_arr[i]),4),
            sigma_s=round(float(sigma_arr[i]),4), rho=float(rho_arr[i]),
            lam=float(lam_arr[i]), eps=float(eps_arr[i]),
            self_contrib=round(float(contrib_arr[i]),4), omega=round(float(omega_arr[i]),4)))
    return agents

def init_memory_v4(params):
    return {"R":0.1,"E_adj_proposer":params.alpha,"E_adj_responder":params.tau,
            "EWMA_offer":None,"opponent_history":[],"is_unbalanced":False,
            "last_accepted":None}

def agent_propose_v4(params, T_public, p_self, g_self, g_other, memory, round_in_partnership=1, rng=None):
    if rng is None: rng = random  # 默认使用模块级random（向后兼容）, 可传入random.Random(seed)实现复现
    alpha_eff = params.alpha
    # Stake sensitivity
    alpha_eff += params.sigma_s*(T_public-15.0)/30.0
    # Contribution: alpha_eff 向 "1 - 我的贡献占比" 收敛
    # g_self/T = 池子中我贡献的比例 → target_give = 1 - 我的比例 = 我该给对方多少
    if abs(T_public) >= 0.5:
        target_give = clamp(1.0 - g_self / T_public, 0.0, 1.0)
        alpha_eff += (target_give - alpha_eff) * params.self_contrib * COEFF_CONTRIB
    # Private chest effect (alpha-moderated, fixed coefficient — no new param)
    # alpha > 0.5: house money (windfall -> generous); alpha < 0.5: greed (windfall -> grab more)
    private_dev = (p_self - 10.0) / 30.0          # range [-0.5, +0.5]
    alpha_eff += 0.35 * (params.alpha - 0.5) * private_dev
    # Reciprocity
    R = memory.get("R",0.0)
    if params.rho>0 and R>0.05: alpha_eff += params.rho*R*0.3
    elif params.rho<0 and R<-0.05: alpha_eff += params.rho*abs(R)*0.3
    # Norm floor + guilt push (absorbed)
    alpha_eff = max(alpha_eff, params.alpha*0.5+0.05)
    if alpha_eff<0.5: alpha_eff += (params.alpha*0.6+0.15)*(0.5-alpha_eff)*0.30
    alpha_eff = clamp(alpha_eff, 0.0, 1.0)
    # Repair: R严重受损时概率性给出高额修复出价 (Gottman, 1999)
    if R<-0.3 and params.omega>0 and rng.random()<params.omega*0.5:  # v4.3: 阈值-0.5→-0.3
        alpha_eff = max(alpha_eff, 0.5+params.omega*0.5)
    # Randomness (eps): 随机出价但受物理约束——不能给超出池子的金额
    if rng.random()<params.eps:
        max_safe = clamp((T_public+10.0)/max(T_public+20.0,1e-9), 0.0, 1.0)
        alpha_eff=rng.random()*max_safe
    alpha_eff = clamp(alpha_eff, 0.0, 1.0)
    S = T_public+20.0; A=-10.0+alpha_eff*S; B=T_public-A
    return float(max(A,-10.0)), float(max(B,-10.0)), {'alpha_final':alpha_eff}

def agent_respond_v4(params, offer_to_agent, T_public, p_self, g_self, g_other, memory, round_in_partnership=1, rng=None):
    if rng is None: rng = random  # 默认使用模块级random, 可传入random.Random(seed)实现复现
    beta_eff = params.tau
    beta_eff += params.sigma_s*(T_public-15.0)/30.0
    # Contribution: beta_eff 向 "我的贡献占比" 收敛
    # g_self/T = 池子中我贡献的比例 → 贡献大→该多要(阈值升)
    if abs(T_public) >= 0.5:
        target_get = clamp(g_self / T_public, 0.0, 1.0)
        beta_eff += (target_get - beta_eff) * params.self_contrib * COEFF_CONTRIB
    # Private chest effect on acceptance threshold (alpha-moderated)
    private_dev = (p_self - 10.0) / 30.0
    beta_eff -= 0.25 * (params.alpha - 0.5) * private_dev
    R=memory.get("R",0.0)
    if params.rho>0 and R>0.05: beta_eff-=params.rho*R*0.15
    elif params.rho<0 and R<-0.05: beta_eff+=abs(params.rho)*abs(R)*0.08
    if memory.get("expected_offer_from_opponent") is not None:
        S=T_public+20.0; exp=memory["expected_offer_from_opponent"]
        gap=(exp+10.0)/max(S,1e-9)-(offer_to_agent+10.0)/max(S,1e-9)
        if gap>0.1: beta_eff+=params.omega*gap*1.2  # omega越高,情绪激活越强
    if rng.random()<params.eps*0.5: accept=rng.random()<0.5
    else:
        S_v=T_public+10.0; offered=clamp((offer_to_agent+10.0)/max(S_v,1e-9),0.0,1.0)
        accept=offered>=clamp(beta_eff,0.0,0.85+params.alpha*0.1)
    return accept, not accept, {'beta_eff':clamp(beta_eff,0.0,0.85)}

def update_expectation_v4(round_data, params, memory):
    role=round_data["opponent_role"]; obs=round_data["opponent_behavior"]
    endow=round_data.get("endowment",15.0)
    S = endow + 20.0  # 标准化过剩量，使用(endow+20)作为正确的份额分母
    if role=="proposer": expected=1.0-memory["E_adj_proposer"]
    else:
        est=memory["E_adj_responder"]
        expected=0.99 if est<=0 else sigmoid(5.0*(round_data.get("offer_to_opponent",0)-est*S)/max(S,1e-6))
    PE=obs-expected; w=0.6 if role=="proposer" else 0.4
    memory["R"]=clamp(memory["R"]+params.lam*w*PE*3.0,-1.0,1.0); memory["R"]*=0.995
    # v4.3: 缓慢更新对对手的长期基准期望 (E_adj)
    # 当对手提议时: 更新对其慷慨度的期望
    if role=="proposer":
        observed_keep = 1.0 - obs              # 对手自留的份额
        lr = params.lam * 0.08                 # v4.3: 学习率lam*8% (原5%, 15轮合作中收敛不足)
        memory["E_adj_proposer"] += lr * (observed_keep - memory["E_adj_proposer"])
    # 当对手回应时: 更新对其接受阈值的期望
    else:
        offer_to_opp = round_data.get("offer_to_opponent", 0)
        offer_share = (offer_to_opp + 10.0) / max(S, 1e-9)
        if obs < 0.5:  # 对手拒绝了
            # 对手的MAO高于我们的出价 → 上调期望
            if offer_share > memory["E_adj_responder"]:
                lr = params.lam * 0.15
                memory["E_adj_responder"] += lr * (offer_share - memory["E_adj_responder"])
        # 接受时小幅下调 (对手可能比我们想的更宽容)
        elif offer_share < memory["E_adj_responder"] - 0.05:
            lr = params.lam * 0.03
            memory["E_adj_responder"] += lr * (offer_share - memory["E_adj_responder"])
    memory["is_unbalanced"]=abs(memory["E_adj_proposer"]-params.alpha)>0.2
    memory["opponent_history"].append({"role":role,"behavior":obs,"offer":round_data.get("offer_to_opponent",0),"endowment":endow})
    if len(memory["opponent_history"])>20: memory["opponent_history"].pop(0)
    if role=="proposer":
        memory["EWMA_offer"]=params.lam*obs+(1-params.lam)*(memory.get("EWMA_offer") if memory.get("EWMA_offer") is not None else obs)
        # expected是[0,1]份额, 转为绝对出价: share*(T+20)-10
        memory["expected_offer_from_opponent"]=expected*(endow+20.0)-10.0
    return memory

class AgentV4:
    def __init__(self,agent_id,params):
        self.id=agent_id; self.params=params
        self._rng_np = np.random.RandomState(agent_id)  # 用于宝箱选择
        self._rng = random.Random(agent_id)              # 用于决策随机性(可复现)
    def init_memory(self): return init_memory_v4(self.params)
    def select_chest(self,chest_values):
        """盲选宝箱: 仅使用chest_values长度随机选取索引, 不看具体值→保证盲选协议"""
        return int(self._rng_np.randint(0,len(chest_values)))
    def propose(self,T,p,g1,g2,mem,r=1):
        return agent_propose_v4(self.params,T,p,g1,g2,mem,r, rng=self._rng)
    def respond(self,o,T,p,g1,g2,mem,r=1):
        return agent_respond_v4(self.params,o,T,p,g1,g2,mem,r, rng=self._rng)

if __name__=="__main__":
    pool=generate_agent_pool_v4(100,42); print(f"v4: {len(pool)} agents")
    a=AgentV4(0,pool[0]); mem=a.init_memory()
    A,B,_=a.propose(15,10,12,8,mem)
    accept,_,_=a.respond(A,15,10,12,8,mem)
    print(f"alpha={pool[0].alpha:.2f} propose: A={A:.1f} B={B:.1f} respond: accept={accept}")
    print("v4 engine OK")
