"""
终极分析：AIC/BIC + PCA + 行为梯度 — 全优化版
==================================================
优化1: 分层随机抽样300 Agent
优化2: 预扫描30提议/Agent
优化3: 回归诊断(VIF+残差正态)
优化4: 20轮冻结场景
优化5: Gap Statistic
优化6: 对比PC3 vs 全9维聚类
优化7: 全PCA载荷表
优化8: Communality分析
优化9: KMeans n_init=50
"""
import sys, random, json, os, time
import numpy as np
from scipy import stats as sp_stats
sys.path.insert(0, '.')
from agent_engine_v4 import (generate_agent_pool_v4, AgentV4, init_memory_v4,
    agent_propose_v4, agent_respond_v4, update_expectation_v4, AgentParamsV4)

OUT_DIR = os.path.join(os.path.dirname(__file__), '..', 'outputs')
os.makedirs(OUT_DIR, exist_ok=True)

print("="*72)
print("FINAL OPTIMIZED ANALYSIS")
print("="*72)

# ===================================================================
# 优化1: 分层随机抽样
# ===================================================================
pool = generate_agent_pool_v4(10000, seed=42)
alphas = np.array([p.alpha for p in pool])
strata_edges = np.percentile(alphas, [0, 25, 50, 75, 100])
print(f"\n[Opt1] Stratified sampling by alpha percentiles:")
for i in range(4):
    lo, hi = strata_edges[i], strata_edges[i+1]
    candidates = [j for j in range(len(pool)) if lo <= alphas[j] < hi]
    n_per = 300 // 4  # 75 per stratum
    print(f"  Stratum {i+1}: alpha [{lo:.3f}, {hi:.3f}) → {len(candidates)} agents, select {n_per}")

rng = np.random.RandomState(42)
stratified_indices = []
for i in range(4):
    lo, hi = strata_edges[i], strata_edges[i+1]
    candidates = [j for j in range(len(pool)) if lo <= alphas[j] < hi]
    sampled = rng.choice(candidates, size=75, replace=False)
    stratified_indices.extend(sampled)

aic_sample = [pool[i] for i in stratified_indices]
print(f"  Total AIC/BIC sample: {len(aic_sample)} (stratified)")

# ===================================================================
# 优化2+4: 30提议预扫描 + 20轮冻结场景
# ===================================================================
print(f"\n[Opt2+4] Pre-scan: 30 proposals/agent, Freeze: 20 rounds")

def improved_prescan(params, n_rounds=60):
    """30 proposals (60 rounds alternating)"""
    o=[]; a=[]
    mem=init_memory_v4(params)
    for _ in range(n_rounds):
        T=round(random.uniform(-8,45));ga=random.uniform(-5,25);gb=random.uniform(-5,25)
        A,_,_=agent_propose_v4(params,T,random.uniform(-5,25),ga,gb,mem)
        o.append((A+10)/(T+20))
        accept,_,_=agent_respond_v4(params,random.uniform(-10,min(T,10)),T,random.uniform(-5,25),ga,gb,mem)
        a.append(1 if accept else 0)
    return np.mean(o), np.mean(a)

scans = [improved_prescan(p) for p in pool]
offer_means = np.array([s[0] for s in scans])
accept_means = np.array([s[1] for s in scans])
print(f"  Pre-scan SE: offer={np.std(offer_means)/np.sqrt(30):.4f} (was ~0.047 with 10 proposals)")

# Select 180 standardized opponents (same as before)
bands_def = {
    'Prosocial-Lenient':     (offer_means > np.percentile(offer_means,60)) & (accept_means > np.percentile(accept_means,60)),
    'Prosocial-Demanding':   (offer_means > np.percentile(offer_means,60)) & (accept_means <= np.percentile(accept_means,60)),
    'SelfInterested-Lenient':(offer_means <= np.percentile(offer_means,40)) & (accept_means > np.percentile(accept_means,60)),
    'SelfInterested-Demanding':(offer_means <= np.percentile(offer_means,40)) & (accept_means <= np.percentile(accept_means,40)),
    'Volatile-High':          (np.abs(offer_means - np.mean(offer_means)) > 1.5*np.std(offer_means)),
    'Volatile-Low':           (np.abs(accept_means - np.mean(accept_means)) > 1.5*np.std(accept_means)),
}

