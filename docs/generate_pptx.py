"""Generate PPTX from the project manual data."""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

prs = Presentation()
prs.slide_width = Inches(13.333)  # 16:9
prs.slide_height = Inches(7.5)

# Colors
BLUE = RGBColor(0x3b, 0x6f, 0xd4)
GREEN = RGBColor(0x2a, 0x9d, 0x6e)
RED = RGBColor(0xd4, 0x44, 0x4a)
GOLD = RGBColor(0xb8, 0x86, 0x0b)
DARK = RGBColor(0x2a, 0x2a, 0x2a)
GRAY = RGBColor(0x6a, 0x6a, 0x60)
WHITE = RGBColor(0xff, 0xff, 0xff)
WARM = RGBColor(0xf5, 0xf5, 0xf0)
LIGHT_BLUE = RGBColor(0xe8, 0xf0, 0xfa)

def add_slide(bg=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # Blank
    if bg:
        bg_fill = slide.background.fill
        bg_fill.solid()
        bg_fill.fore_color.rgb = bg
    return slide

def add_title(slide, text, left=0.8, top=0.6, width=11.7, size=36):
    txBox = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(1.0))
    tf = txBox.text_frame; tf.word_wrap = True
    p = tf.paragraphs[0]; p.text = text
    p.font.size = Pt(size); p.font.color.rgb = DARK; p.font.bold = True
    p.font.name = 'Noto Serif SC'
    return txBox

def add_subtitle(slide, text, left=0.8, top=1.5, width=11.7, size=16):
    txBox = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(0.8))
    tf = txBox.text_frame; tf.word_wrap = True
    p = tf.paragraphs[0]; p.text = text
    p.font.size = Pt(size); p.font.color.rgb = GRAY
    return txBox

def add_body(slide, text, left=0.8, top=2.3, width=11.7, height=4.5, size=15):
    txBox = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = txBox.text_frame; tf.word_wrap = True
    for i, line in enumerate(text.split('\n')):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = line
        p.font.size = Pt(size)
        p.font.color.rgb = DARK
        p.space_after = Pt(4)
        if line.startswith('**') and line.endswith('**'):
            p.font.bold = True
            p.font.color.rgb = BLUE
            p.text = line[2:-2]
        elif line.startswith('  '):
            p.font.size = Pt(size - 1)
            p.font.color.rgb = GRAY
    return txBox

def add_table(slide, headers, rows, left=0.8, top=2.3, width=11.7, font_size=12):
    n_rows = len(rows) + 1
    n_cols = len(headers)
    tbl = slide.shapes.add_table(n_rows, n_cols, Inches(left), Inches(top), Inches(width), Inches(min(5.0, 0.35 * n_rows))).table

    col_w = width / n_cols
    for i, h in enumerate(headers):
        cell = tbl.cell(0, i)
        cell.text = h
        for p in cell.text_frame.paragraphs:
            p.font.size = Pt(font_size); p.font.bold = True; p.font.color.rgb = WHITE
            p.alignment = PP_ALIGN.CENTER
        cell.fill.solid(); cell.fill.fore_color.rgb = BLUE

    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = tbl.cell(r+1, c)
            cell.text = str(val)
            for p in cell.text_frame.paragraphs:
                p.font.size = Pt(font_size); p.alignment = PP_ALIGN.CENTER
                if '***' in str(val) or 'KEEP' in str(val):
                    p.font.color.rgb = BLUE; p.font.bold = True
            if r % 2 == 1:
                cell.fill.solid(); cell.fill.fore_color.rgb = WARM
    return tbl

def add_page_num(slide, num, total=20):
    txBox = slide.shapes.add_textbox(Inches(12.0), Inches(7.0), Inches(1.0), Inches(0.3))
    tf = txBox.text_frame
    p = tf.paragraphs[0]; p.text = f'{num}/{total}'
    p.font.size = Pt(10); p.font.color.rgb = GRAY; p.alignment = PP_ALIGN.RIGHT

def add_card_grid(slide, cards, left=0.8, top=2.3, width=11.7, ncols=3):
    col_w = (width - 0.3*(ncols-1)) / ncols
    for i, (title, num, lab, extra) in enumerate(cards):
        x = left + i % ncols * (col_w + 0.3)
        y = top + (i // ncols) * 2.2
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(col_w), Inches(1.9))
        shape.fill.solid(); shape.fill.fore_color.rgb = WARM
        shape.line.fill.background()
        tf = shape.text_frame; tf.word_wrap = True; tf.margin_left = Inches(0.2); tf.margin_right = Inches(0.2)
        p0 = tf.paragraphs[0]; p0.text = title; p0.font.size = Pt(14); p0.font.bold = True; p0.font.color.rgb = DARK
        p1 = tf.add_paragraph(); p1.text = num; p1.font.size = Pt(28); p1.font.bold = True; p1.font.name = 'JetBrains Mono'
        if '-' in str(num): p1.font.color.rgb = RED
        else: p1.font.color.rgb = BLUE
        p2 = tf.add_paragraph(); p2.text = lab; p2.font.size = Pt(11); p2.font.color.rgb = GRAY
        if extra:
            p3 = tf.add_paragraph(); p3.text = extra; p3.font.size = Pt(10); p3.font.color.rgb = DARK

# ====== SLIDES ======
total = 27

# 1. Cover
s = add_slide(WARM)
add_title(s, '合作探宝', left=1.2, top=2.5, size=72)
add_subtitle(s, '多轮交替博弈实验 —— 基于8参数ARW-PE学习引擎的异质性Agent合作行为研究平台', left=1.2, top=3.5, size=18)
add_body(s, '版本 v4.3  |  2026年6月  |  Agent池 10,000  |  参数 8  |  PCA梯度聚类', left=1.2, top=5.0, size=14)
add_page_num(s, 1, total)

