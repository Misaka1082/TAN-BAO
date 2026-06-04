"""
Agent 性格检测 v4.3 — 跨情境一致性 · 可区分性 · 参数可预测性
=============================================================
检测三个核心问题：
1. 同一Agent在不同情境下行为是否一致？（分半信度）
2. 不同Agent能否从行为上区分开来？（行为→参数映射）
3. 参数→行为的可预测性有多强？（R2）
"""
import sys, random, json, os
import numpy as np
from scipy import stats
sys.path.insert(0, '.')
from agent_engine_v4 import (generate_agent_pool_v4, AgentV4, init_memory_v4,
    agent_propose_v4, agent_respond_v4, update_expectation_v4)

V4_PARAMS = ['alpha','tau','sigma_s','rho','lam','eps','self_contrib','omega']

# ======== 生成多样测试情境 ========

def generate_scenarios(n=100, seed=999):
    """生成N个多样化情境（不同对手、宝箱值、角色）"""
    pool = generate_agent_pool_v4(200, seed=seed)
    rng = random.Random(seed)
    scenarios = []
    for i in range(n):
        opp = pool[rng.randint(0,199)]
        T = round(rng.uniform(-8, 45))
        ga = rng.uniform(-5,25); gb = rng.uniform(-5,25)
        pa = rng.uniform(-5,25); pb = rng.uniform(-5,25)
        role = 'proposer' if i % 2 == 0 else 'responder'
        scenarios.append({
            'opponent': opp,
            'T': T, 'ga': ga, 'gb': gb,
            'pa': pa, 'pb': pb, 'role': role,
        })
    return scenarios

# ======== 行为画像提取 ========

def extract_behavioral_profile(params, scenarios):
    """在多样化情境中提取13维行为画像"""
    mem = init_memory_v4(params)
    proposes = []; responds = []

    for s in scenarios:
        if s['role'] == 'proposer':
            A, _, _ = agent_propose_v4(params, s['T'], s['pa'], s['ga'], s['gb'], mem)
            offer_share = (A + 10.0) / max(s['T'] + 20.0, 1e-9)
            proposes.append({
                'offer_share': offer_share, 'T': s['T'],
                'ga': s['ga'], 'gb': s['gb'], 'pa': s['pa'],
            })
        else:
            opp = s['opponent']
            mem_opp = init_memory_v4(opp)
            A, _, _ = agent_propose_v4(opp, s['T'], s['pb'], s['gb'], s['ga'], mem_opp)
            accept, _, _ = agent_respond_v4(params, A, s['T'], s['pa'], s['ga'], s['gb'], mem)
            responds.append({
                'offer_from_opp': (A+10)/max(s['T']+20, 1e-9),
                'accepted': accept, 'T': s['T'],
            })

    # 聚合为13维行为画像
    offers = [p['offer_share'] for p in proposes]
    high_T = [p['offer_share'] for p in proposes if p['T'] > 20]
    low_T = [p['offer_share'] for p in proposes if p['T'] < 5]
    own_big = [p['offer_share'] for p in proposes if p['ga'] > p['gb'] + 3]
    opp_big = [p['offer_share'] for p in proposes if p['ga'] < p['gb'] - 3]

    accepts = [1 if r['accepted'] else 0 for r in responds]
    low_offer_acc = [1 if r['accepted'] else 0 for r in responds if r['offer_from_opp'] < 0.35]
    high_offer_acc = [1 if r['accepted'] else 0 for r in responds if r['offer_from_opp'] > 0.55]

    return np.array([
        np.mean(offers) if offers else 0.5,              # 0: avg_offer
        np.std(offers) if len(offers)>1 else 0,          # 1: offer_std
        np.mean(high_T) if high_T else 0.5,              # 2: highT_offer
        np.mean(low_T) if low_T else 0.5,                # 3: lowT_offer
        (np.mean(own_big) if own_big else 0.5) -         # 4: contrib_effect
        (np.mean(opp_big) if opp_big else 0.5),
        offers[0] if offers else 0.5,                    # 5: first_offer
        offers[-1]-offers[0] if len(offers)>1 else 0,    # 6: offer_trend
        np.mean(accepts) if accepts else 0.5,            # 7: accept_rate
        np.mean(low_offer_acc) if low_offer_acc else 0.5, # 8: low_offer_accept
        np.mean(high_offer_acc) if high_offer_acc else 1.0, # 9: high_offer_accept
        (np.mean(low_offer_acc) if low_offer_acc else 0.5) - # 10: threshold_steepness
        (np.mean(high_offer_acc) if high_offer_acc else 1.0),
        (np.mean(offers) if offers else 0.5) - 0.5,      # 11: fairness_deviation
        1.0 - (np.mean(accepts) if accepts else 0.5),    # 12: rejection_tendency
    ])

BEHAVIOR_NAMES = [
    'avg_offer','offer_std','highT_offer','lowT_offer','contrib_effect',
    'first_offer','offer_trend','accept_rate','low_offer_accept',
    'high_offer_accept','threshold_steepness','fairness_deviation','rejection_tendency',
]

# ======== MAIN ========