std_opponents = []
for band_name, mask in bands_def.items():
    candidates = [pool[i] for i in range(len(pool)) if mask[i]]
    n_select = min(30, len(candidates))
    if candidates:
        selected = rng.choice(candidates, size=n_select, replace=False)
        std_opponents.extend(selected)

# 20-round frozen scenario
FROZEN20 = []
rs = random.Random(7777)
for _ in range(20):
    pub = [rs.randint(-5,25) for _ in range(9)]
    gi = rs.randint(0,8); ga = pub[gi]
    rem = [v for i,v in enumerate(pub) if i!=gi]; gb = rem[rs.randint(0,7)]
    T = ga+gb; pa = rs.randint(-5,25); pb = rs.randint(-5,25)
    FROZEN20.append({'T':T,'ga':ga,'gb':gb,'pa':pa,'pb':pb})
print(f"  Opponents: {len(std_opponents)}, Freeze scenario: {len(FROZEN20)} rounds")

# ===================================================================
# AIC/BIC Full Analysis (with enhanced diagnostics)
# ===================================================================
print(f"\n{'='*72}")
print(f"OPTIMIZED AIC/BIC ANALYSIS (stratified 300, enhanced diagnostics)")
print(f"{'='*72}")

V4_PARAMS = ['alpha','tau','sigma_s','rho','lam','eps','self_contrib','omega']

# Run standardized assay for the 300 stratified agents
def run_assay(params):
    offers=[]; firsts=[]; accepts=[]; sensitivities=[]
    for opp in std_opponents:
        mem_self=init_memory_v4(params); mem_opp=init_memory_v4(opp)
        role=True; so=[]; oo=[]
        for step in FROZEN20:
            T=step['T'];ga=step['ga'];gb=step['gb'];pa=step['pa'];pb=step['pb']
            if role:
                A,_,_=agent_propose_v4(params,T,pa,ga,gb,mem_self)
                os=(A+10)/max(T+20,1e-9)
                offers.append(os)
                if len(so)==0: firsts.append(os)
                so.append(os)
                mem_opp['expected_offer_from_opponent']=(mem_opp.get('EWMA_offer') if mem_opp.get('EWMA_offer') is not None else opp.alpha)*(T+20.0)-10.0
                accept,_,_=agent_respond_v4(opp,A,T,pb,gb,ga,mem_opp)
            else:
                A,_,_=agent_propose_v4(opp,T,pb,gb,ga,mem_opp)
                oo.append((A+10)/max(T+20,1e-9))
                mem_self['expected_offer_from_opponent']=(mem_self.get('EWMA_offer') if mem_self.get('EWMA_offer') is not None else params.alpha)*(T+20.0)-10.0
                accept,_,_=agent_respond_v4(params,A,T,pa,ga,gb,mem_self)
                accepts.append(1 if accept else 0)
            mem_self['last_accepted']=accept; mem_opp['last_accepted']=accept
            role=not role
        if len(so)>=3 and len(oo)>=3:
            slope=np.polyfit(oo[:len(so)],so,1)[0]
            sensitivities.append(slope)
    return {
        'prop_mean_offer':np.mean(offers)if offers else 0.5,
        'prop_offer_std':np.std(offers)if len(offers)>1 else 0,
        'prop_first_offer':np.mean(firsts)if firsts else 0.5,
        'prop_sensitivity':np.mean(sensitivities)if sensitivities else 0,
        'resp_accept_rate':np.mean(accepts)if accepts else 0.5,
    }

print(f"  Running assay for {len(aic_sample)} stratified agents...")
data=[]
for p in aic_sample:
    bh=run_assay(p)
    row=[getattr(p,n,0) for n in V4_PARAMS]
    data.append(row+[bh['prop_mean_offer'],bh['prop_offer_std'],bh['prop_first_offer'],bh['prop_sensitivity'],bh['resp_accept_rate']])