# 2. Research Question
s = add_slide()
add_title(s, '核心研究问题'); add_subtitle(s, '人在合作过程中如何学习推断对手的"好 vs 坏"，并据此做出适应性回应？')
add_body(s, '''区别于传统UG: 传统最后通牒博弈关注单次公平判断，本研究关注跨越时间的推断过程
**核心实验操纵**
  系统化改变Agent在行为梯度上的位置，观测被试的合作行为如何随Agent"性格"变化
  被试面对连续行为空间中的Agent，非固定的几个"类型"
**理论支柱**
  Fehr-Schmidt不公平厌恶 · Rabin意图互惠 · Kahneman双系统 · Rescorla-Wagner学习
  Oliver应得效应 · Baumeister负性偏差 · Gottman关系修复''')
add_page_num(s, 2, total)

# 3. Game Mechanics
s = add_slide()
add_title(s, '博弈机制：合作探宝'); add_subtitle(s, '公共宝箱×9 + 私人宝箱各×3 → 盲选 → 提议 → 回应 → 结算')
add_body(s, '''每轮流程:
  Step 1  宝箱生成: 9个公共宝箱(Uniform -5~25) + 各3个私人宝箱
  Step 2  公共盲选: 提议者先盲选1个→揭晓, 回应者从剩余8个盲选1个→揭晓
  Step 3  私人盲选: 双方各盲选1个→揭晓(对方不可见,轮后揭示)
  Step 4  公共池: T = g_proposer + g_responder
  Step 5  提议者出价: 分配方案 A(给对手) + B(自留) = T, 约束 A≥-10, B≥-10
  Step 6  回应者决策: 接受→双方按分配+私人宝箱 | 拒绝→双方各-10+私人宝箱, 合作终止
**核心规则**: 角色每轮交替 | 拒绝=立即终止→换新Agent | 第6轮起随机终止(5%/轮, 上限40%) | 30轮/会话 ~4搭档''')
add_page_num(s, 3, total)

# 4. Theory - 20 params
s = add_slide()
add_title(s, '理论根基：20个参数的来源'); add_subtitle(s, 'v2.0原始引擎 — 8个显性(触发对话) + 12个隐性(仅行为体现)')
add_table(s, ['显性参数','范围','文献锚点'], [
    ['alpha (利他基准)','[0,1]','Fehr & Schmidt (1999) QJE'],
    ['tau (公正需求)','[0,1]','Oosterbeek et al. (2004)'],
    ['sigma_s (贫富反应)','[-1,1]','Kahneman & Tversky (1979)'],
    ['rho (互惠, 合并pos/neg)','[-0.5,2]','Rabin (1993) AER + Baumeister (2001)'],
    ['lam (记忆/学习率)','{.125,.25,.5,1}','Rescorla & Wagner (1972)'],
    ['eps (行为随机性)','{0,.25,.5,.75}','Kahneman (2011) 双系统'],
    ['self_contrib (贡献权重)','[0,1]','Oliver (2024) 应得效应'],
    ['omega (修复/情绪)','[0,1]','Gottman (1999)'],
], left=0.5, top=2.0, width=12.3)
add_page_num(s, 4, total)

# ====== 8-PARAM DEEP DIVE: One slide per parameter ======
# 5. alpha
s = add_slide()
add_title(s, '参数深解 (1/8): alpha — 利他基准'); add_subtitle(s, '分布: Beta(3,3.5) mean=0.462 P50=0.457 | 42% Agent alpha>0.5 | 范围 [0,1]')
txBox = s.shapes.add_textbox(Inches(0.5), Inches(2.0), Inches(5.8), Inches(5.2))
tf = txBox.text_frame; tf.word_wrap = True
lines = [('Proposer中作为基准','B'),('',''),('alpha_eff = alpha  ← 起点',''),('',''),
    ('然后依次叠加调整:',''),('  + sigma_s×(T−15)/30  [贫富调整]','G'),
    ('  − self_contrib×(cr−0.5)×0.5  [贡献调整]','G'),('  + 0.35×(alpha−0.5)×(p−10)/30  [私人宝箱]','G'),
    ('  + rho×R×0.3  [互惠, if |R|>0.05]','G'),('  + guilt_push + norm_floor  [道德约束]','G'),
    ('  + omega_repair  [关系修复, if R<−0.3]','G'),('  + eps_random  [随机扰动]','G'),
    ('  = clamp(0,1)',''),('',''),('Responder中通过private chest间接参与:','B'),
    ('  beta_eff −= 0.25×(alpha−0.5)×(p−10)/30','G'),('  accept上限 = 0.75+alpha×0.1','G')]
for i,(text,style) in enumerate(lines):
    p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
txBox2=s.shapes.add_textbox(Inches(6.6),Inches(2.0),Inches(6.2),Inches(5.2))
tf2=txBox2.text_frame; tf2.word_wrap=True
lines2=[('行为效应 (v4.3验证数据)','B'),('',''),('r(alpha, mean_offer)=+0.860***',''),
    ('  AIC/BIC: mean_offer dAIC=+499 KEEP','G'),('r(alpha, first_offer)=+0.757***',''),
    ('  AIC/BIC: first_offer dAIC=+384 KEEP','G'),('r(alpha, sensitivity)=+0.002 (ns)',''),('',''),
    ('AIC/BIC保留: 5/5 (全维度显著)','B'),('',''),('经济含义','B'),
    ('  alpha=0: 完全自利, 尽量少给对方','G'),('  alpha=0.5: 公平, 倾向于平分','G'),
    ('  alpha=1: 完全利他, 尽量多给对方','G'),('',''),('与tau的关系: r=+0.35 (Iman-Conover)',''),
    ('  慷慨者往往也更宽容(Fehr-Schmidt理论)','G')]
for i,(text,style) in enumerate(lines2):
    p=tf2.paragraphs[0] if i==0 else tf2.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
add_page_num(s,5,total)

