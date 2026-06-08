#!/usr/bin/env python3
"""
合作探宝 — Flask 实验服务器 (Phase B-C)
==========================================
路由:
  /                    被试欢迎+知情同意
  /register            人口学+SVO
  /play                宝箱博弈
  /survey              事后问卷
  /thanks              结束页

  /admin/login         管理登录 (密码通过 TANBAO_ADMIN_PASSWORD 环境变量配置)
  /admin/dashboard     仪表盘
  /admin/export        数据导出
"""

import sys, os, random, time
import numpy as np
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, jsonify

# Agent engine — 从 ../code 加载引擎和对话模块
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'code'))
from agent_engine_v4 import (generate_agent_pool_v4, AgentV4, init_memory_v4,
    update_expectation_v4, agent_propose_v4, agent_respond_v4)
from dialogue_engine_v5 import (generate_proposer_message, generate_responder_message,
    generate_greeting)

app = Flask(__name__, template_folder='../code/templates')
app.secret_key = 'tanbao_probe_2026_' + os.urandom(8).hex()

# ======== Alpha 软上限：防止 alpha_eff 饱和到 1.0 ========
import math as _math

def propose_with_soft_ceiling(params, T_public, p_self, g_self, g_other, memory, **kwargs):
    """
    包装 agent_propose_v4，在 alpha_eff > 0.85 后施加渐进压缩。
    原始 alpha_eff 可以无限增长（互惠+R积累），但实际出价份额
    渐进收敛至 ~0.97，永远不会到达 1.0（全部给出+自己亏10）。
    """
    A, B, dbg = agent_propose_v4(params, T_public, p_self, g_self, g_other, memory, **kwargs)

    alpha_raw = dbg.get('alpha_final', 0.5)

    if alpha_raw > 0.85:
        excess = alpha_raw - 0.85
        # 指数衰减压缩: excess很大时只能渐进接近0.12上限
        compressed = 0.12 * (1.0 - _math.exp(-excess / 0.06))
        alpha_soft = 0.85 + compressed

        S = T_public + 20.0
        A_new = -10.0 + alpha_soft * S
        B_new = T_public - A_new
        A = float(max(A_new, -10.0))
        B = float(max(B_new, -10.0))
        dbg['alpha_final'] = round(alpha_soft, 4)
        dbg['alpha_raw'] = round(alpha_raw, 4)  # 保留原始值供日志分析

    return A, B, dbg

# ======== 全局状态 ========
PORT = int(os.environ.get('TANBAO_PORT', 8092))
ADMIN_PASSWORD = os.environ.get('TANBAO_ADMIN_PASSWORD', '1082')  # 生产环境请设置环境变量
DEBUG_MODE = os.environ.get('TANBAO_DEBUG', 'true').lower() == 'true'
AGENT_POOL = []
AGENT_STRATA = {}  # {'low': [indices], 'mid_low': [...], 'mid_high': [...], 'high': [...]}
game_sessions = {}  # {token: game_state}

def startup():
    global AGENT_POOL, AGENT_STRATA
    n = 2000
    AGENT_POOL = generate_agent_pool_v4(n_agents=n, seed=42)
    # v4.3: 按alpha四分位分层，用于保证被试遇到多样化Agent
    alphas = [p.alpha for p in AGENT_POOL]
    q25, q50, q75 = np.percentile(alphas, [25, 50, 75])
    AGENT_STRATA = {
        'low':      [i for i,a in enumerate(alphas) if a < q25],
        'mid_low':  [i for i,a in enumerate(alphas) if q25 <= a < q50],
        'mid_high': [i for i,a in enumerate(alphas) if q50 <= a < q75],
        'high':     [i for i,a in enumerate(alphas) if a >= q75],
    }
    print(f"[OK] Agent pool: {len(AGENT_POOL)} agents, strata: " +
          ", ".join([f"{k}:{len(v)}" for k,v in AGENT_STRATA.items()]))

def _pick_agent_for_subject(seen_strata):
    """分层Agent分配: 优先从未见过的alpha层选Agent, 确保被试遇到多样化行为"""
    available = [s for s in AGENT_STRATA.keys() if s not in seen_strata]
    if not available:
        available = list(AGENT_STRATA.keys())
    stratum = random.choice(available)
    idx = random.choice(AGENT_STRATA[stratum])
    return AGENT_POOL[idx], stratum