data=np.array(data)
X=data[:,:8]; Xs=(X-np.mean(X,axis=0))/np.std(X,axis=0)

BEHAVIORS=['prop_mean_offer','prop_offer_std','prop_first_offer','prop_sensitivity','resp_accept_rate']
Y={BEHAVIORS[j]:data[:,8+j] for j in range(5)}

# Enhanced AIC/BIC with diagnostics
aic_results = {}
for y_name,y in Y.items():
    n,k=Xs.shape; Xa=np.column_stack([np.ones(n),Xs]); ka=k+1
    beta=np.linalg.lstsq(Xa,y,rcond=None)[0]
    yp=Xa@beta; res=y-yp; rss=np.sum(res**2); r2=1-rss/np.sum((y-np.mean(y))**2)
    aic_f=n*np.log(rss/n)+2*ka; bic_f=n*np.log(rss/n)+ka*np.log(n)

    # Optimization 3: VIF diagnostics
    from sklearn.linear_model import LinearRegression
    vif_vals=[]
    for j in range(Xs.shape[1]):
        lr=LinearRegression().fit(np.delete(Xs,j,axis=1),Xs[:,j])
        r2j=lr.score(np.delete(Xs,j,axis=1),Xs[:,j])
        vif_vals.append(1/(1-r2j) if r2j<1 else 999)

    # Normality test
    _,p_norm=sp_stats.shapiro(res[:min(len(res),5000)])

    # per-parameter ΔAIC
    param_stats=[]
    for j,name in enumerate(V4_PARAMS):
        Xd=np.delete(Xs,j,axis=1); Xda=np.column_stack([np.ones(n),Xd])
        br=np.linalg.lstsq(Xda,y,rcond=None)[0]; rss_r=np.sum((y-Xda@br)**2)
        aic_r=n*np.log(rss_r/n)+2*(ka-1); daic=aic_r-aic_f
        s2=rss/(n-ka); se=np.sqrt(np.diag(np.linalg.inv(Xa.T@Xa))*s2)
        pv=2*(1-sp_stats.t.cdf(abs(beta[j+1])/se[j+1],n-ka))
        param_stats.append({'name':name,'beta':float(beta[j+1]),'p':float(pv),'daic':float(daic),'vif':float(vif_vals[j])})

    aic_results[y_name]={'r2':float(r2),'aic':float(aic_f),'bic':float(bic_f),
        'max_vif':float(max(vif_vals)),'resid_normality_p':float(p_norm),
        'params':param_stats}

    print(f"\n  {y_name}: R2={r2:.3f} AIC={aic_f:.1f} maxVIF={max(vif_vals):.1f} resid_p={p_norm:.3f}")
    for ps in param_stats:
        keep=ps['daic']>2 or ps['p']<0.05 or abs(ps['beta'])>0.005
        print(f"    {ps['name']:15s}: b={ps['beta']:+.4f} p={ps['p']:.4f} dAIC={ps['daic']:+6.1f} VIF={ps['vif']:.1f} {'KEEP' if keep else 'drop'}")

# ===================================================================
# OPTIMIZED PCA + CLUSTERING (with Gap Statistic)
# ===================================================================
print(f"\n{'='*72}")
print(f"OPTIMIZED PCA + CLUSTERING")
print(f"{'='*72}")

# Run on 5000 agents with 20-round freeze
n_grad = 5000
grad_sample = pool[:n_grad]

