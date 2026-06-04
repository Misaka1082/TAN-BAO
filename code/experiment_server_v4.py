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

# Agent engine
sys.path.insert(0, os.path.dirname(__file__))
from agent_engine_v4 import (generate_agent_pool_v4, AgentV4, init_memory_v4,
    update_expectation_v4, agent_propose_v4, agent_respond_v4)
from dialogue_engine_v5 import (generate_proposer_message, generate_responder_message,
    generate_greeting)

app = Flask(__name__)
app.secret_key = 'tanbao_probe_2026_' + os.urandom(8).hex()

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
    return render_template('welcome.html')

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
    return render_template('play.html')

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

@app.route('/api/init_session', methods=['POST'])
def api_init_session():
    if not session.get('subject'): return jsonify({'error':'not_registered'}), 400
    if not AGENT_POOL:
        startup()
    # v4.3: 分层Agent分配 — 确保被试遇到多样化行为
    agent_params, stratum = _pick_agent_for_subject([])
    agent_id = random.randint(0, 99999)
    agent = AgentV4(agent_id, agent_params)
    token = f"{id(agent)}_{int(time.time()*1000)}"
    game_sessions[token] = {
        'agent': agent,
        'agent_params': agent_params,
        'agent_memory': agent.init_memory(),
        'partner_round': 0,
        'round': 0,
        'cumulative': 0,
        'partner_human_cumul': 0,   # 当前搭档期间人类累计
        'partner_agent_cumul': 0,   # 当前搭档期间Agent累计
        'logs': [],
        'role_human_proposer': True,
        'partnership_active': True,
        'agent_id': agent.id,
        'session_log': [],
        'seen_strata': [stratum],
        'subject_code': session['subject'].get('code', ''),
    }
    return jsonify({'session_token': token, 'status': 'ok'})

def _gen_chests():
    pub = [random.randint(-5, 25) for _ in range(9)]
    priv_human = [random.randint(-5, 25) for _ in range(3)]
    priv_agent = [random.randint(-5, 25) for _ in range(3)]
    return pub, priv_human, priv_agent

@app.route('/api/new_round', methods=['POST'])
def api_new_round():
    gs = _get_gs()
    if not gs: return jsonify({'error':'no_session'}), 400

    gs['round'] += 1

    # 总轮数上限 30 轮，超限结束
    if gs['round'] > 30:
        return jsonify({'phase': 'end', 'cumulative': gs['cumulative'], 'logs': gs['logs']})

    if not gs.get('partnership_active'):
        old_agent_id = gs['agent_id']
        new_params, stratum = _pick_agent_for_subject(gs.get('seen_strata', []))
        if 'seen_strata' not in gs: gs['seen_strata'] = []
        gs['seen_strata'].append(stratum)
        new_agent = AgentV4(random.randint(0, 9999), new_params)
        gs['agent'] = new_agent
        gs['agent_params'] = new_params
        gs['agent_memory'] = new_agent.init_memory()
        gs['partner_round'] = 1
        gs['partnership_active'] = True
        gs['agent_id'] = new_agent.id
        gs['partner_human_cumul'] = 0   # 新搭档，重置累计
        gs['partner_agent_cumul'] = 0
        new_greeting = generate_greeting(new_params)
        gs['pending_greeting'] = new_greeting  # 暂存，下面统一使用
        gs['session_log'].append({'type':'new_partner','old_agent':old_agent_id,'new_agent':new_agent.id,'stratum':stratum,'greeting':new_greeting})
    else:
        gs['partner_round'] += 1

    # Generate chests (values hidden from everyone until picked)
    pub, priv_h, priv_a = _gen_chests()
    gs['chests'] = {'public': pub, 'private_human': priv_h, 'private_agent': priv_a}
    gs['current'] = {'phase': 'pick_public', 'round': gs['round'],
                     'partner_round': gs['partner_round']}

    human_is_proposer = gs['role_human_proposer']
    # 检查是否是新合作关系的第一轮（使用之前已生成的问候语，避免不一致）
    greeting = gs.pop('pending_greeting', None)
    return jsonify({
        'phase': 'pick_public',
        'round': gs['round'],
        'partner_round': gs['partner_round'],
        'n_public': 9, 'n_private': 3,
        'role': 'proposer' if human_is_proposer else 'responder',
        'selects_first': human_is_proposer,
        'agent_id': gs['agent_id'],
        'greeting': greeting,
    })