# ======== Auth ========
def admin_required(f):
    @wraps(f)
    def dec(*a,**kw):
        if not session.get('admin_auth'): return redirect(url_for('admin_login'))
        return f(*a,**kw)
    return dec
# ======== Player Routes ========
@app.route('/')
def welcome():
    return render_template('welcome_v4.1.html')
@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        code = request.form.get('subject_code') or f'S{random.randint(100,999)}'
        age = request.form.get('age', type=int)
        gender = request.form.get('gender','')
        education = request.form.get('education','')
        svo = request.form.get('svo_value', 50, type=int)
        if svo <= 15: cat = 'competitor'
        elif svo <= 40: cat = 'individualist'
        elif svo <= 65: cat = 'prosocial'
        elif svo <= 85: cat = 'prosocial_altruist'
        else: cat = 'altruist'
        session['subject'] = {'code':code,'age':age,'gender':gender,'education':education,'svo':svo,'svo_cat':cat}
        return redirect(url_for('play_page'))
    return render_template('register.html')
@app.route('/play')
def play_page():
    if not session.get('subject'): return redirect(url_for('welcome'))
    return render_template('play_v4.1.html')
@app.route('/survey', methods=['GET','POST'])
def survey():
    if not session.get('subject'): return redirect(url_for('welcome'))
    if request.method == 'POST':
        survey_data = {
            'fairness': request.form.get('fairness', type=int),
            'predictability': request.form.get('predictability', type=int),
            'like': request.form.get('like', type=int),
            'cooperation': request.form.get('cooperation', type=int),
            'open': request.form.get('open_ended',''),
        }
        session['survey_data'] = survey_data
        # 同步存入game_sessions，确保导出时包含问卷数据
        for token, gs in game_sessions.items():
            if gs.get('subject_code') == session['subject'].get('code'):
                gs['survey_data'] = survey_data
        return redirect(url_for('thanks'))
    return render_template('survey.html')
@app.route('/thanks')
def thanks():
    return render_template('thanks.html')
# ======== Admin Routes ========

@app.route('/admin/login', methods=['GET','POST'])
def admin_login():
    if request.method == 'POST':
        if request.form.get('password') == ADMIN_PASSWORD:
            session['admin_auth'] = True
            return redirect(url_for('admin_dashboard'))
        return '<h2 style="color:red">Wrong password</h2><a href="/admin/login">Back</a>'
    return '''<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Admin</title>
<style>body{font-family:sans-serif;display:flex;justify-content:center;align-items:center;height:100vh;background:#111;color:#ccc}
.box{background:#1a1a2e;padding:40px;border-radius:12px;text-align:center}
input{padding:10px;font-size:18px;text-align:center;width:200px;margin:16px 0}
button{padding:10px 24px;font-size:16px;cursor:pointer}</style></head><body>
<div class="box"><h2>Admin Login</h2><form method=post>
<input type=password name=password placeholder=Password autofocus><br>
<button>Login</button></form></div></body></html>'''
@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    sessions = {k[:12]:{'round':v.get('round',0),'partner':v.get('partner_round',0),
        'cumul':v.get('cumulative',0),'agent_id':v.get('agent_id')} for k,v in game_sessions.items()}
    return render_template('admin_dashboard.html', sessions=sessions, pool_size=len(AGENT_POOL))
@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_auth', None)
    return redirect(url_for('admin_login'))
@app.route('/admin/export')
@admin_required
def admin_export():
    all_logs = []
    all_surveys = []
    for token, gs in game_sessions.items():
        for log in gs.get('logs', []):
            log['session'] = token[:12]
            all_logs.append(log)
        if gs.get('survey_data'):
            all_surveys.append({
                'subject_code': gs.get('subject_code', ''),
                'session': token[:12],
                **gs['survey_data']
            })
    return jsonify({'count': len(all_logs), 'survey_count': len(all_surveys),
                    'data': all_logs, 'surveys': all_surveys})

# ======== Game API ========