# 6. tau
s=add_slide()
add_title(s,'参数深解 (2/8): tau — 公正需求'); add_subtitle(s,'分布: Beta(2.5,3.5) mean=0.417 P50=0.407 | 33% tau>0.5 | v4.3关键优化: Beta(2,9)→Beta(2.5,3.5)')
txBox=s.shapes.add_textbox(Inches(0.5),Inches(2.0),Inches(5.8),Inches(5.2))
tf=txBox.text_frame; tf.word_wrap=True
lines=[('Responder中的角色','B'),('  beta_eff=tau ← 接受阈值基准',''),('',''),('Proposer中不直接参与(propose用alpha)',''),('',''),
    ('v4.3分布优化的数据依据:','B'),('  旧Beta(2,9): mean=0.182, tau>0.5仅1%','G'),
    ('  新Beta(2.5,3.5): mean=0.417, tau>0.5占33%','G'),('  原因: 旧分布99%Agent什么都接受→accept_rate无区分度','G'),
    ('  效果: tau dAIC从+403升至+392(接近翻倍)','G'),('',''),('经济含义','B'),
    ('  tau=0: 极度宽容, 几乎什么都接受','G'),('  tau=0.5: 要求至少一半, 低于则拒','G'),
    ('  tau=1: 极度苛刻, 几乎什么都拒绝','G')]
for i,(text,style) in enumerate(lines):
    p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
txBox2=s.shapes.add_textbox(Inches(6.6),Inches(2.0),Inches(6.2),Inches(5.2))
tf2=txBox2.text_frame; tf2.word_wrap=True
lines2=[('Responder完整数学关系:','B'),('',''),('beta_eff=tau  [基准]',''),
    ('  +sigma_s×(T−15)/30  [贫富]','G'),('  +self_contrib×(cr−0.5)×0.5  [贡献,+=]','G'),
    ('  −0.25×(alpha−0.5)×(p−10)/30  [私人宝箱]','G'),('  −rho×R×0.15  [互惠, rho>0 R>0.05]','G'),
    ('  +|rho|×|R|×0.08  [互惠报复, rho<0]','G'),('  +omega×gap×1.2  [情绪, gap>0.1]','G'),
    ('',''),('accept判定: offered>=clamp(beta_eff, 0, 0.75+alpha×0.1)','B'),
    ('  offered=(A+10)/(T+20) — 标准化份额','G'),('',''),('行为效应:','B'),
    ('  r(tau, accept_rate)=−0.823*** (v4.3最强单变量)',''),('  AIC/BIC: accept_rate dAIC=+392 (最强单行为驱动)','')]
for i,(text,style) in enumerate(lines2):
    p=tf2.paragraphs[0] if i==0 else tf2.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
add_page_num(s,6,total)

# 7. sigma_s
s=add_slide()
add_title(s,'参数深解 (3/8): sigma_s — 贫富反应'); add_subtitle(s,'分布: 30%零膨胀+70% N(0,0.35) mean≈0 | 范围 [-1,1] | AIC/BIC 5/5')
txBox=s.shapes.add_textbox(Inches(0.5),Inches(2.0),Inches(6.0),Inches(5.2))
tf=txBox.text_frame; tf.word_wrap=True
lines=[('propose & respond 共用同一调整公式:','B'),('',''),('  adjustment = sigma_s×(T_public−15)/30',''),('',''),
    ('数学逻辑:','B'),('  T=15为锚点(均值): 无调整','G'),
    ('  T>15(富裕轮): sigma_s>0→alpha_eff↑ beta_eff↑ (更慷慨/更宽容)','G'),
    ('                sigma_s<0→alpha_eff↓ beta_eff↓ (更自私/更苛刻)','G'),
    ('  T<15(贫穷轮): 方向反转','G'),('  T越大调整越大 (分母30控制: ±1×(50−15)/30≈±1.17)','G'),
    ('',''),('零膨胀设计:','B'),('  v4.3: 30%零膨胀(原50%) — 更多Agent展现此维度变异','G'),
    ('  零膨胀=30%的Agent完全不受池子大小影响','G')]
for i,(text,style) in enumerate(lines):
    p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
txBox2=s.shapes.add_textbox(Inches(6.8),Inches(2.0),Inches(6.0),Inches(5.2))
tf2=txBox2.text_frame; tf2.word_wrap=True
lines2=[('经济含义:','B'),('  sigma_s>0: 池子大时更慷慨(分享繁荣)','G'),
    ('  sigma_s<0: 池子大时更自私(趁火打劫)','G'),('  sigma_s=0: 不受池子大小影响','G'),
    ('',''),('与self_contrib的交互:','B'),('  sigma_s处理"池子大小"的影响','G'),
    ('  self_contrib处理"谁的贡献大"的影响','G'),('  两者在first_offer上符号相反:','G'),
    ('  sigma_s→first_offer r=−0.347** (池子大→首轮出价低)','G'),
    ('  self_contrib→first_offer r=+0.335** (贡献大→首轮出价高)','G'),
    ('',''),('行为效应:','B'),('  r(sigma_s, first_offer)=−0.347**',''),
    ('  r(sigma_s, sensitivity)=−0.250*',''),('  AIC/BIC: 5/5 (唯一全维度覆盖参数,与sc并列)','')]
for i,(text,style) in enumerate(lines2):
    p=tf2.paragraphs[0] if i==0 else tf2.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
add_page_num(s,7,total)

# {new}. rho
s=add_slide()
add_title(s,'参数深解 (4/8): rho — 统一互惠'); add_subtitle(s,'分布: 加权离散 {-0.5:10%, 0:10%, 0.5:35%, 1:30%, 2:15%} | 范围 [-0.5,2]')
txBox=s.shapes.add_textbox(Inches(0.5),Inches(2.0),Inches(6.0),Inches(5.2))
tf=txBox.text_frame; tf.word_wrap=True
lines=[('由v2的rho_pos+rho_neg合并而来','B'),('',''),
    ('Proposer中的互惠调整:','B'),('  if rho>0 and R>0.05: alpha_eff+=rho×R×0.3  [好印象→更慷慨]',''),
    ('  elif rho<0 and R<−0.05: alpha_eff+=rho×|R|×0.3  [坏印象→更自私]',''),
    ('  触发阈值: |R|>0.05 (v4.2前R积累极慢,几乎达不到)','G'),('',''),
    ('Responder中的互惠调整:','B'),('  if rho>0 and R>0.05: beta_eff−=rho×R×0.15  [好印象→降低要求]',''),
    ('  elif rho<0 and R<−0.05: beta_eff+=|rho|×|R|×0.08  [坏印象→报复]',''),
    ('',''),('v4.3优化: 零互惠 20%→10%','B'),('  理由: 完全无互惠在人类中罕见','G')]
