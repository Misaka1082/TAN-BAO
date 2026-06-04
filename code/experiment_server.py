#!/usr/bin/env python3
"""
[LEGACY — v2 历史参考，生产版本见 experiment_server_v4.py]
合作探宝 — Flask 实验服务器 (Phase B-C)
==========================================
路由:
  /                    被试欢迎+知情同意
  /register            人口学+SVO
  /play                宝箱博弈
  /survey              事后问卷
  /thanks              结束页

  /admin/login         管理登录 (密码1082)
  /admin/dashboard     仪表盘
  /admin/export        数据导出
"""

import sys, os, json, random, math, time
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, jsonify

# Agent engine
sys.path.insert(0, os.path.dirname(__file__))
from agent_engine_v2 import (generate_agent_pool_v2, AgentV2, init_memory_v2,
    update_expectation_v2, agent_propose_v2, agent_respond_v2, export_round_snapshot)
from dialogue_engine_v2 import (generate_proposer_message, generate_responder_message,
    generate_randomness_message, generate_greeting, get_personality_profile)

app = Flask(__name__)
app.secret_key = 'tanbao_probe_2026_' + os.urandom(8).hex()

# ======== 全局状态 ========
PORT = 8091
AGENT_POOL = []
game_sessions = {}  # {token: game_state}

def startup():
    global AGENT_POOL
    n = 2000
    try:
        AGENT_POOL = generate_agent_pool_v2(n_agents=n, seed=42)
        print(f"[OK] Agent pool: {len(AGENT_POOL)} agents")
    except Exception as e:
        print(f"[WARN] Pool gen failed: {e}, using simple pool")
        AGENT_POOL = generate_agent_pool_v2(n_agents=n, seed=42)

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
        code = request.form.get('subject_code', f'S{random.randint(100,999)}')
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
        session['survey_data'] = {
            'fairness': request.form.get('fairness', type=int),
            'predictability': request.form.get('predictability', type=int),
            'like': request.form.get('like', type=int),
            'cooperation': request.form.get('cooperation', type=int),
            'open': request.form.get('open_ended',''),
        }
        return redirect(url_for('thanks'))
    return render_template('survey.html')

@app.route('/thanks')
def thanks():
    return render_template('thanks.html')

# ======== Admin Routes ========

@app.route('/admin/login', methods=['GET','POST'])
def admin_login():
    if request.method == 'POST':
        if request.form.get('password') == '1082':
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

@app.route('/admin/export')
@admin_required
def admin_export():
    all_logs = []
    for token, gs in game_sessions.items():
        for log in gs.get('logs', []):
            log['session'] = token[:12]
            all_logs.append(log)
    return jsonify({'count': len(all_logs), 'data': all_logs})

# ======== Game API ========

def _get_gs():
    sid = request.headers.get('X-Session-Id','')
    return game_sessions.get(sid)

@app.route('/api/init_session', methods=['POST'])
def api_init_session():
    if not session.get('subject'): return jsonify({'error':'not_registered'}), 400
    if not AGENT_POOL:
        startup()
    # Pick random agent
    agent_params = AGENT_POOL[random.randint(0, len(AGENT_POOL)-1)]
    agent_id = random.randint(0, 99999)
    agent = AgentV2(agent_id, agent_params)
    token = f"{id(agent)}_{int(time.time()*1000)}"
    game_sessions[token] = {
        'agent': agent,
        'agent_params': agent_params,
        'agent_memory': agent.init_memory(),
        'partner_round': 0,
        'round': 0,
        'cumulative': 0,
        'logs': [],
        'role_human_proposer': True,  # starts as proposer in partnership round 1
        'partnership_active': True,
        'agent_id': agent.id,
        'session_log': [],
    }
    return jsonify({'session_token': token, 'status': 'ok'})