def personality_detection(n_agents=200):
    print("="*64)
    print("AGENT PERSONALITY DETECTION v4.3")
    print(f"{n_agents} agents × 100 diverse scenarios each")
    print("="*64)

    pool = generate_agent_pool_v4(1000, seed=42)
    rng = np.random.RandomState(123)
    sample = rng.choice(pool, size=n_agents, replace=False)

    # Generate scenarios
    print("\n[1] Generating 200 diverse scenarios (100 per split-half)...")
    scenarios_odd = generate_scenarios(100, seed=999)
    scenarios_even = generate_scenarios(100, seed=777)

    # Extract profiles
    print(f"\n[2] Profiling {n_agents} agents...")
    profiles_odd = []; profiles_even = []; param_vectors = []
    for i, p in enumerate(sample):
        po = extract_behavioral_profile(p, scenarios_odd)
        pe = extract_behavioral_profile(p, scenarios_even)
        profiles_odd.append(po)
        profiles_even.append(pe)
        param_vectors.append([getattr(p, n, 0) for n in V4_PARAMS])
        if (i+1) % 50 == 0: print(f"    {i+1}/{n_agents}")

    Y_odd = np.array(profiles_odd)
    Y_even = np.array(profiles_even)
    X_params = np.array(param_vectors)

    # ====== TEST 1: Split-half consistency ======
    print(f"\n{'='*64}")
    print("TEST 1: CROSS-SITUATIONAL CONSISTENCY (split-half)")
    print("="*64)

    consistency_rs = []
    for i in range(n_agents):
        r = np.corrcoef(Y_odd[i], Y_even[i])[0,1]
        if not np.isnan(r): consistency_rs.append(r)

    mean_consistency = np.mean(consistency_rs)
    print(f"  Mean split-half profile r: {mean_consistency:.3f}")
    print(f"  % agents w/ r>0.7: {sum(1 for r in consistency_rs if r>0.7)/len(consistency_rs)*100:.0f}%")
    print(f"  % agents w/ r>0.5: {sum(1 for r in consistency_rs if r>0.5)/len(consistency_rs)*100:.0f}%")
    verdict = "STRONG personality" if mean_consistency > 0.7 else \
              "MODERATE personality" if mean_consistency > 0.5 else "WEAK personality"
    print(f"  Verdict: {verdict}")

    # ====== TEST 2: Discriminability ======
    print(f"\n{'='*64}")
    print("TEST 2: DISCRIMINABILITY (behavior → param mapping)")
    print("="*64)

    from sklearn.metrics.pairwise import euclidean_distances
    Y_combined = Y_odd  # Use odd-half for discriminability test
    D_behavior = euclidean_distances(Y_combined, Y_combined)
    np.fill_diagonal(D_behavior, np.inf)

    X_scaled = (X_params - X_params.mean(0)) / X_params.std(0)
    D_param = euclidean_distances(X_scaled, X_scaled)
    np.fill_diagonal(D_param, np.inf)

    nearest_idx = np.argmin(D_behavior, axis=1)
    param_dist_to_nearest = np.array([D_param[i, nearest_idx[i]] for i in range(n_agents)])
    random_idx = np.array([np.random.choice([j for j in range(n_agents) if j!=i]) for i in range(n_agents)])
    param_dist_random = np.array([D_param[i, random_idx[i]] for i in range(n_agents)])

    avg_nearest = np.mean(param_dist_to_nearest)
    avg_random = np.mean(param_dist_random)
    ratio = avg_nearest / avg_random

    print(f"  Avg param distance to nearest behavioral neighbor: {avg_nearest:.3f}")
    print(f"  Avg param distance to random agent:                {avg_random:.3f}")
    print(f"  Ratio (lower=better discriminability):              {ratio:.2f}x")
    if avg_nearest < avg_random:
        print(f"  Verdict: AGENTS ARE DISCRIMINABLE [OK]")
    else:
        print(f"  Verdict: WEAK DISCRIMINABILITY [!]")

    # ====== TEST 3: Parameter predictiveness ======
    print(f"\n{'='*64}")
    print("TEST 3: PARAMETER PREDICTABILITY (R2)")
    print("="*64)

    from sklearn.linear_model import RidgeCV
    from sklearn.model_selection import cross_val_score

    Xs = (X_params - X_params.mean(0)) / X_params.std(0)

    for j, name in enumerate(BEHAVIOR_NAMES):
        y = Y_combined[:, j]
        if np.std(y) < 1e-6: continue
        model = RidgeCV(alphas=[0.1, 1.0, 10.0])
        scores = cross_val_score(model, Xs, y, cv=5, scoring='r2')
        r2 = np.mean(scores)
        stars = '[3]' if r2 > 0.3 else ('[2]' if r2 > 0.15 else ('[1]' if r2 > 0.05 else '[ ]'))
        print(f"  {name:<25s} R2={r2:+.3f} {stars}")

    # Overall multivariate R2
    from sklearn.multioutput import MultiOutputRegressor
    model = MultiOutputRegressor(RidgeCV(alphas=[1.0]))
    scores = cross_val_score(model, Xs, Y_combined, cv=5, scoring='r2')
    overall_r2 = np.mean(scores)
    print(f"\n  OVERALL multivariate R2: {overall_r2:+.3f}")
    print(f"  Params explain {overall_r2*100:.0f}% of behavioral variance")

    # ====== SUMMARY ======
    print(f"\n{'='*64}")
    print("PERSONALITY DETECTION SUMMARY")
    print("="*64)
    print(f"  1. Cross-situational consistency: {mean_consistency:.3f} ({verdict})")
    print(f"  2. Discriminability ratio:        {ratio:.2f}x (lower=better)")
    print(f"  3. Parameter predictiveness:      R2={overall_r2:+.3f} ({overall_r2*100:.0f}% of variance)")
    print()
    if mean_consistency > 0.5 and overall_r2 > 0.1:
        print("  >>> Agents have DETECTABLE PERSONALITIES <<<")
    else:
        print("  >>> Agent personalities are WEAK or INCONSISTENT <<<")

    return consistency_rs, overall_r2

if __name__ == '__main__':
    personality_detection(200)