for i,(text,style) in enumerate(lines):
    p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
txBox2=s.shapes.add_textbox(Inches(6.8),Inches(2.0),Inches(6.0),Inches(5.2))
tf2=txBox2.text_frame; tf2.word_wrap=True
lines2=[('动态验证: 背叛后出价变化','B'),('  rho+lam联合效应: R↓→出价↓',''),
    ('  lam=1.0: 背叛后出价暴跌−19.5%(强报复)','G'),('  lam=0.125: 背叛后出价仅−0.5%(几乎不报复)','G'),
    ('',''),('经济含义:','B'),('  rho>0: 正面互惠—投桃报李','G'),
    ('  rho=0: 无互惠—不受对方行为影响','G'),('  rho<0: 负面互惠—恩将仇报','G'),
    ('  rho绝对值大: 互惠幅度强','G'),('',''),('行为效应:','B'),
    ('  r(rho,sensitivity)=+0.293*** (v4.3静态测试首次显著)',''),('  r(rho,accept_rate)=+0.212*',''),
    ('  AIC/BIC: mean_offer+accept_rate保留 (2/5)','')]
for i,(text,style) in enumerate(lines2):
    p=tf2.paragraphs[0] if i==0 else tf2.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
add_page_num(s,8,total)

# {new}. lam
s=add_slide()
add_title(s,'参数深解 (5/8): lam — 记忆/学习率'); add_subtitle(s,'分布: 加权离散 {0.125:15%, 0.25:35%, 0.5:30%, 1.0:21%} | 范围 [0.125,1.0]')
txBox=s.shapes.add_textbox(Inches(0.5),Inches(2.0),Inches(6.0),Inches(5.2))
tf=txBox.text_frame; tf.word_wrap=True
lines=[('ARW-PE中的三处使用 (唯一三栖参数):','B'),('',''),
    ('1. R更新: R+=lam×w×PE×3.0',''),('   w=0.6(对手提议)/0.4(对手回应) PE×3.0=v4.2增强','G'),
    ('   衰减: R×=0.995(v4.2减半,原0.99)','G'),('   稳态R=lam×w×PE×3.0/0.005','G'),
    ('',''),('2. EWMA更新: EWMA_offer=lam×obs+(1−lam)×EWMA_old',''),('',''),
    ('3. E_adj更新(v4.3新增):',''),('   对手提议: E_adj_proposer+=lam×0.08×((1−obs)−E_adj)','G'),
    ('   对手拒绝: E_adj_responder+=lam×0.15×(offered_share−E_adj)','G'),
    ('   对手接受: E_adj_responder+=lam×0.03×(offered_share−E_adj)[仅下调]','G')]
for i,(text,style) in enumerate(lines):
    p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
txBox2=s.shapes.add_textbox(Inches(6.8),Inches(2.0),Inches(6.0),Inches(5.2))
tf2=txBox2.text_frame; tf2.word_wrap=True
lines2=[('lam的级联效应: 控制rho/omega的触发时机','B'),('',''),
    ('动态验证数据 (15轮连续合作):',''),('  lam=0.125: R终值=0.127 rho触发第6轮','G'),
    ('  lam=0.25:  R终值=0.255 rho触发第4轮','G'),('  lam=0.5:   R终值=0.509 rho触发第2轮','G'),
    ('  lam=1.0:  R终值=0.995 rho触发第2轮','G'),('  差异: 8倍 (高lam的R是低lam的8倍)',''),
    ('',''),('为何AIC/BIC中0/5但不删除?','B'),('  静态20轮测试对手行为序列固定→R轨迹分化但终态相似','G'),
    ('  真实实验中(背叛/换人/长合作), lam差异产生的8倍R终值差会清晰分化行为','G'),
    ('',''),('行为效应:','B'),('  r(lam,sensitivity)=−0.186*(静态)',''),('  动态验证: R(15轮)=0.127~0.995(8倍差异)','')]
for i,(text,style) in enumerate(lines2):
    p=tf2.paragraphs[0] if i==0 else tf2.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
add_page_num(s,9,total)

# {new}. eps
s=add_slide()
add_title(s,'参数深解 (6/8): eps — 行为随机性'); add_subtitle(s,'分布: 等概率 {0:25%,0.25:25%,0.5:25%,0.75:25%} | 范围 [0,0.75]')
txBox=s.shapes.add_textbox(Inches(0.5),Inches(2.0),Inches(6.0),Inches(5.2))
tf=txBox.text_frame; tf.word_wrap=True
lines=[('Proposer中的随机机制:','B'),('  if random()<eps: alpha_eff=random()  [完全随机出价]',''),
    ('Responder中的随机机制:','B'),('  if random()<eps: accept=random()<0.5  [抛硬币决定]',''),
    ('',''),('v4.3 _disc函数 off-by-one bug:','B'),
    ('  _disc: linspace(0,1,len(vals))→对4值只生成3个有效bin→最后一个值不可达',''),
    ('  后果: eps=0.75完全缺失(0%), lam=1.0完全缺失(0%)','G'),
    ('  修复: linspace(0,1,len(vals)+1)[1:-1]→4个等宽bin','G'),
    ('  影响: 修复后 eps=0.75占25%→offer_std方差增大→eps→std r从0.74→0.78','G'),
    ('',''),('经济含义:','B'),('  eps=0: 完全可预测,行为由参数决定','G'),
    ('  eps=0.75: 每4轮中3轮可能随机乱来','G'),('  模拟Kahneman双系统理论中的系统1冲动性','G')]
for i,(text,style) in enumerate(lines):
    p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