def _get_gs():
    sid = request.headers.get('X-Session-Id','')
    return game_sessions.get(sid)

def _create_agent(params, agent_id=None):
    """创建Agent实例"""
    if agent_id is None:
        agent_id = random.randint(0, 99999)
    return AgentV4(agent_id, params)

@app.route('/api/init_session', methods=['POST'])
def api_init_session():
    """初始化对战会话 - 红方和蓝方各有一个独立的Agent"""
    if not session.get('subject'):
        return jsonify({'error': 'not_registered'}), 400
    if not AGENT_POOL:
        startup()

    # 为红方分配Agent
    red_params, red_stratum = _pick_agent_for_subject([])
    red_agent = _create_agent(red_params)
    red_memory = init_memory_v4(red_params)
    # 为蓝方分配一个不同的Agent
    blue_params, blue_stratum = _pick_agent_for_subject([])
    blue_agent = _create_agent(blue_params)
    blue_memory = init_memory_v4(blue_params)
    token = f"{id(red_agent)}_{int(time.time() * 1000)}"

    game_sessions[token] = {
        # 红方（原Human角色）
        'red_agent': red_agent,
        'red_params': red_params,
        'red_memory': red_memory,
        'red_cumulative': 0,
        'red_partner_cumul': 0,
        'red_id': red_agent.id,

        # 蓝方（原Agent角色）
        'blue_agent': blue_agent,
        'blue_params': blue_params,
        'blue_memory': blue_memory,
        'blue_cumulative': 0,
        'blue_partner_cumul': 0,
        'blue_id': blue_agent.id,

        # 共同状态
        'partner_round': 0,
        'round': 0,
        'partnership_active': True,
        'role_red_proposer': True,  # True: 红方提议, False: 蓝方提议
        'seen_strata_red': [red_stratum],
        'seen_strata_blue': [blue_stratum],
        'subject_code': session['subject'].get('code', ''),
        'logs': [],
        'session_log': [],  # 添加这个字段
        'current': {}
    }
    return jsonify({'session_token': token, 'status': 'ok'})

def _gen_chests():
    """生成宝箱 — 正态分布取整，公共均值10/σ5，私人均值5/σ2.5(公共一半)"""
    pub = [clamp_int(random.gauss(10, 5), -5, 25) for _ in range(9)]
    priv_red = [clamp_int(random.gauss(5, 2.5), -3, 13) for _ in range(3)]
    priv_blue = [clamp_int(random.gauss(5, 2.5), -3, 13) for _ in range(3)]
    return pub, priv_red, priv_blue


def clamp_int(val, lo, hi):
    """四舍五入取整并钳制到 [lo, hi] 范围内"""
    return max(lo, min(hi, round(val)))

