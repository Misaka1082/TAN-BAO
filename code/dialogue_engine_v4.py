"""
[LEGACY — v4.0 历史参考，生产版本见 dialogue_engine_v5.py]
合作探宝 — 对话引擎 v4.3 (8参数版 + private宝箱对话)
=====================================================
基于 8 个参数为 Agent 生成情境化、有性格的对话。
v4.3: 私人宝箱价值触发自然语言（好宝箱→亲社会分享喜悦/自私者趁机多占, 差宝箱→抱怨）
被试需要通过多轮交互来学习推断 Agent 的性格。
"""
import random
from typing import Dict, List
from agent_engine_v4 import AgentParamsV4


def _tone(params: AgentParamsV4) -> str:
    """根据8参数推断语气（不暴露给前端，仅用于模板选择）"""
    a, t, r, e, o = params.alpha, params.tau, params.rho, params.eps, params.omega
    if a > 0.55 and t < 0.25: return 'warm'
    if a < 0.25 and t > 0.5: return 'cold'
    if r < 0: return 'aggressive'
    if e > 0.25: return 'erratic'
    if o > 0.6: return 'emotional'
    return 'neutral'


# ====== 语气词库（8参数适配版）======

PROPOSER_FAIR = {
    'warm': ['这样最公平，你觉得呢？', '一人一半，你觉得如何？'],
    'cold': ['按规则办事，就这个数。', '不多不少，公平就好。'],
    'aggressive': ['这算公平吧，你觉得呢？'],
    'erratic': ['我今天心情不错，这个方案可以。', '这个数差不多。'],
    'emotional': ['我纠结了一下，还是这个数合适。'],
    'neutral': ['我觉得这样比较合理。', '这个方案可以吧。'],
}

PROPOSER_SELFISH = {
    'warm': ['虽然我想多拿点，但这个数也还好。'],
    'cold': ['我的选择如此，结果就该这样。'],
    'aggressive': ['看看宝箱就知道了，我多拿合理。'],
    'neutral': ['按说应该平分，但我选的宝箱确实更大。'],
}

PROPOSER_CONTRIB = {
    'big_self': ['我开的宝箱价值更高，多拿一些是合理的。', '按贡献分配，很公平。'],
    'big_other': ['你的宝箱确实不错，这次我少拿点。', '你手气好，多分你一些。'],
}

PROPOSER_RECIP_POS = ['之前你挺大方，这次算我回报。', '你对我好，我记着呢。']
PROPOSER_RECIP_NEG = ['上次你不太地道，这次我少给点。', '以彼之道还施彼身。']
PROPOSER_WEALTH_HIGH = ['这轮运气不错，我也大方一回。']
PROPOSER_WEALTH_LOW = ['运气不好，共同承担吧。', '这轮亏了，你也分担一下。']
PROPOSER_PRIVATE_GOOD = ['我私人宝箱开得不错，沾沾喜气。', '今天手气好，私人宝箱挺值钱的。']
PROPOSER_PRIVATE_BAD = ['我私人宝箱亏了不少，真倒霉。', '唉，私房钱这块运气不太好。']

RESPONDER_ACCEPT = {
    'warm': ['好的，接受。', '合作愉快！'],
    'cold': ['行，就这样。', '接受。'],
    'neutral': ['可以，继续吧。', '好的。'],
    'grudging': ['行吧，勉强接受。', '这次算了。'],
}

RESPONDER_REJECT = {
    'warm': ['抱歉，差太多了，我得拒绝。'],
    'cold': ['不接受，这个方案不行。'],
    'aggressive': ['太少了，我可不是好欺负的。'],
    'neutral': ['我拒绝。', '这个方案我不接受。'],
}

GREETINGS = ['你好，我们开始吧。', '新搭档，希望合作顺利。', '准备好了吗？开始探宝吧。',
             '一起看看今天的宝箱怎么样。', '轮到我们了，开始吧。', '好的，开始选宝箱吧。']


# ====== 生成函数 ======

def generate_greeting(params: AgentParamsV4) -> str:
    return random.choice(GREETINGS)


def generate_proposer_message(params: AgentParamsV4, T_public: float,
                               p_self: float, g_self: float, g_other: float,
                               A_to_opponent: float, memory: Dict) -> List[str]:
    tone = _tone(params)
    msgs = []

    # 1. 贡献：谁的宝箱大
    if g_self > g_other + 3:
        effect = params.self_contrib * 0.8
        if effect > 0.3:
            msgs.append(random.choice(PROPOSER_CONTRIB['big_self']))
    elif g_other > g_self + 3:
        msgs.append(random.choice(PROPOSER_CONTRIB['big_other']))

    # 2. 贫富反应
    if abs(params.sigma_s) > 0.3:
        if T_public > 20:
            msgs.append(random.choice(PROPOSER_WEALTH_HIGH))
        elif T_public < 5:
            msgs.append(random.choice(PROPOSER_WEALTH_LOW))

    # 2.5. 私人宝箱 (v4.3): 极好或极差的私人宝箱触发自然语言
    if p_self > 20:
        if params.alpha > 0.5:
            msgs.append(random.choice(PROPOSER_PRIVATE_GOOD))
        elif params.alpha < 0.5:
            msgs.append('我私人宝箱不错，这轮该我多拿点。')
    elif p_self < 0:
        msgs.append(random.choice(PROPOSER_PRIVATE_BAD))

    # 3. 互惠
    R = memory.get('R', 0.0)
    if R > 0.3 and abs(params.rho) > 0.5:
        msgs.append(random.choice(PROPOSER_RECIP_POS))
    elif R < -0.3 and abs(params.rho) > 0.5:
        msgs.append(random.choice(PROPOSER_RECIP_NEG))

    # 4. α驱动的定价
    if not msgs:
        offer_share = (A_to_opponent + 10.0) / (T_public + 20.0) if T_public + 20 > 0 else 0.5
        if offer_share < 0.35:
            msgs.append(random.choice(PROPOSER_SELFISH.get(tone, PROPOSER_SELFISH['neutral'])))
        else:
            msgs.append(random.choice(PROPOSER_FAIR.get(tone, PROPOSER_FAIR['neutral'])))

    return msgs


def generate_responder_message(params: AgentParamsV4, offer_to_agent: float,
                                T_public: float, p_self: float,
                                g_self: float, g_other: float,
                                accepted: bool, memory: Dict) -> List[str]:
    tone = _tone(params)
    msgs = []

    if not accepted:
        msgs.append(random.choice(RESPONDER_REJECT.get(tone, RESPONDER_REJECT['neutral'])))
        # 拒绝时如果私人宝箱好, 解释动机
        if p_self > 20 and params.alpha < 0.5:
            msgs.append('反正我私人宝箱赚了，不能太便宜你。')
    else:
        S = T_public + 20.0
        offered = (offer_to_agent + 10.0) / max(S, 1e-9) if S > 0 else 0.5
        if offered < params.tau + 0.15:
            msgs.append(random.choice(RESPONDER_ACCEPT['grudging']))
        else:
            msgs.append(random.choice(RESPONDER_ACCEPT.get(tone, RESPONDER_ACCEPT['neutral'])))
        # 接受时如果私人宝箱好, 表现宽容
        if p_self > 20 and params.alpha > 0.5:
            msgs.append('我私人宝箱运气不错，这点我就不计较了。')

    return msgs


def generate_randomness_message() -> str:
    return random.choice(['唉，我这个人性格就是喜欢变来变去。', '不瞒你说，我这会儿心情不一样了。'])