txBox2=s.shapes.add_textbox(Inches(6.8),Inches(2.0),Inches(6.0),Inches(5.2))
tf2=txBox2.text_frame; tf2.word_wrap=True
lines2=[('行为效应:','B'),('  r(eps,offer_std)=+0.781***(最强单变量之一)',''),
    ('  r(eps,first_offer)=−0.411**',''),('  r(eps,sensitivity)=+0.011(ns)',''),
    ('  AIC/BIC: offer_std+first_offer+sensitivity+accept_rate保留(4/5)',''),('',''),
    ('extreme eps对整体行为景观的影响:','B'),('  eps=0.75的25%Agent增加了噪声→部分掩盖rho/lam的静态信号','G'),
    ('  但也是丰富的个体差异来源→聚类Silhouette从0.367升至0.420','G'),('',''),
    ('与lam的对比:','B'),('  eps是"无方向噪声"—随机偏离任何策略','G'),('  lam是"有方向学习"—系统性更新印象','G')]
for i,(text,style) in enumerate(lines2):
    p=tf2.paragraphs[0] if i==0 else tf2.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
add_page_num(s,10,total)

# {new}. self_contrib
s=add_slide()
add_title(s,'参数深解 (7/8): self_contrib — 贡献权重'); add_subtitle(s,'分布: Uniform(0,1) mean=0.5 | 范围 [0,1] | AIC/BIC 5/5(唯一全维度,与sigma_s并列)')
txBox=s.shapes.add_textbox(Inches(0.5),Inches(2.0),Inches(6.0),Inches(5.2))
tf=txBox.text_frame; tf.word_wrap=True
lines=[('Proposer中的数学关系 (注意: 减号!):','B'),('',''),
    ('  cr=clamp(g_self/|g_self+g_other|,0,1)',''),('  alpha_eff −= self_contrib×(cr−0.5)×0.5',''),
    ('',''),('Responder中的数学关系 (注意: 加号!):','B'),('',''),
    ('  cr=clamp(g_self/|g_self+g_other|,0,1)',''),('  beta_eff += self_contrib×(cr−0.5)×0.5',''),
    ('',''),('***为何Proposer和Responder符号相反?***','B'),('',''),
    ('Proposer控制"给出多少": 贡献大→该多拿→少给→alpha_eff降低→用−=',''),
    ('Responder控制"要求多少": 贡献大→该多得→多要→beta_eff升高→用+=','')]
for i,(text,style) in enumerate(lines):
    p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
txBox2=s.shapes.add_textbox(Inches(6.8),Inches(2.0),Inches(6.0),Inches(5.2))
tf2=txBox2.text_frame; tf2.word_wrap=True
lines2=[('符号验证(数值示例):','B'),('  Agent贡献12 vs 人贡献3: cr=0.8','G'),
    ('    Prop: α−=sc×0.3×0.5=α−0.15sc→少给 ✓','G'),('    Resp: β+=sc×0.3×0.5=β+0.15sc→更苛刻 ✓','G'),
    ('  Agent贡献−1 vs 人贡献12: cr=0 (clamped)','G'),('    Prop: α−=sc×(−0.5)×0.5=α+0.25sc→多给(补偿) ✓','G'),
    ('    Resp: β+=sc×(−0.5)×0.5=β−0.25sc→更宽容(感激) ✓','G'),('',''),
    ('行为效应(v4.3):','B'),('  r(sc,sensitivity)=+0.386**',''),('  r(sc,first_offer)=+0.335**',''),
    ('  r(sc,offer_std)=+0.257*',''),('  r(sc,accept_rate)=−0.280*',''),('  AIC/BIC: 5/5(全维度显著)','')]
for i,(text,style) in enumerate(lines2):
    p=tf2.paragraphs[0] if i==0 else tf2.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
add_page_num(s,11,total)

# {new}. omega
s=add_slide()
add_title(s,'参数深解 (8/8): omega — 修复/情绪'); add_subtitle(s,'分布: Beta(2.5,3) mean=0.455 | 范围 [0,1] | AIC/BIC 3/5')
txBox=s.shapes.add_textbox(Inches(0.5),Inches(2.0),Inches(6.0),Inches(5.2))
tf=txBox.text_frame; tf.word_wrap=True
lines=[('两处独立的数学机制:','B'),('',''),
    ('1. 关系修复(Proposer, R<−0.3时触发):','B'),('   if R<−0.3 and omega>0 and random()<omega×0.5:',''),
    ('       alpha_eff=max(alpha_eff, 0.5+omega×0.5)  [强行抬高至慷慨区域]',''),('',''),
    ('   阈值进化: v4.1: R<−0.5→v4.3: R<−0.3','G'),('   原因: −0.5在正常实验中几乎不可达(需5+次连续背叛)','G'),
    ('   效果: 1-2次背叛即可触发→触发概率=omega×0.5','G'),('   验证: R=−0.4时 omega=0.8→40%触发率','G'),
    ('',''),('2. 情绪激活(Responder, gap>0.1时触发):','B'),('   gap=expected_share−offered_share',''),
    ('   if gap>0.1: beta_eff+=omega×gap×1.2  [期望落空→情绪化→更苛刻]','')]
for i,(text,style) in enumerate(lines):
    p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
txBox2=s.shapes.add_textbox(Inches(6.8),Inches(2.0),Inches(6.0),Inches(5.2))
tf2=txBox2.text_frame; tf2.word_wrap=True
lines2=[('Gottman(1999)关系修复理论:','B'),('  长期关系中,伴侣在关系严重受损后会做出修复尝试','G'),
    ('  omega越高→修复概率越大→"即使关系很差我也愿再给一次机会"','G'),('',''),
    ('为何AIC/BIC中不高(3/5)但在动态中重要?','B'),('  静态20轮测试中R很少达到−0.3→omega修复几乎不触发','G'),
    ('  真实实验中(背叛/拒绝/长合作)→R可深入负值→omega差异显现','G'),('',''),
    ('行为效应:','B'),('  r(omega,offer_std)=+0.064(ns,静态)',''),('  r(omega,accept_rate)=−0.120(ns)',''),
    ('  AIC/BIC: offer_std+first_offer保留(3/5)',''),('  动态验证: R=−0.4时修复触发率=omega×0.5','')]
for i,(text,style) in enumerate(lines2):
    p=tf2.paragraphs[0] if i==0 else tf2.add_paragraph()
    p.text=text; p.font.size=Pt(10)
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(11)
    elif style=='G': p.font.color.rgb=GRAY
add_page_num(s,12,total)

