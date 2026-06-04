"""
合作探宝 — 对话引擎 v5.0 (8参数全驱动 + 7语言维度 + 语境感知)
=============================================================
v5.0: 彻底告别6种离散语气。每个参数连续映射到语言特征维度，
      同一维度内不同"档位"的Agent措辞自然分化。
      语境感知: 首轮/长期/被拒后/贡献差/贫富/修复/私人宝箱。
      对话记忆: 提及合作轮次、上次结果、累计印象。
"""
import random
from typing import Dict, List
from agent_engine_v4 import AgentParamsV4


# =====================================================================
# 1. 语言特征维度 — 从参数到语言风格
# =====================================================================

def _language_features(params: AgentParamsV4):
    """8参数 → 7语言特征维度 (每个[0,1])"""
    return {
        'warmth':       params.alpha,
        'demanding':    params.tau,
        'money_focus':  (abs(params.sigma_s) + params.self_contrib) / 2,
        'past_ref':     (abs(params.rho) / 2 + params.lam) / 2 if params.rho != 0 else params.lam * 0.5,
        'emotionality': params.omega,
        'variability':  params.eps,
        'fairness_talk': params.self_contrib,
    }


def _detect_contexts(params, T_public, g_self, g_other, p_self, memory):
    """检测当前轮次的语境标签"""
    ctx = []
    pr = memory.get('partner_round', 1)
    R = memory.get('R', 0.0)
    last_acc = memory.get('last_accepted')

    if pr == 1: ctx.append('first_round')
    if pr >= 8: ctx.append('long_partnership')
    if pr >= 3: ctx.append('established')  # 已建立关系
    if last_acc is False: ctx.append('after_rejection')
    if g_self >= g_other + 3: ctx.append('big_self_contrib')
    if g_other >= g_self + 3: ctx.append('big_other_contrib')
    if T_public > 25: ctx.append('wealthy_round')
    if T_public < 0: ctx.append('poor_round')
    if R > 0.3: ctx.append('positive_R')
    if R < -0.3: ctx.append('negative_R')
    if p_self > 18: ctx.append('good_private')
    if p_self < 2: ctx.append('bad_private')

    return ctx


# =====================================================================
# 3. 问候语 — 个性分化
# =====================================================================

GREETINGS = {
    'warm_hi': [
        "你好呀！希望我们合作愉快~", "嗨，一起探宝吧，我尽量公平！",
        "新搭档好！咱们好好配合。", "你好你好，开始吧，期待合作！",
    ],
    'warm_mid': [
        "你好，我们开始吧。", "新搭档，希望合作顺利。",
        "准备好了吗？开始探宝吧。", "轮到我们了，开始吧。",
    ],
    'warm_lo': [
        "开始吧。", "嗯，探宝。", "来吧。", "速战速决。",
    ],
    'demanding_hi': [
        "我要求不高，公平就行。但低于底线我不会接受的。",
        "合作可以，但该我的那份不能少。",
        "事先说好，我不接受太离谱的方案。",
    ],
    'emotional_hi': [
        "哇！新搭档！好期待呀~", "终于轮到我了！开始吧开始吧！",
    ],
    'money_hi': [
        "看看今天宝箱怎么样，运气好的话大家都开心。",
        "宝箱价值决定一切，我们看看手气如何。",
    ],
}

def generate_greeting(params: AgentParamsV4, partner_round: int = 1) -> str:
    f = _language_features(params)
    candidates = []

    # 基础问候 (按warmth分级)
    if f['warmth'] > 0.65:
        candidates.extend(GREETINGS['warm_hi'])
    elif f['warmth'] > 0.35:
        candidates.extend(GREETINGS['warm_mid'])
    else:
        candidates.extend(GREETINGS['warm_lo'])

    # 高demanding可能追加警告
    if f['demanding'] > 0.7 and random.random() < 0.5:
        candidates.extend(GREETINGS['demanding_hi'])

    # 高emotionality可能表现兴奋
    if f['emotionality'] > 0.7 and random.random() < 0.5:
        candidates.extend(GREETINGS['emotional_hi'])

    # 高money_focus可能谈宝箱
    if f['money_focus'] > 0.6 and random.random() < 0.4:
        candidates.extend(GREETINGS['money_hi'])

    # 如果是重返(第2+段合作)，可能说"又来了"
    # 注: 当前generate_greeting始终以partner_round=1调用;
    # 若将来在新搭档第1轮以外场景使用, 取消下方注释:
    # if partner_round > 1 and random.random() < 0.3:
    #     return random.choice([
    #         "又轮到我了，继续吧。", "好的，下一个搭档。",
    #         "新的一轮，新的开始。", "行，再来。"
    #     ])

    return random.choice(candidates) if candidates else random.choice(GREETINGS['warm_mid'])