@app.route('/api/new_round', methods=['POST'])
def api_new_round():
    gs = _get_gs()
    if not gs:
        return jsonify({'error': 'no_session'}), 400

    gs['round'] += 1

    if gs['round'] > 30:
        return jsonify({'phase': 'end', 'red_cumulative': gs['red_cumulative'],
                        'blue_cumulative': gs['blue_cumulative'], 'logs': gs['logs']})

    # 检查是否需要更换搭档
    if not gs.get('partnership_active'):
        print(f"\n=== 合作关系终止，更换双方 Agent ===")

        # ========== 更换红方 ==========
        old_red_id = gs['red_id']
        new_red_params, red_stratum = _pick_agent_for_subject(gs.get('seen_strata_red', []))
        if 'seen_strata_red' not in gs:
            gs['seen_strata_red'] = []
        gs['seen_strata_red'].append(red_stratum)
        new_red_agent = _create_agent(new_red_params)
        gs['red_agent'] = new_red_agent
        gs['red_params'] = new_red_params
        gs['red_memory'] = init_memory_v4(new_red_params)  # 传入参数
        gs['red_id'] = new_red_agent.id
        gs['red_partner_cumul'] = 0
        print(f"  红方更换: {old_red_id} -> {new_red_agent.id} (alpha={new_red_params.alpha})")

        # ========== 更换蓝方 ==========
        old_blue_id = gs['blue_id']
        new_blue_params, blue_stratum = _pick_agent_for_subject(gs.get('seen_strata_blue', []))
        if 'seen_strata_blue' not in gs:
            gs['seen_strata_blue'] = []
        gs['seen_strata_blue'].append(blue_stratum)
        new_blue_agent = _create_agent(new_blue_params)
        gs['blue_agent'] = new_blue_agent
        gs['blue_params'] = new_blue_params
        gs['blue_memory'] = init_memory_v4(new_blue_params)  # 传入参数
        gs['blue_id'] = new_blue_agent.id
        gs['blue_partner_cumul'] = 0
        print(f"  蓝方更换: {old_blue_id} -> {new_blue_agent.id} (alpha={new_blue_params.alpha})")

        # 重置共同状态
        gs['partner_round'] = 1
        gs['partnership_active'] = True
        gs['role_red_proposer'] = True  # 新搭档从红方提议开始

        # 生成蓝方问候语
        new_greeting = generate_greeting(new_blue_params)
        gs['pending_greeting'] = new_greeting

        gs['session_log'].append({
            'type': 'new_partner',
            'old_red_agent': old_red_id,
            'new_red_agent': new_red_agent.id,
            'old_blue_agent': old_blue_id,
            'new_blue_agent': new_blue_agent.id,
            'red_stratum': red_stratum,
            'blue_stratum': blue_stratum,
            'greeting': new_greeting
        })
        print(f"  新合作开始，第 {gs['partner_round']} 轮，红方先提议")

    else:
        gs['partner_round'] += 1

    # 生成宝箱
    pub, priv_red, priv_blue = _gen_chests()
    gs['chests'] = {
        'public': pub,
        'private_red': priv_red,
        'private_blue': priv_blue
    }

    red_is_proposer = gs['role_red_proposer']
    gs['current'] = {
        'phase': 'pick_public',
        'round': gs['round'],
        'partner_round': gs['partner_round'],
        'red_is_proposer': red_is_proposer
    }

    greeting = gs.pop('pending_greeting', None)

    return jsonify({
        'phase': 'pick_public',
        'round': gs['round'],
        'partner_round': gs['partner_round'],
        'n_public': 9,
        'n_private': 3,
        'red_is_proposer': red_is_proposer,
        'red_id': gs['red_id'],
        'blue_id': gs['blue_id'],
        'greeting': greeting,
    })

@app.route('/api/pick_public_chest', methods=['POST'])
def api_pick_public_chest():
    """双方盲选公共宝箱 - 红方选择（前端会模拟蓝方选择）"""
    gs = _get_gs()
    if not gs:
        return jsonify({'error': 'no_session'}), 400

    data = request.get_json()
    red_pick = int(data.get('chest_idx', 0))  # 红方选择的索引
    blue_pick = int(data.get('blue_chest_idx', (red_pick + random.randint(1, 8)) % 9))  # 蓝方随机选不同的

    chests = gs['chests']['public']
    g_red = chests[red_pick]
    g_blue = chests[blue_pick]

    gs['current'].update({
        'phase': 'pick_private',
        'g_red': g_red,
        'g_blue': g_blue,
        'red_public_pick': red_pick,
        'blue_public_pick': blue_pick,
    })

    # # 更新双方的记忆（公共宝箱结果）
    # # 红方记忆
    # gs['red_memory']['last_public_self'] = g_red
    # gs['red_memory']['last_public_opponent'] = g_blue
    # # 蓝方记忆
    # gs['blue_memory']['last_public_self'] = g_blue
    # gs['blue_memory']['last_public_opponent'] = g_red

    return jsonify({
        'phase': 'pick_private',
        'g_red': g_red,
        'g_blue': g_blue,
        'private_chests_count': 3,
    })