# {new}. 8-param interaction summary
s=add_slide()
add_title(s,'8参数交互关系总图'); add_subtitle(s,'完整的数学公式 — propose, respond, ARW-PE 三层架构')
txBox=s.shapes.add_textbox(Inches(0.3),Inches(1.8),Inches(12.6),Inches(5.5))
tf=txBox.text_frame; tf.word_wrap=True
lines=[('',''),('═'*74,'B'),
    ('  propose: alpha_eff = alpha + sigma_s×(T−15)/30 − self_contrib×(cr−0.5)×0.5',''),
    ('            + 0.35×(alpha−0.5)×(p_self−10)/30  [private chest α-moderated]',''),
    ('            + rho×R×0.3  [if rho>0 and R>0.05]',''),
    ('            + rho×|R|×0.3  [if rho<0 and R<−0.05]',''),
    ('            + max(0, alpha×0.5+0.05 − alpha_eff)  [norm floor]',''),
    ('            + (alpha×0.6+0.15)×(0.5−alpha_eff)×0.30  [guilt push, if<0.5]',''),
    ('            + max(0, 0.5+omega×0.5 − alpha_eff)  [omega repair, if R<−0.3 and rand<ω×0.5]',''),
    ('            + (random() − alpha_eff)  [eps randomness, if rand<eps]',''),
    ('  output: A = −10 + clamp(alpha_eff,0,1)×(T+20)    B = T−A  (both≥−10)',''),
    ('─'*74,'G'),
    ('  respond: beta_eff = tau + sigma_s×(T−15)/30 + self_contrib×(cr−0.5)×0.5',''),
    ('            − 0.25×(alpha−0.5)×(p_self−10)/30  [private chest]',''),
    ('            − rho×R×0.15  [if rho>0 R>0.05]  + |rho|×|R|×0.08  [if rho<0 R<−0.05]',''),
    ('            + omega×gap×1.2  [if gap>0.1, gap=expected_share−offered_share]',''),
    ('            + (random<0.5?0:1)  [eps randomness, if rand<eps]',''),
    ('  output: accept = (offered_share >= clamp(beta_eff, 0, 0.75+alpha×0.1))',''),
    ('─'*74,'G'),
    ('  ARW-PE: PE = obs − expected  |  w=0.6(proposer)/0.4(responder)',''),
    ('           R_new = clamp(R + lam×w×PE×3.0, −1,1) × 0.995',''),
    ('           E_adj_proposer += lam×0.08×((1−obs)−E_adj)  [when opponent proposes]',''),
    ('           E_adj_responder += lam×0.15×(offered−E_adj)  [when opponent rejects]',''),
    ('           expected(proposer)=1−E_adj_proposer  |  expected(responder)=σ(5×(offer−τ×T)/T)',''),
    ('═'*74,'B')]
for i,(text,style) in enumerate(lines):
    p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
    p.text=text; p.font.size=Pt(9); p.font.name='JetBrains Mono'
    if style=='B': p.font.bold=True; p.font.color.rgb=BLUE; p.font.size=Pt(10)
    elif style=='G': p.font.color.rgb=GRAY
add_page_num(s,13,total)

# {new}. Agent Pool

# {new}. Agent Pool
s = add_slide()
add_title(s, 'Agent池：LHS抽样 × 10,000')
add_body(s, '''**为什么用Latin Hypercube Sampling?**
  8维参数空间需要均匀覆盖。简单随机抽样有"聚集效应"——高维空间中样本集中在中心区域
  LHS将每维等分为N区间，保证每个区间恰好有一个样本

**Iman-Conover秩相关**
  仅保留 alpha ↔ tau = 0.35 (Fehr-Schmidt理论: 慷慨者往往也更宽容)
  Cholesky分解目标矩阵 → 生成多元正态 → 按秩映射 → 保证边际分布不变，仅调整秩结构

**分布优化的数据依据**
  tau: Beta(2,9)→Beta(2.5,3.5)  原因: 旧分布下99%Agent tau<0.5 → 接受行为无区分度
  rho: 零互惠 20%→10%  原因: 完全无互惠在人类中罕见
  sigma_s: 零膨胀 50%→30%  原因: 更多Agent展现贫富反应维度上的变异''', size=14)
add_page_num(s, 20, total)

# {new}. Param pruning
s = add_slide()
add_title(s, '参数精简：AIC/BIC 逐步删除法')
add_subtitle(s, 'AIC = n·ln(RSS/n) + 2k  |  n=300 (Agent数)  |  ΔAIC>2 → KEEP')
add_body(s, '''**第一轮删减 (v2→v3, 20→12参数)**
  删除8个参数: rho_neg合并入rho, phi合并入theta, delta_s/I0/xi/gamma/nu/eta/private_boundary→删除
  合并机制: gamma+nu→alpha(道德约束), xi→omega(情感响应), eta→lam(双学习率统一)

**第二轮删减 (v3→v4, 12→8参数)**
  删除4个参数: theta/W/alpha_p/kappa (ΔAIC≈0)

**核心发现: 删参数反而让因果链更清晰**
  v2中多个参数竞争同一行为维度(如gamma+nu+alpha都驱动出价) → 互相抵消
  高alpha被低gamma拉回 → alpha→offer r仅+0.144
  删除冗余后 → alpha→offer r升至+0.860 (×6倍)

**私人宝箱效应: "删了又补"的教训**
  private_boundary在v2→v3时0/4保留→删除。但AIC/BIC衡量的是个体差异参数贡献
  私人宝箱效应作为通用心理规律(固定系数+alpha调制), 不体现在AIC/BIC中 → v4.1补回''', size=13)
add_page_num(s, 15, total)

# {new}. Pruning effect
s = add_slide()
add_title(s, '精简效果：删参数反而更好')
add_table(s, ['指标','v2.0 (20p)','v4.3 (8p)','改善倍数'], [
    ['alpha → mean_offer r','+0.144','+0.860','×6.0'],
    ['tau → accept_rate r','−0.510','−0.823','×1.6'],
    ['eps → offer_std r','+0.720','+0.781','×1.1'],
    ['多元 R²','+0.096','+0.591','×6.2'],
    ['参数数量','20','8','−60%'],
])
add_page_num(s, 16, total)