# =====================================================================
# 4. 提议者语境模板
# =====================================================================

# —— 4.1 核心出价解释 ——
PROPOSER_BASE = {
    'generous': [  # offer_share > 0.56
        "这轮我多分你一些。", "给你多一点，合作嘛。",
        "你拿大头吧，我没关系。", "这次你多拿点。",
        "我让一点给你。", "多给你点，应该的。",
    ],
    'fair': [  # 0.44 <= share <= 0.56
        "一人一半，公平。", "咱们平分吧。", "公平分配。",
        "这样最合理。", "一半一半，没问题吧？", "按规矩，平分。",
        "平均分配最省事。", "对半分，谁都不吃亏。",
    ],
    'selfish': [  # share < 0.44
        "这次我多拿点。", "按贡献分配，我理应多拿。",
        "我多占一些，你不会介意吧？", "这个方案对我比较有利。",
        "我就多拿一点了。", "该我得的那份我要拿。",
    ],
}

# —— 4.2 情境覆写 ——
PROPOSER_CONTEXT = {
    'first_round': [
        "第一次合作，我先探探路，{base}",
        "初次见面，{base}",
        "咱们第一次搭档，{base}以后可以调整。",
    ],
    'long_partnership': [
        "合作这么多轮了，都了解彼此了。{base}",
        "咱们也是老搭档了，{base}",
        "都合作{pr}轮了，{base}",
    ],
    'after_rejection': [
        "上次你没接受，这次{base}",
        "你之前拒绝了我的方案，这轮{base}",
        "吸取上次教训，{base}",
    ],
    'big_self_contrib': [
        "这轮宝箱主要是我贡献的（我开了{g_self}），{base}",
        "我开的宝箱值{g_self}，明显比你多，{base}",
    ],
    'big_other_contrib': [
        "你手气好，开了{g_other}，我少拿点。{base}",
        "你的宝箱确实大，{base}",
    ],
    'wealthy_round': [
        "这轮运气真好，公共池有{T}呢！{base}",
        "大丰收！{T}的池子，{base}",
    ],
    'poor_round': [
        "这轮运气不行，才{T}。{base}",
        "池子很小，{T}，{base}",
    ],
    'positive_R': [
        "你一直挺配合的，{base}",
        "我对你印象不错，{base}",
    ],
    'negative_R': [
        "你之前做法我不太满意，{base}",
        "说实在的，我对你有点意见。{base}",
    ],
    'good_private': [
        "（我私人宝箱开得不错，心情好）{base}",
        "我私房钱这轮赚了，大气一点。{base}",
    ],
    'bad_private': [
        "（倒霉，私人宝箱亏了）{base}",
        "唉，私房钱这块运气差，{base}",
    ],
}


# —— 4.3 语境→行为一致性约束 ——
# 每个语境只能在offer与所述方向一致时使用
CONTEXT_OFFER_CONSTRAINT = {
    'big_self_contrib':  'selfish_or_fair',   # "我贡献大" → 必须多拿或平分
    'big_other_contrib': 'generous_or_fair',  # "你贡献大" → 必须多给或平分
    'positive_R':        'generous_or_fair',  # "印象好" → 不应太抠
    'negative_R':        'selfish_or_fair',   # "有意见" → 不会多给
    'wealthy_round':     'generous_or_fair',  # "运气好" → 应该大方
    'poor_round':        'selfish_or_fair',   # "运气差" → 可能要抠
    'good_private':      'generous_or_fair',  # "私人宝箱赚了" → 亲社会更慷慨
    'bad_private':       'selfish_or_fair',   # "私人宝箱亏了" → 更计较
    'first_round':       'any',               # 首轮 — 任何出价都可
    'long_partnership':  'any',               # 长期 — 任何出价都可
    'after_rejection':   'any',               # 被拒后 — 任何出价都可
}