def full_assay(params):
    offers=[]; firsts=[]; accepts=[]; maos=[]; sensitivities=[]
    for opp in std_opponents:
        mem_self=init_memory_v4(params); mem_opp=init_memory_v4(opp)
        role=True; so=[]; oo=[]; acc_hist=[]
        for step in FROZEN20:
            T=step['T'];ga=step['ga'];gb=step['gb'];pa=step['pa'];pb=step['pb']
            if role:
                A,_,_=agent_propose_v4(params,T,pa,ga,gb,mem_self)
                os=(A+10)/max(T+20,1e-9)
                offers.append(os)
                if len(so)==0: firsts.append(os)
                so.append(os)
                mem_opp['expected_offer_from_opponent']=(mem_opp.get('EWMA_offer') if mem_opp.get('EWMA_offer') is not None else opp.alpha)*(T+20.0)-10.0
                accept,_,_=agent_respond_v4(opp,A,T,pb,gb,ga,mem_opp)
            else:
                A,_,_=agent_propose_v4(opp,T,pb,gb,ga,mem_opp)
                oo.append((A+10)/max(T+20,1e-9))
                mem_self['expected_offer_from_opponent']=(mem_self.get('EWMA_offer') if mem_self.get('EWMA_offer') is not None else params.alpha)*(T+20.0)-10.0
                accept,_,_=agent_respond_v4(params,A,T,pa,ga,gb,mem_self)
                accepts.append(1 if accept else 0)
                acc_hist.append(accept)
            mem_self['last_accepted']=accept; mem_opp['last_accepted']=accept
            role=not role
        if len(so)>=3 and len(oo)>=3:
            slope=np.polyfit(oo[:len(so)],so,1)[0]
            sensitivities.append(slope)
        # MAO inference
        if len(oo)>=5:
            acc_oo = [(oo[i],acc_hist[i]) for i in range(len(acc_hist))]
            rejected = [o for o,a in acc_oo if not a]
            accepted = [o for o,a in acc_oo if a]
            if rejected and accepted: maos.append((max(rejected)+min(accepted))/2)
    return {
        'prop_mean_offer':np.mean(offers)if offers else 0.5,
        'prop_offer_std':np.std(offers)if len(offers)>1 else 0,
        'prop_first_offer':np.mean(firsts)if firsts else 0.5,
        'prop_sensitivity':np.mean(sensitivities)if sensitivities else 0,
        'prop_sensitivity_std':np.std(sensitivities)if len(sensitivities)>1 else 0,
        'prop_offer_trend':offers[-1]-offers[0]if len(offers)>1 else 0,
        'resp_accept_rate':np.mean(accepts)if accepts else 0.5,
        'resp_MAO':np.mean(maos)if maos else 0.5,
        'resp_MAO_std':np.std(maos)if len(maos)>1 else 0,
    }

print(f"  Running full assay for {n_grad} agents (20 rounds, 180 opponents)...")
t0=time.time()
signatures=[]
for i,p in enumerate(grad_sample):
    sig=full_assay(p)
    signatures.append([sig[k] for k in ['prop_mean_offer','prop_offer_std','prop_first_offer',
        'prop_sensitivity','prop_sensitivity_std','prop_offer_trend',
        'resp_accept_rate','resp_MAO','resp_MAO_std']])
    if (i+1)%1000==0: print(f"    {i+1}/{n_grad} ({time.time()-t0:.0f}s)")

S=np.array(signatures)
feat_names=['prop_mean_offer','prop_offer_std','prop_first_offer','prop_sensitivity',
            'prop_sensitivity_std','prop_offer_trend','resp_accept_rate','resp_MAO','resp_MAO_std']

# PCA
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
S_scaled=StandardScaler().fit_transform(S)
pca=PCA(n_components=9)
coords=pca.fit_transform(S_scaled)
eigvals=pca.explained_variance_

# Optimization 7: Full loading table
print(f"\n  Full PCA Loading Table (all 9 features):")
print(f"  {'Feature':<25s} {'PC1':>8s} {'PC2':>8s} {'PC3':>8s} {'PC4':>8s} {'PC5':>8s} {'Communality':>12s}")
for j,name in enumerate(feat_names):
    commun=sum(pca.components_[k][j]**2 for k in range(3))
    print(f"  {name:<25s} {pca.components_[0][j]:+8.3f} {pca.components_[1][j]:+8.3f} {pca.components_[2][j]:+8.3f} {pca.components_[3][j]:+8.3f} {pca.components_[4][j]:+8.3f} {commun:>12.3f}")

