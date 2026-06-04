"""
[LEGACY — v2.0 历史参考，生产版本见 dialogue_engine_v4.py]
合作探宝 — 参数公式驱动的个性化对话引擎 v3.0
==================================================
基于 8 个显性参数为 Agent 赋予性格特征，
对话风格随参数组合变化。
"""
import random
from typing import Dict, List, Optional
from agent_engine_v2 import AgentParamsV2


def get_personality_profile(params: AgentParamsV2) -> Dict:
    """根据 8 参数生成 Agent 性格画像"""
    alpha = params.alpha; tau = params.tau
    sc = params.self_contrib; sigma = params.sigma_s
    pb = params.private_boundary
    rho_p = params.rho_pos; rho_n = params.rho_neg

    traits = []
    tone = 'neutral'

    # 利己/利他
    if alpha < 0.25: traits.append('selfish'); tone = 'cold'
    elif alpha > 0.65: traits.append('generous'); tone = 'warm'
    else: traits.append('pragmatic')

    # 宽容/苛刻
    if tau < 0.2: traits.append('lenient')
    elif tau > 0.6: traits.append('strict')

    # 互惠倾向
    if rho_p >= 2: traits.append('loyal')
    if rho_n >= 2: traits.append('vengeful')
    elif rho_n >= 1: traits.append('retaliatory')

    # 自我贡献感
    if sc > 0.7: traits.append('entitled')
    elif sc < 0.3: traits.append('humble')

    # 贫富反应
    if sigma > 0.4: traits.append('opportunistic')
    elif sigma < -0.4: traits.append('risk_sharing')

    # 私人边界
    if pb > 0.7: traits.append('private_minded')
    elif pb < 0.3: traits.append('open')

    # 综合定调
    if 'selfish' in traits and 'strict' in traits: tone = 'cold'
    elif 'generous' in traits and 'lenient' in traits: tone = 'warm'
    elif 'vengeful' in traits: tone = 'aggressive'
    elif 'entitled' in traits: tone = 'arrogant'
    elif 'loyal' in traits and 'generous' in traits: tone = 'friendly'

    return {'traits': traits, 'tone': tone}


# ============ 语气词库 ============

GREETINGS = [
    '你好，我们开始吧。',
    '新搭档，希望合作顺利。',
    '准备好了吗？开始探宝吧。',
    '一起看看今天的宝箱怎么样。',
    '轮到我们了，开始吧。',
    '好的，开始选宝箱吧。',
]

PROPOSER_FAIR = {
    'warm': ['这样最公平，你觉得呢？', '一人一半，天经地义。', '这样的分配你应该能接受吧。'],
    'cold': ['这是按规则算出来的。', '不多不少，就这样。'],
    'neutral': ['我觉得这样比较合理。', '这个方案应该可以。'],
}

PROPOSER_SELFISH = {
    'warm': ['虽然我想多拿点，但这个数也还行。', '我手气好，多拿一点不过分吧。'],
    'cold': ['我的宝箱更大，多拿是应该的。', '按劳分配，没什么好说的。'],
    'aggressive': ['我的贡献明显更大，你心里有数。', '看看宝箱就知道了，我多拿合理。'],
    'arrogant': ['我开的宝箱贡献更大，多拿是天经地义。', '毕竟是我先选的宝箱，能力决定收益。'],
    'neutral': ['按说应该平分，但我的宝箱确实更好。', '大家都看到了，我的贡献更大。'],
}

PROPOSER_CONTRIB = {
    True: ['我开的宝箱价值更高，多拿一些是合理的。', '按贡献分配，很公平。'],
    False: ['你的宝箱确实不错，这次我少拿点。', '你手气好，多分你一些。'],
}

PROPOSER_RECIP_POS = {
    'warm': ['之前你挺大方的，这次算我回报。', '你对我好，我当然记得。'],
    'neutral': ['上次你很慷慨，这次我让着你。'],
}

PROPOSER_RECIP_NEG = {
    'aggressive': ['上次你不地道，这次别怪我。', '以彼之道还施彼身。'],
    'cold': ['上次的事我还记得，这次少给点。'],
}

PROPOSER_WEALTH = {
    'high': ['这轮运气不错，大家都轻松点。', '赚了这么多，我多分你一些。'],
    'low': ['这次运气不好，你得帮我分担一下。', '亏了这么多，共同承担吧。'],
}

RESPONDER_ACCEPT = {
    'warm': ['可以，这个方案我接受。合作愉快！', '好的，这个分配很公平。'],
    'cold': ['行，就这样。', '接受。'],
    'neutral': ['可以，我同意。', '好的，继续吧。'],
    'grudging': ['行吧，虽然不太满意但我认了。', '这次算了，下次希望能更公平。', '勉强接受。'],
}