@app.route('/api/pick_private_chest', methods=['POST'])
def api_pick_private_chest():
    """双方盲选私人宝箱 - 只记录选择，不进行提议"""
    gs = _get_gs()
    if not gs:
        return jsonify({'error': 'no_session'}), 400

    data = request.get_json()
    red_pick = int(data.get('chest_idx', 0))
    blue_pick = int(data.get('blue_chest_idx', random.randint(0, 2)))

    priv_red = gs['chests']['private_red']
    priv_blue = gs['chests']['private_blue']

    p_red = priv_red[red_pick]
    p_blue = priv_blue[blue_pick]

    cur = gs['current']
    T_public = cur['g_red'] + cur['g_blue']
    red_is_proposer = cur['red_is_proposer']

    cur.update({
        'phase': 'negotiate',  # 改为 negotiate，表示进入分配阶段
        'T_public': T_public,
        'p_red': p_red,
        'p_blue': p_blue,
    })

    return jsonify({
        'phase': 'negotiate',
        'T_public': T_public,
        'g_red': cur['g_red'],
        'g_blue': cur['g_blue'],
        'p_red': p_red,
        'p_blue': p_blue,
        'red_is_proposer': red_is_proposer,
    })

@app.route('/api/auto_respond', methods=['POST'])
def api_auto_respond():
    """自动回应 - 红方和蓝方自动完成提议和回应"""
    gs = _get_gs()
    if not gs:
        return jsonify({'error': 'no_session'}), 400

    cur = gs['current']
    T = cur['T_public']
    red_is_proposer = cur['red_is_proposer']

    print(f"\n=== 第 {gs['round']} 轮 分配阶段 ===")
    print(f"红方提议者: {red_is_proposer}, 公共池: {T}")

    if red_is_proposer:
        # ========== 红方提议，蓝方回应 ==========
        print("--- 红方（提议者）出价 ---")

        # 1. 红方作为提议者出价
        red_mem = gs['red_memory']
        offer_to_blue_raw, _, dbg_raw = propose_with_soft_ceiling(
            gs['red_params'], T, cur['p_red'],
            cur['g_red'], cur['g_blue'], red_mem,
            round_in_partnership=gs['partner_round'],
            rng=gs['red_agent']._rng
        )
        # 取整：出价必须为整数，自留 = T - 出价（保证和约束）
        offer_to_blue = round(offer_to_blue_raw)
        red_keep = T - offer_to_blue
        # 损失厌恶守卫：提议者公共部分不能为负
        if red_keep < 0:
            red_keep = 0
            offer_to_blue = T
        print(f"红方出价: 给蓝方 {offer_to_blue}, 自留 {red_keep}")

        # 2. 蓝方作为回应者决策
        print("--- 蓝方（回应者）决策 ---")
        blue_mem = gs['blue_memory']

        # 更新蓝方的期望值
        share = blue_mem.get('EWMA_offer')
        if share is None:
            share = gs['blue_params'].alpha
        blue_mem['expected_offer_from_opponent'] = share * (T + 20.0) - 10.0

        accept, should_term, dbg = agent_respond_v4(
            gs['blue_params'], offer_to_blue, T,
            cur['p_blue'], cur['g_blue'], cur['g_red'], blue_mem,
            round_in_partnership=gs['partner_round'],
            rng=gs['blue_agent']._rng
        )
        print(f"蓝方{'接受' if accept else '拒绝'}了红方的出价")

        # 3. 计算收益
        if accept:
            pay_red = (T - offer_to_blue) + cur['p_red']
            pay_blue = offer_to_blue + cur['p_blue']
        else:
            pay_red = -10 + cur['p_red']
            pay_blue = -10 + cur['p_blue']

        # 4. 更新双方记忆
        # 4a. 更新蓝方记忆（作为回应者）
        offer_share_normalized = (offer_to_blue + 10.0) / max(T + 20.0, 1e-9)
        rd_blue_as_responder = {
            'opponent_role': 'proposer',
            'opponent_behavior': offer_share_normalized,
            'offer_to_opponent': offer_to_blue,
            'endowment': T,
            'shock_type': None
        }
        update_expectation_v4(rd_blue_as_responder, gs['blue_params'], blue_mem)
        blue_mem['last_accepted'] = accept

        # 4b. 更新红方记忆（作为提议者）
        opponent_behavior = 1 if accept else 0
        rd_red_as_proposer = {
            'opponent_role': 'responder',
            'opponent_behavior': opponent_behavior,
            'offer_to_opponent': offer_to_blue,
            'endowment': T,
            'shock_type': None
        }
        update_expectation_v4(rd_red_as_proposer, gs['red_params'], red_mem)
        red_mem['last_accepted'] = accept

        # 5. 生成对话
        blue_mem['partner_round'] = gs['partner_round']
        dialogue = generate_responder_message(
            gs['blue_params'], offer_to_blue, T,
            cur['p_blue'], cur['g_blue'], cur['g_red'], accept, blue_mem
        )

        # 保存到 current
        cur['red_offer_to_blue'] = offer_to_blue
        cur['red_offer_self'] = red_keep
        cur['accepted'] = accept

    else:
        # ========== 蓝方提议，红方回应 ==========
        print("--- 蓝方（提议者）出价 ---")

        # 1. 蓝方作为提议者出价
        blue_mem = gs['blue_memory']
        offer_to_red_raw, _, dbg_raw = propose_with_soft_ceiling(
            gs['blue_params'], T, cur['p_blue'],
            cur['g_blue'], cur['g_red'], blue_mem,
            round_in_partnership=gs['partner_round'],
            rng=gs['blue_agent']._rng
        )
        # 取整：出价必须为整数，自留 = T - 出价（保证和约束）
        offer_to_red = round(offer_to_red_raw)
        blue_keep = T - offer_to_red
        # 损失厌恶守卫：提议者公共部分不能为负
        if blue_keep < 0:
            blue_keep = 0
            offer_to_red = T
        print(f"蓝方出价: 给红方 {offer_to_red}, 自留 {blue_keep}")

        # 2. 红方作为回应者决策
        print("--- 红方（回应者）决策 ---")
        red_mem = gs['red_memory']

        # 更新红方的期望值
        share = red_mem.get('EWMA_offer')
        if share is None:
            share = gs['red_params'].alpha
        red_mem['expected_offer_from_opponent'] = share * (T + 20.0) - 10.0

        accept, should_term, dbg = agent_respond_v4(
            gs['red_params'], offer_to_red, T,
            cur['p_red'], cur['g_red'], cur['g_blue'], red_mem,
            round_in_partnership=gs['partner_round'],
            rng=gs['red_agent']._rng
        )
        print(f"红方{'接受' if accept else '拒绝'}了蓝方的出价")

        # 3. 计算收益
        if accept:
            pay_red = offer_to_red + cur['p_red']
            pay_blue = (T - offer_to_red) + cur['p_blue']
        else:
            pay_red = -10 + cur['p_red']
            pay_blue = -10 + cur['p_blue']

        # 4. 更新双方记忆
        # 4a. 更新红方记忆（作为回应者）
        offer_share_normalized = (offer_to_red + 10.0) / max(T + 20.0, 1e-9)
        rd_red_as_responder = {
            'opponent_role': 'proposer',
            'opponent_behavior': offer_share_normalized,
            'offer_to_opponent': offer_to_red,
            'endowment': T,
            'shock_type': None
        }
        update_expectation_v4(rd_red_as_responder, gs['red_params'], red_mem)
        red_mem['last_accepted'] = accept

        # 4b. 更新蓝方记忆（作为提议者）
        opponent_behavior = 1 if accept else 0
        rd_blue_as_proposer = {
            'opponent_role': 'responder',
            'opponent_behavior': opponent_behavior,
            'offer_to_opponent': offer_to_red,
            'endowment': T,
            'shock_type': None
        }
        update_expectation_v4(rd_blue_as_proposer, gs['blue_params'], blue_mem)
        blue_mem['last_accepted'] = accept

        # 5. 生成对话
        red_mem['partner_round'] = gs['partner_round']
        dialogue = generate_responder_message(
            gs['red_params'], offer_to_red, T,
            cur['p_red'], cur['g_red'], cur['g_blue'], accept, red_mem
        )

        # 保存到 current
        cur['blue_offer_to_red'] = offer_to_red
        cur['blue_offer_self'] = blue_keep
        cur['accepted'] = accept

    # 更新累计收益
    gs['red_cumulative'] = round(gs['red_cumulative'] + pay_red, 2)
    gs['red_partner_cumul'] = round(gs['red_partner_cumul'] + pay_red, 2)
    gs['blue_cumulative'] = round(gs['blue_cumulative'] + pay_blue, 2)
    gs['blue_partner_cumul'] = round(gs['blue_partner_cumul'] + pay_blue, 2)

    cur['payoff_red'] = round(pay_red, 2)
    cur['payoff_blue'] = round(pay_blue, 2)

    # 记录日志
    snap = {
        'red_R': round(gs['red_memory'].get('R', 0), 4),
        'blue_R': round(gs['blue_memory'].get('R', 0), 4),
        'red_alpha': gs['red_params'].alpha,
        'blue_alpha': gs['blue_params'].alpha,
        'red_EWMA': gs['red_memory'].get('EWMA_offer'),
        'blue_EWMA': gs['blue_memory'].get('EWMA_offer'),
    }
    gs['logs'].append({**cur, **snap, 'dialogue': dialogue})

    # 决定是否终止合作
    partnership_ends = not accept

    # 随机终止（接受后，第6轮起）
    if accept and gs['partner_round'] >= 6:
        p_term = min((gs['partner_round'] - 5) * 0.05, 0.40)
        if random.random() < p_term:
            partnership_ends = True
            print(f"随机终止合作，概率: {p_term:.2f}")

    # 翻转角色（下一轮交换提议者）
    gs['role_red_proposer'] = not gs['role_red_proposer']

    if partnership_ends:
        gs['partnership_active'] = False
        print("合作关系终止，下一轮更换蓝方")

    print(f"本轮结果: 红方获得 {pay_red:.1f}, 蓝方获得 {pay_blue:.1f}")
    print(f"红方累计: {gs['red_cumulative']:.1f}, 蓝方累计: {gs['blue_cumulative']:.1f}")
    print("=" * 50)

    return jsonify({
        'accepted': accept,
        'payoff_red': round(pay_red, 2),
        'payoff_blue': round(pay_blue, 2),
        'red_cumulative': gs['red_cumulative'],
        'blue_cumulative': gs['blue_cumulative'],
        'red_partner_cumul': gs['red_partner_cumul'],
        'blue_partner_cumul': gs['blue_partner_cumul'],
        'dialogue': dialogue,
        'partnership_ends': partnership_ends,
        'need_new_agent': partnership_ends,
        'offer_from_proposer': round(offer_to_blue if red_is_proposer else offer_to_red, 1),
        'proposer_is_red': red_is_proposer,
    })