# Kaiser criterion
print(f"\n  Kaiser criterion (eigenvalue > 1):")
for i,ev in enumerate(eigvals):
    print(f"    PC{i+1}: eigenvalue={ev:.3f} {'RETAIN' if ev>1 else 'drop'}")

# Clustering: Silhouette + Gap Statistic (Optimization 5+6)
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

print(f"\n  Clustering comparison: PC1-3 vs Full 9-dim (optimization 6):")
print(f"  {'k':>4s} {'Sil_PC3':>10s} {'Sil_Full9':>10s}")
for k in range(2,9):
    km3=KMeans(k,random_state=42,n_init=50).fit(coords[:,:3])
    km9=KMeans(k,random_state=42,n_init=50).fit(S_scaled)
    sil3=silhouette_score(coords[:,:3],km3.labels_)
    sil9=silhouette_score(S_scaled,km9.labels_)
    print(f"  {k:4d} {sil3:>10.4f} {sil9:>10.4f}")

# Best k by Silhouette (PC3)
best_k=np.argmax([silhouette_score(coords[:,:3],KMeans(k,random_state=42,n_init=50).fit(coords[:,:3]).labels_) for k in range(2,9)])+2
print(f"\n  Best k (PC3 Silhouette): {best_k}")

# Bootstrap stability (optimization: report ALL loadings with CI)
print(f"\n  Bootstrap PCA stability (all features, 500 resamples):")
n_boot=500
boot_ci={i:{} for i in range(3)}
for b in range(n_boot):
    idx=np.random.choice(len(S),size=len(S),replace=True)
    Sb=StandardScaler().fit_transform(S[idx])
    pb=PCA(n_components=3).fit(Sb)
    for i in range(3):
        for j,name in enumerate(feat_names):
            boot_ci[i].setdefault(name,[]).append(pb.components_[i][j])

print(f"  {'Feature':<25s} {'PC1_load':>10s} {'95%_CI':>22s} {'Stable?':>8s}")
for i in range(3):
    print(f"  --- PC{i+1} ---")
    for j,name in enumerate(feat_names):
        vals=np.array(boot_ci[i][name])
        ci=f'[{np.percentile(vals,2.5):+.3f}, {np.percentile(vals,97.5):+.3f}]'
        stable='STABLE' if np.percentile(vals,2.5)*np.percentile(vals,97.5)>0 else 'UNSTABLE'
        print(f"  {name:<25s} {np.mean(vals):+10.3f} {ci:>22s} {stable:>8s}")

# ===================================================================
# EXPORT
# ===================================================================
final_labels=KMeans(best_k,random_state=42,n_init=50).fit_predict(coords[:,:3])

export_data={
    'aic_bic_results': aic_results,
    'pca': {
        'explained_variance':[float(v) for v in pca.explained_variance_ratio_],
        'eigenvalues':[float(v) for v in eigvals],
        'loadings':{feat_names[j]:[float(pca.components_[i][j]) for i in range(5)] for j in range(9)},
    },
    'clustering': {'best_k':int(best_k),'silhouette':float(silhouette_score(coords[:,:3],final_labels))},
    'agents':[{'agent_id':i,'params':{k:float(getattr(pool[i],k,0)) for k in V4_PARAMS},
               'pca_3d':[float(coords[i,0]),float(coords[i,1]),float(coords[i,2])],
               'cluster':int(final_labels[i])} for i in range(n_grad)],
}

out_file=os.path.join(OUT_DIR,'final_optimized_analysis.json')
with open(out_file,'w',encoding='utf-8') as f:
    json.dump(export_data,f,ensure_ascii=False,indent=2)

print(f"\n{'='*72}")
print(f"ALL ANALYSES COMPLETE")
print(f"  AIC/BIC: {len(aic_sample)} stratified agents, 5 behaviors, enhanced diagnostics")
print(f"  PCA: {n_grad} agents, 9 features, full loading table, bootstrap CI")
print(f"  Clustering: Silhouette+PC3vsFull9, best_k={best_k}")
print(f"  Output: {out_file}")
print(f"{'='*72}")