def _gen_chests():
    pub = [round(random.uniform(-5,25), 1) for _ in range(9)]
    priv_human = [round(random.uniform(-5,25), 1) for _ in range(3)]
    priv_agent = [round(random.uniform(-5,25), 1) for _ in range(3)]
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
        new_params = AGENT_POOL[random.randint(0, len(AGENT_POOL)-1)]
        new_agent = AgentV2(random.randint(0, 9999), new_params)
        gs['agent'] = new_agent
        gs['agent_params'] = new_params
        gs['agent_memory'] = new_agent.init_memory()
        gs['partner_round'] = 1
        gs['partnership_active'] = True
        gs['agent_id'] = new_agent.id
        greeting = generate_greeting(new_params)
        gs['session_log'].append({'type':'new_partner','old_agent':old_agent_id,'new_agent':new_agent.id,'greeting':greeting})
    else:
        gs['partner_round'] += 1

    # Generate chests (values hidden from everyone until picked)
    pub, priv_h, priv_a = _gen_chests()
    gs['chests'] = {'public': pub, 'private_human': priv_h, 'private_agent': priv_a}
    gs['current'] = {'phase': 'pick_public', 'round': gs['round'],
                     'partner_round': gs['partner_round']}

    human_is_proposer = gs['role_human_proposer']
    # 检查是否是新合作关系的第一轮
    greeting = None
    if gs['partner_round'] == 1:
        greeting = generate_greeting(gs['agent_params'])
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
    T_public = round(cur['g_human'] + cur['g_agent'])  # 整数，避免浮点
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
        mem['last_round_was_rejected'] = mem.get('last_accepted') is False
        A, B, dbg = agent_propose_v2(gs['agent_params'], T_public, p_agent, cur['g_agent'], cur['g_human'], mem,
                                      round_in_partnership=gs['partner_round'])
        cur['agent_offer_A'] = A; cur['agent_offer_B'] = B
        cur['phase'] = 'respond'
        agent_proposal = {'A_to_human': round(A,1), 'B_to_agent': round(B,1)}
        dialogue = generate_proposer_message(gs['agent_params'], T_public, p_agent, cur['g_agent'], cur['g_human'], A, mem)

    return jsonify({
        'phase': cur['phase'],
        'T_public': T_public,
        'g_human': cur['g_human'], 'g_agent': cur['g_agent'],
        'p_human': p_human, 'p_agent': p_agent,
        'agent_proposal': agent_proposal,
        'dialogue': dialogue,
        'all_public_values': gs['chests']['public'],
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
        return jsonify({'error': 'constraint_violation', 'msg': '双方最低为-10'}), 400

    cur['human_offer_A'] = A_to_agent  # 给Agent的
    cur['human_offer_B'] = B_to_human  # 人类自留

    # Agent 响应（Agent是回应者，收到 A_to_agent）
    mem = gs['agent_memory']
    mem['expected_offer_from_opponent'] = (mem.get('EWMA_offer') or gs['agent_params'].alpha) * T
    accept, should_term, dbg = agent_respond_v2(gs['agent_params'], A_to_agent, T,
                                                  cur['p_agent'], cur['g_agent'], cur['g_human'], mem,
                                                  round_in_partnership=gs['partner_round'])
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
    cur['payoff_human'] = round(pay_h, 2)
    cur['payoff_agent'] = round(pay_a, 2)

    # ARW-PE更新
    rd_p = {'opponent_role':'responder','opponent_behavior':1 if accept else 0,
            'offer_to_opponent':A_to_agent,'endowment':T,'shock_type':None}
    update_expectation_v2(rd_p, gs['agent_params'], mem)
    rd_r = {'opponent_role':'proposer','opponent_behavior':A_to_agent/max(abs(T),1e-6),
            'offer_to_opponent':A_to_agent,'endowment':T,'shock_type':None}
    update_expectation_v2(rd_r, gs['agent_params'], mem)
    mem['last_accepted'] = accept

    # Agent对话（作为回应者，收到 A_to_agent）
    dialogue = generate_responder_message(gs['agent_params'], A_to_agent, T,
                                           cur['p_agent'], cur['g_agent'], cur['g_human'], accept, mem)

    # Log
    snap = export_round_snapshot(gs['agent_params'], mem, gs['partner_round'], 'responder')
    gs['logs'].append({**cur, **snap, 'dialogue': dialogue})

    return jsonify({
        'accepted': accept,
        'payoff_human': round(pay_h, 2),
        'payoff_agent': round(pay_a, 2),
        'cumulative': gs['cumulative'],
        'dialogue': dialogue,
        'private_agent_chest': cur['p_agent'],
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
    cur['payoff_human'] = round(pay_h, 2)
    cur['payoff_agent'] = round(pay_a, 2)
    cur['human_accepted'] = accept

    # ARW-PE
    mem = gs['agent_memory']
    rd_p = {'opponent_role':'responder','opponent_behavior':1 if accept else 0,
            'offer_to_opponent':A,'endowment':T,'shock_type':None}
    update_expectation_v2(rd_p, gs['agent_params'], mem)
    mem['last_accepted'] = accept

    snap = export_round_snapshot(gs['agent_params'], mem, gs['partner_round'], 'proposer')
    gs['logs'].append({**cur, **snap})

    return jsonify({
        'accepted': accept,
        'payoff_human': round(pay_h, 2),
        'payoff_agent': round(pay_a, 2),
        'cumulative': gs['cumulative'],
        'private_agent_chest': cur['p_agent'],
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

    # 随机终止（接受后，第11轮起）
    if accepted and gs['partner_round'] >= 11:
        p_term = (gs['partner_round'] - 10) * 0.02
        if random.random() < p_term:
            partnership_ends = True

    # 每轮结束都翻转角色
    gs['role_human_proposer'] = not gs['role_human_proposer']

    if partnership_ends:
        gs['partnership_active'] = False
        # 新合作延续当前角色交替（role 已被 toggle，直接保留）
        gs['prev_role_was_proposer'] = gs['role_human_proposer']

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
    print(f"  密码: 1082")
    print("=" * 60)
    app.run(host='0.0.0.0', port=PORT, debug=True, use_reloader=False)