RESPONDER_REJECT = {
    'warm': ['抱歉，这个方案我实在接受不了。', '差太多了，我没办法同意。'],
    'cold': ['不公平，我拒绝。', '这个方案不行。'],
    'aggressive': ['上次就不地道，这次还是这样？我拒绝！', '太少了，我可不是好欺负的。'],
    'arrogant': ['你的贡献又不大，凭什么拿这么多？拒绝。', '这种方案也好意思拿出来？'],
}


def _pick(tone, pool, fallback=None):
    """按语气选模板，没有则降级"""
    if isinstance(pool, dict):
        items = pool.get(tone, pool.get('neutral', []))
    else:
        items = pool
    if items: return random.choice(items)
    if fallback: return random.choice(fallback)
    return ''


def generate_greeting(params: AgentParamsV2) -> str:
    """新合作关系开始时的中性问候（不暴露性格）"""
    return random.choice(GREETINGS)


def generate_proposer_message(params: AgentParamsV2,
                               T_public: float, p_self: float,
                               g_self: float, g_other: float,
                               A_to_opponent: float,
                               memory: Dict) -> List[str]:
    """Agent 作为提议者时的报价解释"""
    messages = []
    profile = get_personality_profile(params)
    tone = profile['tone']

    # 1. 自我贡献：谁的宝箱大
    contrib_ratio = g_self / max(g_self + g_other, 1e-9)
    contrib_effect = params.self_contrib * (contrib_ratio - 0.5) * 8.0
    if abs(contrib_effect) >= 1.0:
        is_mine_bigger = contrib_ratio > 0.5
        messages.append(_pick(tone, PROPOSER_CONTRIB[is_mine_bigger]))

    # 2. 贫富反应
    wealth_dev = params.sigma_s * (T_public - 15.0) / 30.0 * 8.0
    if abs(wealth_dev) >= 1.0:
        messages.append(_pick(tone, PROPOSER_WEALTH['high'] if T_public > 15 else PROPOSER_WEALTH['low']))

    # 3. 私人边界
    private_dev = (p_self - 10.0) / 30.0
    private_effect = params.private_boundary * private_dev * (-2.0)
    if abs(private_effect) >= 1.0:
        if private_effect > 0:
            messages.append('我自己的私人宝箱还不错，这次让着你。')
        else:
            messages.append('我自己手气也不好，你也体谅一下。')

    # 4. 互惠
    R = memory.get('R', 0.0)
    recip_effect = params.rho_pos * R * 5.0 if R > 0.05 else (params.rho_neg * abs(R) * (-5.0) if R < -0.05 and params.rho_neg > 0 else 0)
    if abs(recip_effect) >= 1.0:
        if R > 0.05:
            messages.append(_pick(tone, PROPOSER_RECIP_POS, PROPOSER_FAIR.get(tone, PROPOSER_FAIR['neutral'])))
        elif R < -0.05:
            messages.append(_pick(tone, PROPOSER_RECIP_NEG, PROPOSER_FAIR.get(tone, PROPOSER_FAIR['neutral'])))

    # 5. alpha 驱动的公平定价
    if not messages:
        offer_share = (A_to_opponent + 10.0) / (T_public + 20.0) if T_public + 20 > 0 else 0.5
        if offer_share < 0.35:
            messages.append(_pick(tone, PROPOSER_SELFISH, PROPOSER_FAIR.get(tone, ['这是我的方案。'])))
        else:
            messages.append(_pick(tone, PROPOSER_FAIR, ['这是我的方案。']))

    return messages


def generate_responder_message(params: AgentParamsV2,
                                offer_to_agent: float,
                                T_public: float, p_self: float,
                                g_self: float, g_other: float,
                                accepted: bool,
                                memory: Dict) -> List[str]:
    """Agent 作为回应者时的反馈"""
    messages = []
    profile = get_personality_profile(params)
    tone = profile['tone']

    if not accepted:
        # 拒绝理由
        R = memory.get('R', 0.0)
        if R < -0.3 and params.rho_neg > 0:
            messages.append(_pick(tone, RESPONDER_REJECT, ['我不接受。']))
        elif params.tau > 0.5:
            messages.append('我要的比这个多，不接受。')
        else:
            messages.append(_pick(tone, RESPONDER_REJECT, ['我拒绝。']))
    else:
        S = T_public + 20.0
        offered_share = (offer_to_agent + 10.0) / max(S, 1e-9) if S > 0 else 0.5
        if offered_share < params.tau + 0.1:
            messages.append(_pick(tone, RESPONDER_ACCEPT, RESPONDER_ACCEPT['grudging']))
        else:
            messages.append(_pick(tone, RESPONDER_ACCEPT, RESPONDER_ACCEPT['neutral']))

    return messages


def generate_randomness_message() -> str:
    msgs = ['唉，我这个人性格就是喜欢变来变去。', '不瞒你说，我这会儿心情不一样了。',
            '我改主意了，按现在的想法来。', '我就是这样，想法变得快。']
    return random.choice(msgs)