def _offer_class(share):
    """出价分类 — 对齐人类感知阈值.
    share = (A+10)/(T+20), 0.5=平分.
    T较小时+10偏移影响大, 所以阈值收紧."""
    if share > 0.56: return 'generous'    # 明显多给
    if share < 0.44: return 'selfish'      # 明显少给
    return 'fair'                           # 接近平分

def _context_consistent(ctx_name, offer_class):
    """语境标签是否与出价行为一致"""
    constraint = CONTEXT_OFFER_CONSTRAINT.get(ctx_name, 'any')
    if constraint == 'any': return True
    if constraint == 'generous_or_fair': return offer_class in ('generous', 'fair')
    if constraint == 'selfish_or_fair': return offer_class in ('selfish', 'fair')
    return True


def _pick_base_offer(params, offer_share):
    """按出价份额选基础解释 — 阈值与_offer_class对齐(0.56/0.44)"""
    if offer_share > 0.56:
        return random.choice(PROPOSER_BASE['generous'])
    elif offer_share < 0.44:
        return random.choice(PROPOSER_BASE['selfish'])
    else:
        return random.choice(PROPOSER_BASE['fair'])


def _apply_language_style(text, params):
    """应用语言风格变换（warmth/demanding/emotionality/variability）"""
    f = _language_features(params)

    # emotionality: 可能加感叹号或语气词
    if f['emotionality'] > 0.7 and random.random() < 0.4:
        if not text.endswith('！') and not text.endswith('~'):
            text = text.rstrip('。！~') + '！'

    # demanding: 可能加"你觉得呢？"或"没商量"
    if f['demanding'] > 0.7 and random.random() < 0.3:
        if '？' not in text and '吧' not in text:
            text += " 就这样吧。"
    elif f['demanding'] < 0.3 and random.random() < 0.3:
        if '？' not in text:
            text = text.rstrip('。！~') + "，你觉得呢？"

    # variability: 有时说些奇怪的话
    if f['variability'] > 0.6 and random.random() < 0.25:
        quirky = [
            "（算了随便吧）", "嗯就这样吧", "我也懒得算了", "差不多得了",
            "随意了随意了", "反正就这样", "今天心情复杂",
        ]
        text += " " + random.choice(quirky)

    return text