# {new}. Decision Engine
s = add_slide()
add_title(s, '决策引擎：ARW-PE v4.3')
add_body(s, '''**Propose 流水线 (7步调整)**
  1. alpha基准 → 2. +sigma_s×(T−15)/30 → 3. −self_contrib×(cr−0.5)×0.5
  4. +0.35×(α−0.5)×(p−10)/30 [private chest] → 5. +rho×R×0.3 [if |R|>0.05]
  6. +norm_floor + guilt_push → 7. +omega_repair [if R<−0.3] → +eps_random
  最终: S=T+20 | A=−10+α_eff×S | B=T−A

**Respond 流水线**
  1. tau基准 → 2. +sigma_s×ΔT → 3. +self_contrib×Δcr (注意: +, 与prop相反!)
  4. −0.25×(α−0.5)×Δp → 5. −rho×R×0.15 → 6. +omega×gap×1.2 → +eps_random
  接受: offered=(A+10)/S ≥ clamp(β_eff, 0, 0.75+α×0.1)

**ARW-PE 学习引擎 (v4.3增强)**
  PE×3.0放大(v4.2) + 衰减0.995(v4.2) + sigmoid factor=5(v4.3) + E_adj自适应(v4.3)
  R_new = clamp(R + λ×w×PE×3.0, −1,1) × 0.995
  E_adj_proposer += λ×0.08×Δ (对手提议时), E_adj_responder += λ×0.15×Δ (对手拒绝时)''', size=12)
add_page_num(s, 17, total)

# {new}. PCA
s = add_slide()
add_title(s, '行为人格梯度：PCA降维')
add_subtitle(s, '5,000 Agent × 180标准化对手 × 20轮冻结场景 → 9维行为签名 → 3主成分')
add_table(s, ['PC','特征值','方差%','累积%','主导特征','Bootstrap'], [
    ['PC1 Reactivity','2.84','31.6%','31.6%','resp_MAO(+) prop_std(+) resp_acc(−)','全部STABLE'],
    ['PC2 Volatility','2.57','28.6%','60.2%','prop_std(+) sens_std(+) MAO_std(+)','符号翻转(正常)'],
    ['PC3 Adaptation','1.35','15.0%','75.2%','prop_sens(+) offer_trend(−)','全部STABLE'],
])
add_page_num(s, 18, total)

# {new}. Clustering
s = add_slide()
add_title(s, 'Silhouette聚类: k=2最优')
add_subtitle(s, 'Silhouette扫描k=2~8 → 最优k=2 (0.420，历史最高值)')
add_body(s, '''**两个自然簇:**
  Socially Responsive (~80%): 高波动 · 高敏感性 · 行为由对手驱动 · 互惠活跃 · 学习是渐进式交互式
  Internally Guided (~20%): 低波动 · 低敏感性 · 行为由自身参数驱动 · α/τ主导 · 学习是快速稳定的

**心理学构念映射:**
  Snyder 自我监控 (1974): High→S.R. / Low→I.G.  |  Snyder & Gangestad发现H/L比例约70/30≈80/20
  Witkin 场依存性 (1962): Field-Dep.→S.R. / Field-Indep.→I.G.
  Rotter 控制点 (1966): External→S.R. / Internal→I.G.

**实验意义:**
  Socially Responsive(80%): 被试行为塑造Agent → 渐进式交互式学习
  Internally Guided(20%): 被试行为无法改变Agent → 快速稳定推断''')
add_page_num(s, 19, total)

# {new}. Dialogue v5 (1/2): Architecture
s = add_slide()
add_title(s, '对话引擎 v5.0 (1/2): 7维连续语言特征')
add_subtitle(s, 'v4.0 仅6种离散语气(大部分掉进neutral) → v5.0 8参数全驱动 → 100条独特短语')
add_table(s, ['语言维度','来源参数','范围','效果示例'], [
    ['warmth (热情)','alpha','[0,1]','"我们一起分" ↔ "我的方案是这样"'],
    ['demanding (强硬)','tau','[0,1]','"这个方案就这样吧" ↔ "你觉得呢？"'],
    ['money_focus (谈钱)','|σ|+sc','[0,1]','"这轮宝箱开了25,运气好" ↔ 几乎不提金额'],
    ['past_ref (提过去)','|ρ|+λ','[0,1]','"上次你挺大方" ↔ 只谈当前轮'],
    ['emotionality (情绪)','omega','[0,1]','"！""太气人了！" ↔ 平铺直叙'],
    ['variability (多变)','eps','[0,1]','偶尔插入"(算了随便吧)" ↔ 固定句式'],
    ['fairness_talk (公平)','self_contrib','[0,1]','"按贡献,我理应多拿" ↔ "一人一半最省事"'],
])
add_page_num(s, 20, total)

# 15. Dialogue v5 (2/2): Context + Stats
s = add_slide()
add_title(s, '对话引擎 v5.0 (2/2): 语境感知 + 言行一致性')
add_subtitle(s, '11种语境 × 7维语言 × 3档出价分类 = 理论上百种组合 | 实际100条独特模板')
add_body(s, '''**语境感知体系 (11种语境, 25条语境模板)**
  首轮 first_round (3条): "咱们第一次搭档,{base}以后可以调整。"
  长期 long_partnership (3条): "合作这么多轮了,都了解彼此了。{base}"
  被拒后 after_rejection (3条): "上次你没接受,这次{base}"
  贡献大 big_self_contrib (2条): "这轮宝箱主要是我贡献的,{base}"
  贡献小 big_other_contrib (2条): "你的宝箱确实大,{base}"
  财富/贫穷 wealthy_round/poor_round (各2条) · 私人宝箱 good/bad_private (各2条)
  关系质量 positive_R/negative_R (各2条): "你一直挺配合的" / "我对你有点意见"

**短语统计: 100条独特模板**
  问候语(~19条, 按warmth×demanding×emotionality三级分化)
  提议核心(~20条): 慷慨6 + 公平8 + 自私6  × 7维语言风格修饰
  回应(~36条): 接受(热情/中立/勉强/温暖) + 拒绝(礼貌/坚定/攻击/讲理)
  语境模板(~25条): 11种情境各2-3条

**言行一致性约束 (v5.1)**
  每个语境模板必须匹配实际出价分类(慷慨/公平/自私)
  不一致的自动跳过 → 杜绝"给了1块却说少拿点"的矛盾''', size=12)