@app.route('/api/get_game_state', methods=['POST'])
def api_get_game_state():
    """获取当前游戏状态（用于前端显示）"""
    gs = _get_gs()
    if not gs:
        return jsonify({'error': 'no_session'}), 400

    cur = gs.get('current', {})

    return jsonify({
        'round': gs['round'],
        'partner_round': gs['partner_round'],
        'phase': cur.get('phase', 'pick_public'),
        'red_cumulative': gs['red_cumulative'],
        'blue_cumulative': gs['blue_cumulative'],
        'red_partner_cumul': gs['red_partner_cumul'],
        'blue_partner_cumul': gs['blue_partner_cumul'],
        'g_red': cur.get('g_red'),
        'g_blue': cur.get('g_blue'),
        'p_red': cur.get('p_red'),
        'p_blue': cur.get('p_blue'),
        'T_public': cur.get('T_public'),
        'red_is_proposer': cur.get('red_is_proposer'),
        'red_offer_to_blue': cur.get('red_offer_to_blue'),
        'blue_offer_to_red': cur.get('blue_offer_to_red'),
        'red_id': gs['red_id'],
        'blue_id': gs['blue_id'],
    })


# ======== Startup ========
if __name__ == '__main__':
    print("=" * 60)
    print("  合作探宝 — Agent对战服务器 (红方 vs 蓝方)")
    print("=" * 60)
    startup()
    print(f"  被试: http://localhost:{PORT}")
    print(f"  管理: http://localhost:{PORT}/admin/login")
    if ADMIN_PASSWORD == '1082':
        print(f"  [WARN] Using default admin password. Set TANBAO_ADMIN_PASSWORD env var for production.")
    print("=" * 60)
    app.run(host='0.0.0.0', port=PORT, debug=DEBUG_MODE, use_reloader=False)
#-----------------