@app.route('/api/pick_public_chest', methods=['POST'])
def api_pick_public_chest():
    """盲选公共宝箱：玩家选一个，揭示价值"""
    gs = _get_gs()
    if not gs: return jsonify({'error':'no_session'}), 400
    data = request.get_json()
    human_pick = int(data.get('chest_idx', 0))
    chests = gs['chests']['public']
    g_human = chests[human_pick]  # 揭示价值

    # Agent 盲选公共宝箱（从剩余8个中随机选1个）
    agent = gs['agent']
    remaining_idx = [i for i in range(9) if i != human_pick]
    remaining_values = [chests[i] for i in remaining_idx]
    agent_choice_in_remaining = agent.select_chest(remaining_values)  # 盲选
    agent_pick = remaining_idx[agent_choice_in_remaining]
    g_agent = chests[agent_pick]

    gs['current'].update({
        'phase': 'pick_private',
        'g_human': g_human, 'g_agent': g_agent,
        'human_pick': human_pick, 'agent_pick': agent_pick,
    })

    return jsonify({
        'phase': 'pick_private',
        'g_human': g_human, 'g_agent': g_agent,
        'private_chests_count': 3,
    })

@app.route('/api/pick_private_chest', methods=['POST'])
def api_pick_private_chest():
    """盲选私人宝箱：玩家选一个，揭示价值"""
    gs = _get_gs()
    if not gs: return jsonify({'error':'no_session'}), 400
    data = request.get_json()
    human_pick = int(data.get('chest_idx', 0))
    priv = gs['chests']['private_human']
    p_human = priv[human_pick]

    # Agent 盲选私人宝箱
    agent = gs['agent']
    priv_a = gs['chests']['private_agent']
    agent_pick = agent.select_chest(priv_a)
    p_agent = priv_a[agent_pick]

    cur = gs['current']
    T_public = cur['g_human'] + cur['g_agent']  # 宝箱值均为整数，和自然为整数
    human_is_proposer = gs['role_human_proposer']

    cur.update({
        'phase': 'propose',
        'T_public': T_public,
        'p_human': p_human, 'p_agent': p_agent,
    })

    # If agent is proposer, auto-propose
    agent_proposal = None; dialogue = []
    if not human_is_proposer:
        mem = gs['agent_memory']
        A, B, dbg = agent_propose_v4(gs['agent_params'], T_public, p_agent, cur['g_agent'], cur['g_human'], mem,
                                      round_in_partnership=gs['partner_round'], rng=gs['agent']._rng)
        cur['agent_offer_A'] = A; cur['agent_offer_B'] = B
        cur['phase'] = 'respond'
        agent_proposal = {'A_to_human': round(A,1), 'B_to_agent': round(B,1)}
        mem['partner_round'] = gs['partner_round']  # 对话语境需要
        dialogue = generate_proposer_message(gs['agent_params'], T_public, p_agent, cur['g_agent'], cur['g_human'], A, mem)

    return jsonify({
        'phase': cur['phase'],
        'T_public': T_public,
        'g_human': cur['g_human'], 'g_agent': cur['g_agent'],
        'p_human': p_human, 'p_agent': p_agent,
        'agent_proposal': agent_proposal,
        'dialogue': dialogue,
    })

@app.route('/api/human_propose', methods=['POST'])
def api_human_propose():
    gs = _get_gs()
    if not gs: return jsonify({'error':'no_session'}), 400
    data = request.get_json()
    A_to_agent = float(data.get('A_to_agent', 0))
    cur = gs['current']
    T = cur['T_public']
    B_to_human = T - A_to_agent

    if A_to_agent < -10 or B_to_human < -10:
        return jsonify({'error': 'constraint_violation', 'msg': f'出价越界: A={A_to_agent:.0f}, B={B_to_human:.0f}, 双方须在[-10, T+10]区间'}), 400

    cur['human_offer_A'] = A_to_agent  # 给Agent的
    cur['human_offer_B'] = B_to_human  # 人类自留

    # Agent 响应（Agent是回应者，收到 A_to_agent）
    mem = gs['agent_memory']
    # share*(T+20)-10: 将[0,1]份额转为绝对出价金额
    ewma = mem.get('EWMA_offer')
    share = ewma if ewma is not None else gs['agent_params'].alpha
    mem['expected_offer_from_opponent'] = share * (T + 20.0) - 10.0
    accept, should_term, dbg = agent_respond_v4(gs['agent_params'], A_to_agent, T,
                                                  cur['p_agent'], cur['g_agent'], cur['g_human'], mem,
                                                  round_in_partnership=gs['partner_round'], rng=gs['agent']._rng)
    cur['agent_accepted'] = accept

    # 收益：
    #   接受 → 人类：B_to_human(自留) + p_human(私人) | Agent：A_to_agent(得到) + p_agent(私人)
    #   拒绝 → 双方公共=-10, 私人照旧
    if accept:
        pay_h = B_to_human + cur['p_human']
        pay_a = A_to_agent + cur['p_agent']
    else:
        pay_h = -10 + cur['p_human']
        pay_a = -10 + cur['p_agent']

    gs['cumulative'] = round(gs['cumulative'] + pay_h, 2)
    gs['partner_human_cumul'] = round(gs['partner_human_cumul'] + pay_h, 2)
    gs['partner_agent_cumul'] = round(gs['partner_agent_cumul'] + pay_a, 2)
    cur['payoff_human'] = round(pay_h, 2)
    cur['payoff_agent'] = round(pay_a, 2)

    # ARW-PE更新: 学习人类作为提议者的行为
    # (人类在本轮是提议者, Agent是回应者, 只需学习人类-as-proposer)
    # v4.3 fix: opponent_behavior归一化为[0,1]份额，与update_expectation_v4期望一致
    offer_share_normalized = (A_to_agent + 10.0) / max(T + 20.0, 1e-9)
    rd_r = {'opponent_role':'proposer','opponent_behavior':offer_share_normalized,
            'offer_to_opponent':A_to_agent,'endowment':T,'shock_type':None}
    update_expectation_v4(rd_r, gs['agent_params'], mem)
    mem['last_accepted'] = accept

    # Agent对话（作为回应者，收到 A_to_agent）
    mem['partner_round'] = gs['partner_round']  # 对话语境需要
    dialogue = generate_responder_message(gs['agent_params'], A_to_agent, T,
                                           cur['p_agent'], cur['g_agent'], cur['g_human'], accept, mem)

    # Log
    snap = {'agent_R': round(mem.get('R',0),4)}
    gs['logs'].append({**cur, **snap, 'dialogue': dialogue})

    return jsonify({
        'accepted': accept,
        'payoff_human': round(pay_h, 2),
        'payoff_agent': round(pay_a, 2),
        'cumulative': gs['cumulative'],
        'partner_human_cumul': gs['partner_human_cumul'],
        'partner_agent_cumul': gs['partner_agent_cumul'],
        'dialogue': dialogue,
        'p_agent': cur['p_agent'],
        'p_human': cur['p_human'],
    })