add_page_num(s, 27, total)

# 17. Version evolution
s = add_slide()
add_title(s, '版本演进: v4.0 → v4.3')
add_table(s, ['指标','v2.0','v4.0','v4.2','v4.3'], [
    ['参数数','20','8','8','8'],
    ['alpha→offer r','+0.144','+0.949','+0.945','+0.860'],
    ['tau→accept r','−0.510','−0.914','−0.682','−0.823'],
    ['rho→sens r','—','ns','ns','+0.293***'],
    ['跨情境一致性','0.78','—','0.926','0.901'],
    ['k=2 Silhouette','—','—','0.367','0.420'],
    ['tau>0.5占比','1%','1%','1%','33%'],
    ['rho=0占比','20%','20%','20%','10%'],
])
add_page_num(s, 27, total)

# 16. AIC/BIC
s = add_slide()
add_title(s, 'AIC/BIC 完整验证 (v4.3最终)')
add_subtitle(s, '300分层Agent × 180对手 × 20轮 | 全部VIF < 1.1')
add_table(s, ['参数','mean_offer','offer_std','first_offer','sensitivity','accept_rate','保留'], [
    ['alpha','+499 KEEP','+19 KEEP','+384 KEEP','+3 KEEP','+35 KEEP','5/5'],
    ['self_contrib','+5 KEEP','+71 KEEP','+287 KEEP','+105 KEEP','+50 KEEP','5/5'],
    ['sigma_s','+17 KEEP','+2 KEEP','+141 KEEP','+129 KEEP','—','4/5'],
    ['eps','—','+357 KEEP','+229 KEEP','+71 KEEP','+78 KEEP','4/5'],
    ['omega','+2 KEEP','+3 KEEP','+2 KEEP','—','—','3/5'],
    ['rho','—','—','—','—','+9 KEEP','1/5'],
    ['tau','—','—','—','—','+392 KEEP','1/5'],
    ['lam','—','—','—','—','—','0/5*'],
], font_size=11)
add_body(s, '*lam动态验证显著(8倍R差异) | tau/rho单行为效应极强', left=0.8, top=6.8, size=11)
add_page_num(s, 27, total)

# 17. Correlation matrix
s = add_slide()
add_title(s, '参数 → 行为 单变量相关矩阵 (v4.3)')
add_table(s, ['参数','mean_offer','offer_std','first_offer','sensitivity','accept_rate'], [
    ['alpha','+0.860***','−0.019','+0.757***','+0.002','−0.081'],
    ['tau','+0.148','+0.111','+0.142','+0.011','−0.823***'],
    ['sigma_s','+0.042','−0.053','−0.347**','−0.250*','+0.078'],
    ['rho','+0.105','+0.138','−0.027','+0.293***','+0.212*'],
    ['lam','−0.025','+0.068','−0.086','−0.186*','+0.034'],
    ['eps','−0.156*','+0.781***','−0.411**','+0.011','−0.031'],
    ['self_contrib','−0.118','+0.257*','+0.335**','+0.386**','−0.280*'],
    ['omega','+0.071','+0.064','−0.008','−0.011','−0.120'],
], font_size=11)
add_body(s, '*** p<0.001  ** p<0.01  * p<0.05  |  200分层Agent × 180对手 × 20轮', left=0.8, top=6.8, size=11)
add_page_num(s, 27, total)

# 18. Personality
s = add_slide()
add_title(s, 'Agent性格检测 (v4.3)')
add_table(s, ['测试','结果','判定'], [
    ['跨情境一致性 (split-half r)','0.901','STRONG personality'],
    ['% Agent r>0.7','91%',''],
    ['% Agent r>0.5','96%',''],
    ['可区分性 (行为→参数距离比)','0.76x','行为近邻参数距离比随机近24%'],
    ['多元 R² (参数→13维行为)','0.591','8参数解释59%行为方差'],
    ['avg_offer R²','0.778','alpha主导'],
    ['accept_rate R²','0.669','tau主导'],
    ['fairness_deviation R²','0.778','alpha主导'],
], left=1.5, top=2.3, width=10.3)
add_page_num(s, 27, total)

# 19. Experiment Design
s = add_slide()
add_title(s, '实验设计')
add_body(s, '''**分层Agent分配**
  4个alpha四分位层 → 不重复抽样 → 前4搭档必然覆盖alpha全谱
  alpha是行为变异最强维度(r=+0.860)，覆盖全谱确保被试暴露于完整行为范围

**搭档数设计: 不强制**
  33%苛刻Agent(tau>0.5) + 拒绝=终止 → 自然约4搭档、每搭档约7-8轮
  第6轮起随机终止(5%/轮,上限40%) → 拒绝才是真正的turnover驱动力

**技术架构**
  Flask v4服务器 · 16条路由 · 2,000 Agent池(生产) / 10,000(分析)
  v5.0对话引擎(7维语言特征) · 分层分配 · 双方收益对比界面

**数据收集**
  30轮/被试 · SVO单题测量 · 4题事后Likert量表 · SQLite存储
  目标N=150 (Green法则: 50+8k=114, 充分)''')
add_page_num(s, 27, total)

# 20. Thanks
s = add_slide(WARM)
add_title(s, '谢谢', left=1.2, top=2.8, size=80)
add_subtitle(s, '合作探宝 · v4.3', left=1.2, top=4.0, size=22)
add_body(s, '基于8参数ARW-PE学习引擎的异质性Agent合作博弈研究平台\n完整项目手册: docs/合作探宝——完整项目手册.md', left=1.2, top=5.0, size=14)
add_page_num(s, 27, total)

# Save
out = 'F:/Project/tanbao/docs/合作探宝——项目报告.pptx'
prs.save(out)
print(f'Saved: {out}')
print(f'{len(prs.slides)} slides created')