def generate_proposer_message(params: AgentParamsV4, T_public: float,
                               p_self: float, g_self: float, g_other: float,
                               A_to_opponent: float, memory: Dict) -> List[str]:
    f = _language_features(params)
    offer_share = (A_to_opponent + 10.0) / max(T_public + 20.0, 1e-9)
    oclass = _offer_class(offer_share)
    ctx = _detect_contexts(params, T_public, g_self, g_other, p_self, memory)
    msgs = []

    # Step 1: 选基础出价解释
    base = _pick_base_offer(params, offer_share)

    # Step 2: 选语境覆写（必须与出价行为一致！）
    priority_contexts = ['first_round', 'after_rejection', 'negative_R', 'positive_R',
                         'big_self_contrib', 'big_other_contrib', 'wealthy_round',
                         'poor_round', 'good_private', 'bad_private', 'long_partnership']
    applied = []
    for c in priority_contexts:
        if c in ctx and len(applied) < 1:
            # v5.1: 行为一致性检查 — 语境必须与实际出价一致
            if not _context_consistent(c, oclass):
                continue  # 跳过与行为矛盾的语境
            template = random.choice(PROPOSER_CONTEXT[c])
            pr = memory.get('partner_round', 1)
            text = template.format(base=base, pr=pr, T=T_public,
                                   g_self=g_self, g_other=g_other)
            msgs.append(text)
            applied.append(c)

    # Step 3: 如果没有语境命中，直接用基础模板
    if not msgs:
        # 高fairness_talk: 可能谈贡献比
        if f['fairness_talk'] > 0.6 and random.random() < 0.5:
            cr = g_self / max(g_self + g_other, 1e-9)
            if cr > 0.55:
                msgs.append(f"我贡献了{cr:.0%}，{base}")
            elif cr < 0.45:
                msgs.append(f"你贡献了{1-cr:.0%}，{base}")
            else:
                msgs.append(base)
        else:
            msgs.append(base)

    # Step 4: 高past_ref可能追加历史参考
    if f['past_ref'] > 0.5 and 'first_round' not in ctx and random.random() < 0.4:
        R = memory.get('R', 0.0)
        if R > 0.2:
            past = random.choice([
                "咱们配合得还不错。", "整体合作还算愉快。",
                "之前都还行，继续保持。", "合作这么久，我挺满意的。"
            ])
        elif R < -0.2:
            past = random.choice([
                "老实说，之前不太愉快。", "你得调整一下策略。",
                "再这样下去可不行。", "我对之前的合作有点意见。"
            ])
        else:
            past = random.choice([
                "咱们的合作中规中矩。", "还可以，但还有提升空间。"
            ])
        msgs.append(past)

    # Step 5: 高money_focus + 好/差宝箱 + 行为一致性(v5.1)
    if f['money_focus'] > 0.5 and random.random() < 0.3:
        if 'good_private' in ctx and oclass in ('generous', 'fair'):
            # 确实大方了才说"心情好所以大方"
            msgs.append(random.choice([
                "我私人宝箱不错，这轮心里舒坦。",
                "私房钱赚了，公共池就大方点。"
            ]))
        elif 'good_private' in ctx and oclass == 'selfish':
            # 自私Agent: 宝箱好但出价低 → 贪婪台词
            msgs.append(random.choice([
                "我私人宝箱赚了，这轮公共池也该我多拿。",
                "私房钱和公共池，我都要。"
            ]))
        elif 'bad_private' in ctx and oclass != 'generous':
            msgs.append(random.choice([
                "私人宝箱亏了，真是雪上加霜。",
                "私房钱这块运气不好，唉。"
            ]))

    # Apply style to all messages
    msgs = [_apply_language_style(m, params) for m in msgs]

    return msgs


# =====================================================================
# 5. 回应者语境模板
# =====================================================================

RESPONDER_ACCEPT_TEMPLATES = {
    'enthusiastic': [
        "好的，接受！", "没问题，合作愉快！", "可以，就这么定了！",
        "行，继续吧！", "好，成交！", "同意，下一轮！",
    ],
    'neutral': [
        "接受。", "可以。", "行吧。", "好的。", "继续。", "OK。",
    ],
    'grudging': [
        "行吧，勉强接受。", "算了，这次就这样。",
        "不太满意，但接受吧。", "差强人意，但先继续。",
        "行吧行吧，就这样。", "算了算了，不跟你计较。",
    ],
    'warm': [
        "好的，合作愉快~", "没问题呀，继续吧！", "可以的，谢谢~",
    ],
}

RESPONDER_REJECT_TEMPLATES = {
    'polite': [
        "抱歉，这个方案我不接受。", "不好意思，差得有点多。",
        "不太行，能重新考虑吗？", "我觉得不太公平，拒绝。",
    ],
    'firm': [
        "不接受。", "不行。", "这个方案不行。", "我拒绝。",
    ],
    'aggressive': [
        "太少了！我不接受！", "你在开玩笑吗？这也太少了吧！",
        "这方案完全不公平！拒绝！", "差太多了，我不可能接受的！",
    ],
    'reasoned': [],  # 由generate_responder_message中beta-based公式动态生成
}