@app.route('/api/human_respond', methods=['POST'])
def api_human_respond():
    gs = _get_gs()
    if not gs: return jsonify({'error':'no_session'}), 400
    data = request.get_json()
    accept = bool(data.get('accept', True))
    cur = gs['current']

    A = cur['agent_offer_A']
    T = cur['T_public']
    pay_h = A if accept else -10
    pay_h += cur['p_human']
    pay_a = (T - A) if accept else -10
    pay_a += cur['p_agent']

    gs['cumulative'] = round(gs['cumulative'] + pay_h, 2)
    gs['partner_human_cumul'] = round(gs['partner_human_cumul'] + pay_h, 2)
    gs['partner_agent_cumul'] = round(gs['partner_agent_cumul'] + pay_a, 2)
    cur['payoff_human'] = round(pay_h, 2)
    cur['payoff_agent'] = round(pay_a, 2)
    cur['human_accepted'] = accept

    # ARW-PE
    mem = gs['agent_memory']
    rd_p = {'opponent_role':'responder','opponent_behavior':1 if accept else 0,
            'offer_to_opponent':A,'endowment':T,'shock_type':None}
    update_expectation_v4(rd_p, gs['agent_params'], mem)
    mem['last_accepted'] = accept

    snap = {'agent_R': round(mem.get('R',0),4)}
    gs['logs'].append({**cur, **snap})

    return jsonify({
        'accepted': accept,
        'payoff_human': round(pay_h, 2),
        'payoff_agent': round(pay_a, 2),
        'cumulative': gs['cumulative'],
        'partner_human_cumul': gs['partner_human_cumul'],
        'partner_agent_cumul': gs['partner_agent_cumul'],
        'p_agent': cur['p_agent'],
        'p_human': cur['p_human'],
    })

@app.route('/api/end_round', methods=['POST'])
def api_end_round():
    gs = _get_gs()
    if not gs: return jsonify({'error':'no_session'}), 400
    cur = gs.get('current', {})

    # 拒绝 → 立即终止合作
    accepted = cur.get('agent_accepted')
    if accepted is None:
        accepted = cur.get('human_accepted', True)
    partnership_ends = not accepted

    # 随机终止（接受后，第6轮起，v4.3: 提前防止过长的单一搭档）
    if accepted and gs['partner_round'] >= 6:
        p_term = min((gs['partner_round'] - 5) * 0.05, 0.40)
        if random.random() < p_term:
            partnership_ends = True

    # 每轮结束都翻转角色
    gs['role_human_proposer'] = not gs['role_human_proposer']

    if partnership_ends:
        gs['partnership_active'] = False

    return jsonify({
        'partnership_ends': partnership_ends,
        'need_new_agent': partnership_ends,
    })

# ======== Startup ========
if __name__ == '__main__':
    print("=" * 60)
    print("  合作探宝 — 实验服务器")
    print("=" * 60)
    startup()
    print(f"  被试: http://localhost:{PORT}")
    print(f"  管理: http://localhost:{PORT}/admin/login")
    if ADMIN_PASSWORD == '1082':
        print(f"  [WARN] Using default admin password. Set TANBAO_ADMIN_PASSWORD env var for production.")
    print("=" * 60)
    app.run(host='0.0.0.0', port=PORT, debug=DEBUG_MODE, use_reloader=False)