def generate_responder_message(params: AgentParamsV4, offer_to_agent: float,
                                T_public: float, p_self: float,
                                g_self: float, g_other: float,
                                accepted: bool, memory: Dict) -> List[str]:
    f = _language_features(params)
    ctx = _detect_contexts(params, T_public, g_self, g_other, p_self, memory)
    msgs = []
    S = T_public + 20.0
    offered = (offer_to_agent + 10.0) / max(S, 1e-9) if S > 0 else 0.5

    if accepted:
        # 选接受语气
        if f['warmth'] > 0.65 and f['demanding'] < 0.4:
            candidates = RESPONDER_ACCEPT_TEMPLATES['enthusiastic'] + RESPONDER_ACCEPT_TEMPLATES['warm']
        elif f['demanding'] > 0.7:
            candidates = RESPONDER_ACCEPT_TEMPLATES['grudging'] if offered < params.tau + 0.2 else RESPONDER_ACCEPT_TEMPLATES['neutral']
        elif offered < params.tau + 0.15:
            candidates = RESPONDER_ACCEPT_TEMPLATES['grudging']
        else:
            candidates = RESPONDER_ACCEPT_TEMPLATES['neutral']

        msg = random.choice(candidates)
        msg = _apply_language_style(msg, params)

        # 高past_ref: 可能追评合作质量
        if f['past_ref'] > 0.5 and 'first_round' not in ctx and random.random() < 0.35:
            R = memory.get('R', 0.0)
            pr = memory.get('partner_round', 1)
            if R > 0.25:
                msg += " " + random.choice([
                    f"合作{pr}轮了，继续加油。", "一直挺顺利的。",
                    "保持下去。", "还不错。"
                ])
            elif R < -0.25:
                msg += " " + random.choice([
                    "不过之前的事我可记着呢。", "希望后面能好点。",
                    "你得好好表现了。"
                ])

        # 高emotionality: 可能追加情绪表达
        if f['emotionality'] > 0.6 and random.random() < 0.3:
            emotional_add = random.choice([
                "~", "！挺好的", "还行吧", "凑合",
            ])
            if not msg.endswith('~') and not msg.endswith('！'):
                msg += emotional_add

        msgs.append(msg)

        # 接受+好私人宝箱+亲社会 → 表现宽容
        if p_self > 18 and params.alpha > 0.5 and random.random() < 0.5:
            msgs.append(random.choice([
                "反正我私房钱赚了，不计较。", "私人宝箱运气好，心情不错。",
                "今天手气好，好说话。"
            ]))

    else:  # 拒绝
        # 选拒绝语气
        if f['warmth'] > 0.6:
            candidates = RESPONDER_REJECT_TEMPLATES['polite']
        elif f['demanding'] > 0.7 or f['emotionality'] > 0.7:
            candidates = RESPONDER_REJECT_TEMPLATES['aggressive']
        elif f['fairness_talk'] > 0.6:
            # 谈公平+讲理: 基于tau动态生成拒绝理由
            beta = params.tau
            candidates = [
                f"差了差不多{beta-offered:.0%}的份额，这不公平，我不接受。",
                f"我至少需要{beta:.0%}的份额，不接受。",
                f"按公平原则，该给我{beta:.0%}左右，你这个差太多。",
            ]
        else:
            candidates = RESPONDER_REJECT_TEMPLATES['firm']

        msg = random.choice(candidates)
        msg = _apply_language_style(msg, params)
        msgs.append(msg)

        # 拒绝+高emotionality: 可能追加情绪
        if f['emotionality'] > 0.6 and random.random() < 0.5:
            msgs.append(random.choice([
                "真是的！", "太气人了！", "忍不了！",
                "我不高兴了。", "这让我很失望。"
            ]))

        # 拒绝+高past_ref: 可能提历史
        if f['past_ref'] > 0.5 and 'first_round' not in ctx and random.random() < 0.4:
            msgs.append(random.choice([
                "这已经不是第一次了。", "屡教不改啊你。",
                "之前也有过类似情况，我真的受不了。"
            ]))

        # 拒绝+自私+好私人宝箱: 特殊台词
        if p_self > 18 and params.alpha < 0.4:
            msgs.append("反正我私人宝箱赚了，不差你这点。")

    return msgs


# =====================================================================
# 6. 对话记忆辅助
# =====================================================================

def build_memory_context(memory: Dict) -> str:
    """生成Agent可能提到的记忆片段（供前端或日志使用）"""
    pr = memory.get('partner_round', 1)
    R = memory.get('R', 0.0)
    history = memory.get('opponent_history', [])

    parts = [f"搭档第{pr}轮"]
    if R > 0.3:
        parts.append("印象正面")
    elif R < -0.3:
        parts.append("印象负面")
    else:
        parts.append("印象中性")

    if history:
        recent = [h for h in history[-3:]]
        acc_count = sum(1 for h in recent if h.get('behavior', 0) > 0.5)
        parts.append(f"近3轮接受{acc_count}/3")

    return ", ".join(parts)
