# -*- coding: utf-8 -*-
"""
main.py —— 游戏总入口（v3 完整版）

这个版本把队友 logic.py 里的 14 个函数**全部接上**了，所以从"只有一条灰线"
变成"能刷怪、能建塔、能升级、能进化、能暂停、能分胜负"。

运行方式（三选一）：
    A. 双击同目录的 run.bat
    B. 终端里  cd 到本目录，敲 python main.py
    C. VSCode 打开本文件，按 F5 选 "Python File"

【按键】
    1 / 2        选塔种（近战 100 / 远程 120），再按一次取消
    鼠标左键      在灰色圆点上建塔
    鼠标右键      卖掉那座塔（返还 60%）
    U 或 ↑        升级选中的塔（鼠标悬停在塔上直接按也算）
    3 / 4        满级远程塔 → 炮塔 / 冰塔
    5            炮塔 → 火塔（灼烧）
    6 / 7        满级近战塔 → 雷塔（连锁）/ 风塔（击退）
    P            暂停
    空格          1x / 2x 倍速
    M            音效开关（四种塔的音效各不相同，见 sfx_gen.py）
    R            重开
    ESC          退出

【v3 相比队友那份 main.py 改了什么】
    1. 全部接线：波次 / 建塔 / 升级 / 进化 / 暂停 / 胜负，一处不落。
    2. 波次加了"等清场 + 间隔"，不然 4 波怪 9 秒内全倒出来（见 update 里的 ①）。
    3. 数值改了 3 处（在 settings.py 里，这里是配套的）：开局金币 300、塔伤害上调。
    4. 补了 HUD（中文）、血条、射程圈、建造预览、暂停遮罩、结算画面。
    5. 鼠标坐标用 event.pos 而不是 mouse.get_pos()——点哪儿就建哪儿，不会差一帧。
"""

import math
import os
import time

import pygame

import settings
import logic
import entities
import sfx


# ============================================================
# 〇、按键日志（v3.3）
# ============================================================
# 【为什么要写日志文件】
#   "按 U 没反应"这句话能对应至少 5 种完全不同的原因：
#     ① 键盘事件根本没进游戏（输入法 / 窗口没焦点）
#     ② 键进来了，但没选中塔
#     ③ 选中了，但金币不够
#     ④ 升级成功了，但玩家没看出来
#     ⑤ 玩的是旧版本文件
#   光靠"我按了没反应"这句话，猜哪个都可能猜错。写日志等于把①~④当场分开。
#   文件就放在游戏目录里，叫 按键日志.txt，用记事本就能打开看。
LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "按键日志.txt")


def log(msg):
    """往 按键日志.txt 追加一行。写日志本身绝不允许让游戏崩，全包在 try 里。"""
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
    except Exception:
        pass


# ============================================================
# 一、几个小工具
# ============================================================

def to_screen(x, y):
    """逻辑坐标（地图原始 2042×972）→ 屏幕坐标（1280×720）。

    【为什么必须走这个函数】
      Waypoints、塔、怪、子弹的坐标全是"逻辑坐标"，也就是原始地图尺寸。
      窗口只有 1280 宽，直接画的话右下角全在窗外。
      所以【只在画的那一瞬间】乘 SCALE —— 数据层永远不被污染。
      int() 是因为画图函数的圆心必须是整数，传小数某些平台会报警告。
    """
    return (int(x * settings.SCALE), int(y * settings.SCALE))


def load_font(size):
    """加载一个能显示中文的字体。

    【为什么不能再用 pygame.font.Font(None, 28)】
      第一个参数传 None 用的是 pygame 内置字体，它只有英文字母和数字，
      中文会全部显示成方块「□□□」。要显示"金币""生命"就必须给一个真正的字体文件。

    优先用微软雅黑（Windows 自带，几乎所有电脑都有），没有就退回黑体，
    再没有就用系统字体按名字找。三层兜底，换台电脑也不会崩。
    """
    for path in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        try:
            return pygame.font.Font(path, size)
        except Exception:
            continue
    try:
        return pygame.font.SysFont("microsoftyahei,simhei,arial", size)
    except Exception:
        return pygame.font.Font(None, size)


_NOTE_FONT = None


def _get_note_font():
    """奶怪音符专用字体（缓存，别每帧新建——每帧建字体很慢）。"""
    global _NOTE_FONT
    if _NOTE_FONT is None:
        _NOTE_FONT = load_font(18)
    return _NOTE_FONT


def nearest(enemies, x, y):
    """在怪堆里找离 (x, y) 最近的一只，没有怪就返回 None。

    【为什么子弹需要这个】
      塔开火时只做了 bullets.append(bullet(...))，子弹出生时不知道自己追谁。
      每帧由 main 挑一个目标喂给 b.shoot(target, ...)，它才朝那边飞。
      不喂的话子弹会原地不动直到寿命耗尽——现象是"塔在开炮但怪不掉血"。
    """
    best = float("inf")
    target = None
    for e in enemies:
        d = math.hypot(e.x - x, e.y - y)
        if d < best:
            best = d
            target = e
    return target


# ============================================================
# 二、游戏状态
# ============================================================

class Game:
    """一局游戏的全部数据。按 R 重开 = 重新 new 一个 Game()。

    【为什么不把变量直接写在 main() 里】
      因为"重开"需要把它们全部恢复初值。直接写局部变量的话，重开时得挨个赋值，
      漏一个就是 bug（比如忘了清 money，重开就带着上一局的钱）。
      装进一个类，重开只要 g = Game()，天然不会有漏网的。
    """

    def __init__(self):
        # ---- 四个列表：场上所有活的东西 ----
        self.enemies = []      # 怪
        self.bullets = []      # 子弹（只有远程塔会往里塞）
        self.jztowers = []     # 近战塔
        self.yctowers = []     # 远程塔（含进化后的炮塔/冰塔）

        # ---- 两个数字：玩家的账 ----
        self.money = settings.money            # 金币
        self.life = settings.player_life       # 生命

        # ---- 波次进度 ----
        self.ls = []           # 本波还没刷的怪（待办清单）
        # 【v3.9.1】开局准备 3 → 8 秒：12 个塔位之后，第一座塔建哪儿
        #   直接决定整局走向，3 秒不够看路径、不够想塔种。
        #   注意这里只改【开局】；波与波之间仍用 settings.WAVE_GAP(3 秒)，
        #   不改那个是因为每波之间拉太长会让节奏断掉。
        self.wave_cd = 8.0

        # ---- 流程控制 ----
        self.state = "playing"  # playing / win / lose
        self.speed = 1.0        # 空格切换 1x / 2x

        # ---- 屏幕下方那行提示（v3.1 新增） ----
        # 【为什么需要它】所有失败路径（钱不够、没选中塔、等级不够）原来都是
        # "什么都不做、也不说话"，玩家唯一的感受就是"这键坏了"。
        # 现在每次拒绝都往这里塞一句话，2 秒后自动消失。
        self.toast_text = ""
        self.toast_time = 0.0
        self.toast_color = (255, 220, 120)

        # ---- 最近按下的键（v3.2 新增，键盘自检用） ----
        # 【为什么需要】"按 U 没反应"有一半情况根本不是代码问题，而是
        #   ① 中文输入法把字母键吞了 ② 窗口没有焦点（点过浏览器再回来）
        #   这两种情况 pygame 收不到 KEYDOWN，代码里怎么改都没用。
        #   屏幕右上角闪一下"按键 U"，就等于当场告诉你"键盘到底进没进来"。
        self.last_key = ""
        self.key_time = 0.0

        # ---- 飘字（v3.3 新增） ----        # 【为什么需要】塔升级后唯一的变化是圆圈中间那个数字从 1 变成 2，
        #   14 号字、直径 28 像素的圈里，玩家十有八九根本注意不到。
        #   于是"升级成功了但看起来没反应"和"真的没升级"在屏幕上长得一模一样。
        #   飘字就是把这个区别做成不可能看不见：塔顶上冒一个绿色的 "Lv.2 ↑" 往上飘。
        #   每一项是 [x, y, 文字, 颜色, 剩余秒数]，坐标是【逻辑坐标】。
        self.floaters = []

        # ---- 分裂特效（v3.9）----
        # 每一项是 [逻辑x, 逻辑y, 已过秒数]，活 0.45 秒。
        # 【为什么不留着"刚死的分裂体"自己画】clean_up 会把它从列表里删掉，
        #   删完就没东西可画了，所以特效必须独立存一份。
        self.split_fx = []

        # ---- 通用特效（v3.15）----
        # 每项 [类型, 参数...]，由子弹命中时写入，绘制时统一画。
        # 类型：("chain", x1,y1, x2,y2)  电弧连线
        #       ("wind",  x,y, 角度)     一阵风
        #       ("heal",  x,y)           回血绿光
        self.vfx = []

        # ---- 怪物点击介绍卡片（v3.9.2：恶魔 + 三种精英共用一张）----
        # info_card_e 存的是怪物对象本身，不是下标：怪被清掉后对象还在内存里，
        #   靠 "它还在不在 g.enemies 里" 就能判断卡片该不该收起。
        # 卡片是【纯表现层】：只读 e.hp / e.skill_phase，不改怪的速度、位置、技能，
        #   所以点它不会暂停，也不会打断怪的正常移动。
        self.info_card_e = None
        self.info_card_t = 0.0

        # ---- 全面封锁（v3.10）----
        # lock_boss 记住是谁放的封锁：它死了就自动解锁，
        # 否则"要敲 50 下但怪已经没了"会让玩家对着空场狂敲空格。
        # space_held 只认"按下→松开→再按下"，防止长按空格被系统连发刷满 50 下。
        self.lock_active = False
        self.lock_taps = 0
        self.lock_elapsed = 0.0
        self.lock_boss = None
        self.space_held = False

        # ---- 清空 logic 里的运行时状态 ----
        # 【必须清】logic 的 spawn_timer / wavenumber / paused / selected / build_type
        # 都是模块级变量，不重新赋值就会带着上一局的进度。
        # 不清的话按 R 重开会发现"波次从第 3 波开始""一直暂停"这种鬼现象。
        logic.spawn_timer = 0
        logic.wavenumber = 0
        logic.paused = False
        logic.selected = None
        logic.build_type = None


# ============================================================
# 三、输入
# ============================================================

# 提示用的几种颜色
C_OK = (130, 230, 150)      # 成功：绿
C_WARN = (255, 150, 140)    # 拒绝：红
C_HINT = (255, 220, 130)    # 提示：黄

def say(g, text, color=C_HINT, seconds=1.8):
    """在屏幕下方弹一行提示。

    【为什么每个失败分支都要调它】
      这个游戏之前最大的问题不是"算错了"，而是【什么都不说】：
        · 钱不够      → jianta / lvup / jinhua 直接 return，一分不扣也不动
        · 没选中塔    → lvup 找不到目标，静默返回
        · 塔等级不够  → jinhua 第一道门槛就退
      三条都长得一模一样：玩家按了键，屏幕毫无变化 → 结论必然是"这键坏了"。
      逻辑层的函数只负责"能不能做"，"为什么不能"归表现层，也就是这里。
    """
    g.toast_text = text
    g.toast_time = seconds
    g.toast_color = color

def sell_tower(g, i):
    """卖掉第 i 号塔位上的塔，返还建价的 60%。

    【为什么不算进化费】进化花掉的 300/500 算"沉没成本"，卖了不退还——
    这是塔防的通行做法，否则玩家可以靠"进化→卖→进化"反复卡钱。
    """
    t = logic.locate(i, g.jztowers, g.yctowers)
    if t is None:
        say(g, "这里没有塔", C_HINT, 1.4)
        return
    if isinstance(t, entities.tower_yuancheng):
        base = settings.ycsc
        g.yctowers.remove(t)
    else:
        base = settings.jzsc
        g.jztowers.remove(t)
    back = int(base * 0.6)
    g.money += back
    logic.selected = None
    say(g, f"卖出 +{back}", C_OK, 1.4)
    # 【注意】不用手动"释放塔位"。位子有没有塔是靠坐标算出来的（logic.locate），
    # 塔从列表里一删，位子自动就空了。这就是队友那条设计的好处。


def selected_tower(g):
    """把 logic.selected（塔位下标）换成塔对象；没选/空位都是 None。"""
    return logic.locate(logic.selected, g.jztowers, g.yctowers)


def upgrade_price(t):
    """这座塔升下一级要多少钱。已满级 / 已进化 → 返回 None。

    【为什么单独抽一个函数】
      价格是按"当前等级"查表的：jinzhanmoney[0] 是升到 2 级的价格，
      jinzhanmoney[1] 是升到 3 级的价格。一旦塔升了级，同一条式子查到的就是下一档。
      所以"查价"和"扣钱"必须用【同一个 level】算，抽成一个函数就不会两边对不上。
    """
    if t is None:
        return None
    if isinstance(t, entities.tower_jinzhan):
        return None if t.level >= 2 else settings.jinzhanmoney[t.level]
    return None if t.level >= 2 else settings.yuanchengmoney[t.level]


def add_floater(g, t, text, color):
    """在塔头顶冒一行字，1.6 秒内自己往上飘并淡出。

    【为什么非加不可】塔升级后唯一的变化是圆圈中间那个数字 1→2。
      圈直径 28 像素、数字 14 号字，玩家盯着路上的怪时根本看不见。
      结果是"升级成功"和"什么都没发生"在屏幕上完全一样 ——
      这就是连报三次"按 U 没用"的最后一层原因。
    """
    g.floaters.append([t.x, t.y - 34, text, color, 1.6])


def do_upgrade(g):
    """按 U / ↑ 的全部逻辑：先查能不能升，不能升就【明说为什么】，能升才扣钱。

    【v3.1 为什么要重写这一段】
      原版只有一句 g.money = logic.lvup(t, g.money)。
      lvup 内部遇到"没对象 / 已满级 / 钱不够"都是原样退钱、不抛异常，
      于是玩家按 U 之后屏幕毫无反应 —— 这是上一轮反馈的"U 升级无反应"的真身。

    【v3.2 又修了一次手感】
      只剩"必须先左键选中"这一条门槛时，玩家照样会卡住：点歪一格就白按。
      现在鼠标悬停在塔上按 U 也算数 —— 指向谁就升谁，不用先瞄准再点。
    """
    t = selected_tower(g)
    log(f"U 按下 | selected={logic.selected} | "
        f"选中的塔={type(t).__name__ if t else 'None'} | 金币={g.money}")
    if t is None:
        h = hover_slot()          # 实时鼠标位置，命中塔位就顺手选中
        if h is not None:
            logic.selected = h
            t = selected_tower(g)
            log(f"  （靠鼠标悬停自动选中了 {h} 号位）")
    if t is None:
        log("  → 拒绝：没选中任何塔")
        say(g, "先点一座塔", C_HINT, 1.6)
        return

    # 【v3.15 修】炮塔(level3)的下一级就是火塔(level5)，是唯一能继续升的进化塔。
    #   原来这一句 `if t.level >= 3` 把炮塔也拦成"已进化不能再升"，
    #   玩家按 U 想升炮塔没反应，只能去按 5 —— 但界面没告诉他有 5 键。
    #   现在炮塔按 U 直接走火塔进化，符合"炮塔的升级就是火塔"的直觉。
    if (isinstance(t, entities.tower_yuancheng) and t.level == 3):
        do_evolve(g, "huota")
        return
    if t.level >= 3:                        # 其余进化塔（冰/雷/风/火）不能再用 U 升
        log(f"  → 拒绝：已进化 level={t.level}")
        say(g, "已进化，不能再升", C_HINT, 1.6)
        return
    if t.level >= 2:                        # 0=1级 1=2级 2=3级(满)
        log(f"  → 拒绝：已满级 level={t.level}")
        keys = "3 / 4" if isinstance(t, entities.tower_yuancheng) else "6 / 7"
        say(g, f"已满级 · 按 {keys} 进化", C_HINT, 1.8)
        return

    price = upgrade_price(t)
    if g.money < price:
        log(f"  → 拒绝：金币不足 要={price} 有={g.money}")
        say(g, f"钱不够（要 {price}）", C_WARN, 1.6)
        return

    old = t.level
    g.money = logic.lvup(t, g.money)
    log(f"  → 成功：{old + 1}级 -> {old + 2}级  扣{price}  余额={g.money}  伤害={t.damage}")
    say(g, f"升到 {old + 2} 级  -{price}", C_OK, 1.4)
    add_floater(g, t, f"Lv.{t.level + 1} ↑", C_OK)


# 【v3.14】进化路线表：way → (中文名, 价格, 需要的塔类型, 前置等级, 达到等级)
EVOLVE_INFO = {
    "paota":  ("炮塔", settings.paota,  entities.tower_yuancheng, 2, 3),
    "bingta": ("冰塔", settings.bingta, entities.tower_yuancheng, 2, 4),
    "huota":  ("火塔", settings.huota,  entities.tower_yuancheng, 3, 5),
    "leita":  ("雷塔", settings.leita,  entities.tower_jinzhan,   2, 3),
    "fengta": ("风塔", settings.fengta, entities.tower_jinzhan,   2, 4),
}


def do_evolve(g, way):
    """按数字键进化选中的塔（v3.14 支持 5 条路线，见 EVOLVE_INFO）。

    三道门槛照旧、静默返回改成明确提示：
      ① 塔的类型对不对  ② 前置等级够不够  ③ 钱够不够
    """
    if way not in EVOLVE_INFO:
        return
    name, price, need_cls, need_lv, _ = EVOLVE_INFO[way]

    t = selected_tower(g)
    if t is None:                      # 同 do_upgrade：悬停也算选中
        h = hover_slot()
        if h is not None:
            logic.selected = h
            t = selected_tower(g)
    if t is None:
        say(g, "先点一座塔", C_HINT, 1.6)
        return
    if not isinstance(t, need_cls):
        want = "远程塔" if need_cls is entities.tower_yuancheng else "近战塔"
        say(g, f"{name}要{want}", C_WARN, 1.8)
        return
    if t.level != need_lv:
        if t.level < need_lv:
            say(g, f"{name}要先升到 {need_lv+1} 级", C_WARN, 1.8)
        else:
            say(g, f"已经是更高级的塔了", C_WARN, 1.8)
        return
    if g.money < price:
        say(g, f"钱不够（要 {price}）", C_WARN, 1.6)
        return

    g.money = logic.jinhua(t, g.money, way)
    say(g, f"{name}  -{price}", C_OK, 1.8)
    add_floater(g, t, name, C_OK)


def do_build(g, i):
    """鼠标左键点塔位：有塔 = 选中它，空位 = 建塔。"""
    if logic.shifou_zhanyong(i, g.jztowers, g.yctowers):
        # 点已有塔 = 选中。原来这里什么都不说，玩家不知道"选中"存在，
        # 自然也就发现不了 U 键。现在底部那行常驻状态已经会显示选中了哪座，
        # 不再弹 toast —— 每次点塔都弹一句会盖住画面，反而吵。
        return

    if logic.build_type is None:
        say(g, "先按 1 / 2 选塔种", C_HINT, 1.8)
        return

    price = settings.jzsc if logic.build_type == "jinzhan" else settings.ycsc
    if g.money < price:
        say(g, f"钱不够（要 {price}）", C_WARN, 1.6)
        return

    want = logic.build_type                 # 先记下来：jianta 内部会把它清成 None
    ok, g.money = logic.jianta(g.money, g.jztowers, g.yctowers, i)
    if ok:
        # 【v3.2 关键修复】jianta 内部会把 selected 清成 None（防连点叠塔），
        #   于是"建完塔立刻按 U"必然失败、只弹一句提示 —— 玩家感受就是"U 键坏了"。
        #   这里把选中补回来：位子上刚放了塔，再点同一格只会走"选中"分支，
        #   不会被连点叠塔，所以补回来没有任何副作用。
        logic.selected = i
        # 同理，build_type 也被清空了。不清的话玩家建完一座还想建第二座，
        #   点空地只会被回一句"先按 1 或 2 选塔种" —— 又是一件"按了没反应"。
        #   保留模式后可以连着建，想退出就再按一次 1 或 2。
        logic.build_type = want

        nxt = upgrade_price(logic.locate(i, g.jztowers, g.yctowers))
        tail = f" · U 升级 {nxt}" if nxt is not None else ""
        say(g, f"建成 -{price}{tail}", C_OK, 1.8)



def _jump_offset(e, t_ms):
    """跳跃子体的【视觉】上下偏移（屏幕像素，向上为正）。纯绘制，不改逻辑坐标。

    【为什么要单独抽一个函数】画怪的 draw_enemies 和点卡片的 _info_at
      都要知道"这只怪此刻画在哪个像素"。两处各算一次容易出现"看到的和点到的
      不是同一个位置"——怪跳起来了，你点它原来的位置才中。抽出来两边共用，
      保证【看到哪就点到哪】。
    【抛物线而不是正弦】正弦在最高点是圆的、起跳和落地太"顺"，像在飘；
      抛物线 4p(1-p) 起跳快、落地快、顶点短，才像真的蹬地蹦一下。
    【相位错开】每只怪有自己的 jump_phase，两只子体不会齐刷刷一起起跳。
    """
    if not getattr(e, "is_jump_child", False):
        return 0.0
    period = settings.JUMP_VIS_PERIOD * 1000.0        # 秒 → 毫秒
    phase = ((t_ms / period) + getattr(e, "jump_phase", 0.0)) % 1.0
    # 【v3.15】出生大跳：子体刚分裂出来那 0.9 秒用 110 的超高幅度，
    #   之后回落到常规 60。用出生时间算，纯视觉，逻辑坐标仍不动。
    born = getattr(e, "jump_born", None)
    height = settings.JUMP_VIS_HEIGHT
    if born is not None:
        age_ms = t_ms - born
        if age_ms < settings.JUMP_BIRTH_DUR * 1000.0:
            height = settings.JUMP_BIRTH_HEIGHT
    return 4.0 * height * phase * (1.0 - phase)


def _info_at(g, screen_pos):
    """鼠标是否点在"能开卡片的怪"身上：恶魔 BOSS 或三种精英。

    【为什么按屏幕坐标判】怪的实际位置是逻辑坐标，画出来会乘 SCALE(0.6)。
      恶魔头在屏幕上是半径 23 的圆，角还会往上伸 41 像素；
      如果拿逻辑坐标去比 23，点击范围会小一圈，玩家会觉得"点了没反应"。
      这里直接用 event.pos（屏幕像素）。
    【重叠时怎么判】精英可能正好走进恶魔的紫圈，两个判定区会叠在一起。
      这里不按"谁先被遍历到"，而是比【点到各自中心的距离 ÷ 自己的半径】，
      分数小的赢 —— 也就是你点得更正的那只。这样想点精英不会被恶魔抢走。
    【为什么只读不改】这个函数和卡片都只读取怪的数据，
      不碰 e.x / e.y / e.skill_t，怪该怎么走还怎么走。
    """
    sx, sy = screen_pos
    best, best_score = None, 1e9
    for e in g.enemies:
        is_boss = getattr(e, "is_boss", False)
        if not is_boss and not getattr(e, "is_elite", False):
            continue
        bx, by = to_screen(e.x, e.y)
        if is_boss:
            # 圆心上移 8 像素（脸和角合起来的视觉中心），半径 34 覆盖角尖
            radius, dy = 34, 8
        else:
            # 精英体型比普通怪大一圈：祭司有光环和法杖，噬塔者有触须。
            # 半径 26 覆盖住整只，又不至于大到点空地也弹卡。
            radius, dy = 26, 4
        d = math.hypot(sx - bx, sy - (by - dy))
        if d <= radius and d / radius < best_score:
            best, best_score = e, d / radius
    return best


def handle_events(g):
    """收事件。返回 (还开不开窗口, 当前的 Game)。

    【为什么要把 g 返回出去】
      按 R 重开时 g 会换成一个新对象，主循环里的 g 必须跟着换。
      如果这里只改局部变量不返回，主循环还拿着旧对象，按 R 就像没反应。
    """
    for event in pygame.event.get():   # 这一句必须每帧执行，否则窗口"未响应"
        if event.type == pygame.QUIT:
            return False, g

        # ---------------- 键盘 ----------------
        if event.type == pygame.KEYDOWN:
            # 【v3.2】先记下按了什么键，右上角会闪一下。
            #   pygame.key.name() 会把虚拟键码翻成人看的字符串：
            #   字母是小写的 "u"，方向键是 "up"、"left"，这里统一转大写。
            g.last_key = pygame.key.name(event.key).upper()
            g.key_time = 1.2
            log(f"KEYDOWN {g.last_key}")

            if event.key == pygame.K_ESCAPE:
                return False, g

            elif event.key == pygame.K_p:
                if g.state == "playing":
                    p = logic.zanting()      # 一行搞定，内部自己翻转
                    say(g, "暂停" if p else "继续", C_HINT, 1.0)
                else:
                    # 胜负已分时按 P 只切一个布尔值，遮罩却不会出现（结算优先），
                    # 玩家会以为"暂停坏了"。直接说明白。
                    say(g, "已结束 · R 重开", C_HINT, 1.4)

            elif event.key == pygame.K_r:
                g = Game()               # 重开：整个换新，不会漏清某个变量
                g.last_key = "R"         # 新对象要补回来，不然键位提示就不闪了
                g.key_time = 1.2
                say(g, "重开", C_OK, 1.2)

            elif event.key == pygame.K_SPACE:
                if g.lock_active:
                    # 【v3.10】封锁期间空格只计数，绝不切倍速。
                    #   space_held 保证"按住不放"的系统连发不会自动刷满 50 下；
                    #   必须真的松开再按，才符合"快速敲击"。
                    if (not logic.paused and not g.space_held
                            and not getattr(event, "repeat", False)):
                        g.space_held = True
                        g.lock_taps += 1
                        log(f"封锁敲击 {g.lock_taps}/{settings.LOCK_TAPS}")
                        if g.lock_taps >= settings.LOCK_TAPS:
                            g.lock_active = False
                            g.lock_boss = None
                            g.space_held = False
                            say(g, "塔已解锁！", C_OK, 1.8)
                            log("全面封锁解除")
                else:
                    g.speed = 1.0 if g.speed > 1.0 else 2.0
                    say(g, f"速度 {int(g.speed)}x", C_HINT, 1.0)

            elif event.key == pygame.K_m:
                now_muted = sfx.toggle_mute()
                say(g, "静音" if now_muted else "音效开", C_HINT, 1.0)

            elif event.key == pygame.K_1:
                t = logic.xuanze("jinzhan")
                say(g, "近战塔 100" if t else "取消", C_HINT, 1.2)

            elif event.key == pygame.K_2:
                t = logic.xuanze("yancheng")
                say(g, "远程塔 120" if t else "取消", C_HINT, 1.2)

            elif event.key in (pygame.K_u, pygame.K_UP):
                # 【v3.2】↑ 方向键和 U 是同一个功能。字母键被输入法吞掉的时候，
                #   方向键还能用——多一条路，少一次"这键坏了"。
                do_upgrade(g)

            elif event.key == pygame.K_3:
                do_evolve(g, "paota")          # 远程2级 → 炮塔

            elif event.key == pygame.K_4:
                do_evolve(g, "bingta")         # 远程2级 → 冰塔

            elif event.key == pygame.K_5:
                do_evolve(g, "huota")          # v3.14 炮塔 → 火塔

            elif event.key == pygame.K_6:
                do_evolve(g, "leita")          # v3.14 近战满级 → 雷塔

            elif event.key == pygame.K_7:
                do_evolve(g, "fengta")         # v3.14 近战满级 → 风塔

        # 空格松开：给下一次敲击"上膛"。没有这一句，长按就只会算一下。
        elif event.type == pygame.KEYUP:
            if event.key == pygame.K_SPACE:
                g.space_held = False

        # ---------------- 鼠标 ----------------
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if logic.paused or g.state != "playing":
                # 【v3.1】结算画面上点一下也算"重开"，防止键盘焦点跑掉后按 R 无反应
                if g.state in ("win", "lose") and event.button == 1:
                    g = Game()
                    say(g, "重开", C_OK, 1.2)
                continue

            # 【v3.9.2】左键点恶魔 / 精英 → 弹一张跟着它走的小卡片。
            #   全场共用一张：点谁显示谁，再点同一只收起，点另一只直接切换。
            #   放在建塔/卖塔之前：怪常常正好路过塔位，若先走 select_slot，
            #   点它就会顺手取消选中，玩家会以为"点怪把我的选择清掉了"。
            #   这里 continue 掉，纯展示，不暂停、不减速、不改它的血量位置。
            if event.button == 1:
                hit = _info_at(g, event.pos)
                if hit is not None:
                    if g.info_card_e is hit and g.info_card_t > 0:
                        g.info_card_e = None
                        g.info_card_t = 0.0
                        say(g, "已收起介绍", C_HINT, 1.0)
                    else:
                        g.info_card_e = hit
                        g.info_card_t = 4.0
                        who = getattr(hit, "is_elite", None) or "BOSS"
                        log(f"卡片打开 {who} 血{int(hit.hp)}")
                    continue

            # 【最容易踩的坑】event.pos 是屏幕坐标（0~1280），
            #   select_slot 要的是逻辑坐标（0~2042）。必须除以 SCALE。
            #   忘了除不会报错，只是"怎么点都没反应"——实测过，返回永远是 None。
            mx = event.pos[0] / settings.SCALE
            my = event.pos[1] / settings.SCALE
            i = logic.select_slot(mx, my)    # 顺手把"上一次的选中"清掉

            if i is None:
                continue                     # 点在空白处：只是取消选中

            if event.button == 1:            # 左键：建塔 / 选中已有塔
                do_build(g, i)

            elif event.button == 3:          # 右键：卖塔
                sell_tower(g, i)

    return True, g


# ============================================================
# 四、每帧更新（数字变，画面才跟着变）
# ============================================================

def _any_in_range(t, enemies):
    """射程内有没有活着的怪。

    【为什么音效需要这个】近战塔的 update 有个特点：它不管范围内有没有怪，
      冷却一到就照样扣掉一个周期（扣血那步是空循环）。
      也就是说光看 gap_time 变小，只能得出"节奏到了"，不能得出"打到了"。
      少了这一句，塔会在空地上一直"咚、咚、咚"，非常出戏。
    """
    r = t.attack_r
    for e in enemies:
        if math.hypot(e.x - t.x, e.y - t.y) <= r:
            return True
    return False


# ============================================================
# 四、恶魔 BOSS（v3.7）
# ============================================================
# 【为什么不新建一个 Boss 类】
#   BOSS 需要的东西，entities.enemy 已经全有了：沿路径走、被子弹追、被冰塔减速、
#   漏了扣命。真正缺的只有两样：① 一个"我是 BOSS"的身份标记 ② 一个周期技能。
#   为这两样东西另写一个类，就得把上面那四件事再实现一遍 —— 以后改走路逻辑
#   还要改两处，是纯粹的负担。所以标记和技能都直接挂在 enemy 实例上。
#
# 【为什么标记是刷完怪之后补的】
#   logic.shuaguai 只吃 (速度, 血量, 伤害) 三元组，没有"身份"这一栏，
#   而 logic.py 是队友的文件，改它就多一处以后要合并的冲突。
#   改在 main 里，刷完按血量认一遍，effect 完全一样。

def _make_boss(g, e):
    """把一只普通怪升级成恶魔 BOSS：加身份、初始化技能计时。"""
    e.is_boss = True
    e.skill_phase = "cool"                    # cool 冷却 / warn 预警 / on 生效
    # 【为什么从半个冷却开始】一出生就放技能，玩家还没走到位置就被罩住，
    #   体验是"莫名其妙"。半个冷却给它几秒"亮相"的时间，也给了玩家反应时间。
    e.skill_t = settings.BOSS_SKILL_CD * 0.5
    e.skill_r = settings.BOSS_SKILL_R
    # 【v3.10】全面封锁整局只触发一次，靠这只怪身上的标记记住"放过了"
    e.lock_done = False
    # 登场提示放在屏幕下方，不放在头顶：
    #   头顶那 54×8 的血条 + 两只能角已经占了上方全部空间，
    #   再挤一行飘字就是三层叠在一起（试过，糊成一团）。
    say(g, "恶魔降临", (222, 152, 255), 2.5)


def _make_elite(g, e, kind):
    """把一只普通怪升级成精英：加身份、初始化技能计时、报一次名字。"""
    e.is_elite = kind
    e.pulse_t = 0.0
    if kind == "priest":
        # 半个冷却出场：让它先走几步再开光环，玩家才看得清"是谁在放"
        e.skill_t = settings.PRIEST_CD * 0.5
        say(g, "血祭司出现 —— 它在给周围的怪加速", (150, 236, 206), 2.4)
    elif kind == "devourer":
        e.skill_t = settings.DEVOUR_CD * 0.4
        say(g, "噬塔者出现 —— 它靠得太近会吞塔", (196, 228, 132), 2.4)
    elif kind == "splitter":
        e.split_left = settings.SPLIT_TIMES
        e.skill_t = 0.0
    elif kind == "jumper":
        # 【v3.13】跳跃母体：自己不跳，死后放 2 只跳跃子体。
        #   母体走法和普通怪一样，塔照常打；真正会跳的是它死后的子体。
        e.split_left = settings.JUMP_SPLIT_TIMES
        e.skill_t = 0.0
        say(g, "跳跃母体出现 —— 打掉它会蹦出两只", (255, 186, 120), 2.2)
    elif kind == "healer":
        # 【v3.14】奶怪：半个冷却后开始给周围怪回血
        e.skill_t = settings.HEALER_CD * 0.5
        e.heal_fx = 0.0
        say(g, "奶怪出现 —— 它会给周围的怪回血，优先打掉", (150, 255, 170), 2.4)
    elif kind == "lian":
        # 【v3.21】小莲：能量链由 _lian_step 每帧自动配对，无需初始化计时
        e.lian_partner = None
        say(g, "小莲出现 —— 两只之间有能量链，链在双方减伤", (255, 170, 220), 2.4)
    log(f"精英出场 {kind} 血{int(e.max_hp)} 速度{int(e.speed)}")


def _boss_step(g, dt):
    """推进 BOSS 的技能状态机，并结算领域的"保护队友"。

    状态循环： cool(12s) → warn(1.2s 预警) → on(3.5s 生效) → cool …

    【为什么一定要有预警】这个技能会削弱玩家的塔，属于"剥夺玩家能力"的效果。
      没有预警的话，玩家只会感觉到"我的塔突然变慢了"，然后怀疑是 bug。
      1.2 秒的闪烁细圈，等于提前告诉他"接下来 3 秒别指望塔"。
    """
    for e in g.enemies:
        if not getattr(e, "is_boss", False):
            continue

        e.skill_t -= dt
        if e.skill_phase == "cool":
            if e.skill_t <= 0:
                e.skill_phase = "warn"
                e.skill_t = settings.BOSS_SKILL_WARN
        elif e.skill_phase == "warn":
            if e.skill_t <= 0:
                e.skill_phase = "on"
                e.skill_t = settings.BOSS_SKILL_DUR
                # 【这里为什么不弹提示】屏幕上方已经有一行常驻状态
                #   （"恶魔领域 · 塔攻速 -55%"），再弹一句"塔被压制"是同一件事
                #   说两遍，还挡住画面。第一次登场时的说明交给"恶魔降临"那行飘字。
        else:                                  # on
            if e.skill_t <= 0:
                e.skill_phase = "cool"
                e.skill_t = settings.BOSS_SKILL_CD
                continue
            # 保护队友：圈内除 BOSS 自己以外的怪慢慢回血。
            #   【为什么给自己回血要排除】BOSS 血量本来就厚，再自我修复会变成
            #   打不死的肉山，那是"难"不是"有意思"。它保护的是手下。
            for other in g.enemies:
                if other is e or getattr(other, "is_boss", False):
                    continue
                if other.hp <= 0:
                    continue
                if math.hypot(other.x - e.x, other.y - e.y) <= e.skill_r:
                    other.hp = min(
                        other.max_hp,
                        other.hp + other.max_hp * settings.BOSS_HEAL_RATE * dt,
                    )


def _lock_step(g, dt):
    """全面封锁：BOSS 半血触发一次，敲满 50 下空格才解锁。

    【为什么放在塔开火之前】这一帧就要把塔冻住，不能让它在封锁生效时
      还按老样子开一炮。放在后面会出现"提示已经弹出来，塔却刚打了一发"。
    【为什么 BOSS 死了自动解锁】不然玩家得对着空场敲满 50 下，
      那不是难度，是刁难。
    """
    if not g.lock_active:
        for e in g.enemies:
            if not getattr(e, "is_boss", False) or getattr(e, "lock_done", False):
                continue
            if e.hp <= e.max_hp * settings.LOCK_TRIGGER_HP:
                e.lock_done = True
                g.lock_active = True
                g.lock_taps = 0
                g.lock_elapsed = 0.0
                g.lock_boss = e
                g.space_held = False     # 从这一刻起，空格只算敲击
                say(g, "全面封锁！空格 50 下解锁", (255, 110, 110), 3.0)
                log(f"全面封锁触发 BOSS血{int(e.hp)}/{int(e.max_hp)}")
        return

    g.lock_elapsed += dt                 # 显示"已锁定几秒"，不是倒计时
    b = g.lock_boss
    if b is None or b.hp <= 0 or b not in g.enemies:
        g.lock_active = False
        g.lock_boss = None
        g.space_held = False
        say(g, "BOSS 已倒 · 塔恢复", C_OK, 1.4)


def _boss_rate_mult(t, g):
    """这座塔现在被几个邪能领域罩着 → 返回攻速乘数（1.0 = 正常）。

    【实现方式：缩放 dt】entities 里两个塔的 update 都是"gap_time 每帧加 dt，
     攒满一个周期才开火"。所以把 dt 乘 0.45，塔的射速就变成 45%，
      而不需要碰 entities.py 里任何一行。
      多个 BOSS 的领域不叠加（返回单值），否则两只叠一起会把塔彻底压死。
    """
    for e in g.enemies:
        if getattr(e, "is_boss", False) and e.skill_phase == "on":
            if math.hypot(t.x - e.x, t.y - e.y) <= e.skill_r:
                return settings.BOSS_TOWER_RATE
    return 1.0


def _in_fire_ring(t, g):
    """这座塔是否站在某个 BOSS 的火圈里（领域 on 时领域范围就是火圈范围）。
    火圈和邪能领域同生同灭，不另设计时器——玩家看到紫圈里有火，就是这个意思。"""
    for e in g.enemies:
        if getattr(e, "is_boss", False) and e.skill_phase == "on":
            if math.hypot(t.x - e.x, t.y - e.y) <= e.skill_r:
                return True
    return False


def _tower_damage_mult(t, g):
    """火圈对这座塔的【伤害】乘数（v3.14）。1.0=正常。

    三条规则（用户确认）：
      ① 普通塔在火圈里：伤害 ×0.75（-25%）
      ② 冰塔(level4远程)在火圈里：不受减伤，但减速失效（减速失效在子弹里处理）
      ③ 火塔(level5远程)在火圈里：完全免疫，伤害不减
    ⚠ 近战塔的伤害是在 entities 里直接扣的、不走这个乘数；
      所以火圈减伤对近战塔通过【传参缩放 self.damage】实现——见调用处。
    """
    if not _in_fire_ring(t, g):
        return 1.0
    is_remote_ice = isinstance(t, entities.tower_yuancheng) and t.level == 4
    is_remote_fire = isinstance(t, entities.tower_yuancheng) and t.level == 5
    if is_remote_ice or is_remote_fire:
        return 1.0
    return 1.0 - settings.FIRE_RING_DAMAGE_CUT


def _fire_ring_enemy_step(g, dt):
    """【v3.15】火圈里的怪（队友）获得减伤：受到伤害 ×0.75。
    每帧先重置所有怪为 1.0，再给圈内的设成 0.75——这样怪走出圈就立刻恢复，
    不会出现"离开火圈还一直减伤"的残留。"""
    for e in g.enemies:
        e.dmg_taken = 1.0
    for b in g.enemies:
        if not (getattr(b, "is_boss", False) and b.skill_phase == "on"):
            continue
        for e in g.enemies:
            if e is b or e.hp <= 0:
                continue
            if math.hypot(e.x - b.x, e.y - b.y) <= b.skill_r:
                e.dmg_taken = 1.0 - settings.FIRE_RING_DAMAGE_CUT


def _burn_step(g, dt):
    """灼烧结算（v3.14）：挂在怪身上的 burn_t 每帧扣 dps 血、倒计时。
    火塔子弹命中时设 e.burn_t = burn_time；这里负责持续伤害和到期。"""
    for e in g.enemies:
        bt = getattr(e, "burn_t", 0)
        if bt > 0:
            e.hp -= settings.burn_dps * dt * getattr(e, "dmg_taken", 1.0)
            e.burn_t = max(0.0, bt - dt)


def _lian_step(g, dt):
    """小莲共生链接（v3.21）：两只小莲互连；落单的那只找最近的 boss 补位。
    链在 → 双方受伤 ×(1-0.35)。一方死了链立刻断，另一方恢复原样。

    【为什么每帧重算】怪随时会死、会走出范围，链接关系不是一成不变的。
      每帧先重置所有小莲的链接对象为 None，再重新配对，断了就自然消失。
    【和火圈减伤的关系】火圈那步先跑、把 dmg_taken 设成 0.75；这里【相乘】
      再乘 0.65，两个减伤能叠加，不会互相覆盖。
    """
    lians = [e for e in g.enemies if getattr(e, "is_elite", None) == "lian" and e.hp > 0]
    for e in lians:
        e.lian_partner = None

    # ① 两只小莲互连：按出现顺序两两配对
    for i in range(0, len(lians) - 1, 2):
        a, b = lians[i], lians[i + 1]
        if math.hypot(a.x - b.x, a.y - b.y) <= settings.LIAN_LINK_R:
            a.lian_partner, b.lian_partner = b, a

    # ② 落单的小莲：找最近的 boss（恶魔 / 其他精英）补位
    for a in lians:
        if a.lian_partner is not None:
            continue
        best, best_d = None, settings.LIAN_LINK_R
        for e in g.enemies:
            if e is a or e.hp <= 0:
                continue
            if not (getattr(e, "is_boss", False) or getattr(e, "is_elite", None)):
                continue
            d = math.hypot(a.x - e.x, a.y - e.y)
            if d < best_d:
                best, best_d = e, d
        if best is not None:
            a.lian_partner = best

    # ③ 把减伤乘进 dmg_taken（双方都减，包括被补位的 boss）
    #   用 id 集合去重：一只 boss 可能被多只小莲同时连，只减一次，不叠乘。
    mult = 1.0 - settings.LIAN_LINK_DMG_CUT
    cut_ids = set()
    for a in lians:
        p = a.lian_partner
        if p is None or p.hp <= 0:
            continue
        for e in (a, p):
            if id(e) not in cut_ids:
                e.dmg_taken *= mult
                cut_ids.add(id(e))


def _healer_step(g, dt):
    """奶怪技能（v3.14）：每 CD 秒给半径内的怪回 5% 最大血，不回自己。"""
    for h in g.enemies:
        if getattr(h, "is_elite", None) != "healer":
            continue
        if getattr(h, "heal_fx", 0) > 0:      # 绿环特效倒计时
            h.heal_fx = max(0.0, h.heal_fx - dt)
        h.skill_t = getattr(h, "skill_t", 0) - dt
        if h.skill_t > 0:
            continue
        h.skill_t = settings.HEALER_CD
        h.heal_fx = 0.5                      # 给绘制用的绿色扩散环计时
        for e in g.enemies:
            if e is h or e.hp <= 0:
                continue
            if math.hypot(e.x - h.x, e.y - h.y) <= settings.HEALER_R:
                e.hp = min(e.max_hp, e.hp + e.max_hp * settings.HEALER_RATE)
                # 【v3.15】给被回血的怪加一个绿环 + "+血"飘字，让回血看得见
                g.vfx.append(("heal", e.x, e.y, pygame.time.get_ticks()))


def _elite_step(g, dt):
    """推进三只精英怪各自的技能。

    【为什么三种技能写在一个函数里，而不是三个类】
      和 BOSS 那里同样的理由：它们缺的只是"一个身份 + 一段周期逻辑"，
      走路、挨打、漏怪、被减速全都已经复用了 entities.enemy。
      按 kind 分支写，读起来就是三张独立的说明书，改其中一个不碰另外两个。
    """
    for e in g.enemies:
        kind = getattr(e, "is_elite", None)
        if not kind:
            continue
        if e.pulse_t > 0:
            e.pulse_t -= dt

        # ---------- 血祭司：给周围的怪加速 ----------
        if kind == "priest":
            e.skill_t -= dt
            if e.skill_t > 0:
                continue
            e.skill_t = settings.PRIEST_CD
            e.pulse_t = 0.7                     # 画面上闪一圈青白脉冲
            for other in g.enemies:
                if other is e or other.hp <= 0:
                    continue
                if math.hypot(other.x - e.x, other.y - e.y) > settings.PRIEST_R:
                    continue
                # 【为什么先看 aura_t】已经在光环里的怪只刷新剩余时间，不再乘一次 1.3。
                #   否则连续两轮光环叠起来会变成 ×1.69，怪直接飞走，那是 bug 观感。
                if getattr(other, "aura_t", 0) <= 0:
                    other.aura_base = other.speed
                    other.speed = other.speed * settings.PRIEST_BUFF
                other.aura_t = settings.PRIEST_BUFF_DUR

        # ---------- 噬塔者：吞掉一座塔 ----------
        elif kind == "devourer":
            e.skill_t -= dt
            if e.skill_t > 0:
                continue
            best_d = 1e9
            target = None
            for t in g.jztowers + g.yctowers:
                if getattr(t, "devour_t", 0) > 0 or getattr(t, "devour_warn", 0) > 0:
                    continue                    # 已经在被吞 / 已在预警的塔不重复盯
                d = math.hypot(t.x - e.x, t.y - e.y)
                if d <= settings.DEVOUR_R and d < best_d:
                    best_d = d
                    target = t
            if target is not None:
                target.devour_warn = settings.DEVOUR_WARN
                e.devour_target = target          # 记下来，绘制时画一条"锁链"指过去
                e.skill_t = settings.DEVOUR_CD
                say(g, "噬塔者盯上了一座塔 —— 快打它", (255, 176, 120), 2.0)


def _aura_step(g, dt):
    """加速光环的到期恢复。必须在怪移动【之前】跑。

    【为什么单独一个函数】血祭司只负责"施加"，恢复必须每帧检查，
      两件事拆开写才不会在祭司死后留下永久加速的怪。
    """
    for e in g.enemies:
        if getattr(e, "aura_t", 0) > 0:
            e.aura_t -= dt
            if e.aura_t <= 0:
                e.aura_t = 0
                e.speed = getattr(e, "aura_base", e.speed)


def _devour_step(g, dt):
    """推进"预警 → 被吞 → 吐出来"这条状态链。"""
    for t in g.jztowers + g.yctowers:
        if getattr(t, "devour_warn", 0) > 0:
            t.devour_warn -= dt
            if t.devour_warn <= 0:
                t.devour_warn = 0
                t.devour_t = settings.DEVOUR_DUR
                say(g, "一座塔被吞掉了 —— 撑住，它会吐出来", (186, 226, 132), 2.0)
        elif getattr(t, "devour_t", 0) > 0:
            t.devour_t -= dt
            if t.devour_t <= 0:
                t.devour_t = 0
                say(g, "被吞的塔回来了", (150, 230, 190), 1.4)


def _split_step(g, dt):
    """分裂体死亡时在原地分成两只。

    【为什么放在 clean_up 之前】clean_up 会把 hp<=0 的怪从名单里删掉并发赏金。
      我们抢在它前面把子怪塞进 g.enemies，玩家看到的就是"打爆一个、冒出两个"，
      而赏金只算母体那一次，不会因为分裂白拿钱。
    """
    for fx in g.split_fx:
        fx[2] += dt
    if g.split_fx:
        g.split_fx = [fx for fx in g.split_fx if fx[2] < 0.45]

    for e in list(g.enemies):
        if e.hp > 0 or e.finish:
            continue
        if getattr(e, "split_left", 0) <= 0:
            continue
        e.split_left = 0                        # 只分裂一次，子怪不会再裂
        g.split_fx.append([e.x, e.y, 0.0])
        tgt = min(e.target, len(settings.Waypoints) - 1)
        # 【v3.13】分两种母体：普通分裂体 → 普通子怪；跳跃母体 → 跳跃子体。
        #   靠 is_elite 区分，不看血量——血量签名只用来"认妈妈"，子怪不进签名表。
        is_jump = getattr(e, "is_elite", None) == "jumper"
        c_hp = settings.JUMP_CHILD_HP if is_jump else settings.SPLIT_CHILD_HP
        c_spd = settings.JUMP_CHILD_SPEED if is_jump else settings.SPLIT_CHILD_SPEED
        c_dmg = settings.JUMP_CHILD_DAMAGE if is_jump else settings.SPLIT_CHILD_DAMAGE
        c_r = settings.JUMP_CHILD_R if is_jump else 9
        n_child = settings.JUMP_SPLIT_TIMES if is_jump else settings.SPLIT_TIMES
        # 【左右分开出生】2 只时放在妈妈两侧 ±13，不会叠在一起看着像 1 只。
        #   写成 (k for k in ...) 是为了兼容以后改数量（>2 时均匀分布）。
        offsets = [(-1 + 2 * i / max(1, n_child - 1)) * 22 for i in range(n_child)]
        # 【v3.20】跳跃母体的子体【往前跳 3 个路径点】出生：
        #   实测母体死在前中段、子体跟着在原地出生，会立刻被密集的塔清光，
        #   加血加数量都无效。跳到后段（塔稀疏区）才有机会压到防线。
        #   ⚠ 留 1 个余量：target 最大是 len-1，出生点不能是终点本身，
        #     否则子体一出生就 finish=True 直接算漏怪（白扣命，玩家还没看到）。
        if is_jump:
            spawn_idx = min(tgt + settings.JUMP_SPAWN_SKIP,
                            len(settings.Waypoints) - 2)
            sx, sy = settings.Waypoints[spawn_idx]
            child_target = min(spawn_idx + 1, len(settings.Waypoints) - 1)
            # 【v3.21 微调】沿出生路段再往前挪一点（比例），做"跳4"和"跳5"之间的中间值。
            #   跳4完全不漏、跳5直接漏8命，这一格跨度太大；用 0.4 段找平衡。
            adv = getattr(settings, "JUMP_SPAWN_ADVANCE", 0.0)
            if 0 < adv < 1 and child_target < len(settings.Waypoints):
                nx, ny = settings.Waypoints[child_target]
                sx = sx + (nx - sx) * adv
                sy = sy + (ny - sy) * adv
                # ⚠ advance≥1 会直接落到拐点上，此时 target 必须指向再下一个，
                #   否则怪朝"自己脚下"走、distant=0 后 target 猛增直到越界崩游戏。
                #   我们把上限压在 0.95，永远不真正落到拐点，target 保持有效。
        else:
            spawn_idx = None
            sx, sy = e.x, e.y
            child_target = tgt
        for k in offsets:
            c = entities.enemy(c_spd, c_hp, c_dmg, 0, r=c_r)
            # 【为什么要手动改坐标】enemy 的构造函数只认"从第几个路径点出生"，
            #   子怪要出现在指定位置（原地或跳到后段），否则会从地图左侧走进来。
            c.locate = [sx + k, sy]
            c.target = child_target
            if is_jump:
                # 跳跃标记：绘制时按这个做抛物线起伏。逻辑坐标一点没动。
                c.is_jump_child = True
                # 每只子体错开相位，两只不会同步起跳（同步像复制粘贴，很假）
                c.jump_phase = 0.5 if k > 0 else 0.0
                # 【v3.15】出生大跳：记下诞生时刻，头 0.9 秒蹦 110 像素
                c.jump_born = pygame.time.get_ticks()
            # 【为什么子怪不给赏金】logic.clean_up 是无条件按 kill_money 发钱的，
            #   而一个分裂体等于白送 2 份赏金 —— 打分裂体反而更赚，玩家会希望它多裂。
            #   这里打个标记，clean_up 之后把钱扣回来（见 update ⑥）。
            c.no_bounty = True
            g.enemies.append(c)


def update(g, dt):
    # ---------- ⓪ 提示条倒计时 ----------
    # 放在暂停判断【之前】：暂停时提示也要能自己消失，否则中途暂停再继续，
    # 上一句"金币不足"会一直挂在屏幕底下。
    if g.toast_time > 0:
        g.toast_time -= dt
    # 键位自检的显示时间：跟暂停无关，暂停时按 P 也要能立刻看到反应
    if g.key_time > 0:
        g.key_time -= dt

    # 暂停 / 已结束：整段跳过，时间就不推进。
    # 【为什么这样就够了】怪、塔、子弹全靠这里喂 dt 才会动，
    #   不喂它们自然静止，逻辑层不需要为暂停写任何额外代码。
    if logic.paused or g.state != "playing":
        return

    # ---------- 怪物介绍卡片计时（v3.9.2）----------
    # 用【真实时间】而不是乘过倍速的 dt：玩家按 2x 时卡片也该看 4 秒，
    # 否则 2x 下只剩 2 秒，字还没读完就消失了。
    # 目标怪死了或不在场上，卡片立刻收掉，免得跟着一只已经不存在的怪飘。
    if g.info_card_t > 0:
        g.info_card_t -= dt
        ce = g.info_card_e
        if ce is None or ce.hp <= 0 or ce not in g.enemies:
            g.info_card_e = None
            g.info_card_t = 0.0

    dt = dt * g.speed        # 倍速就是"把这一帧的时间放大"，所有东西一起快

    # ---------- ⓪ 飘字：往上飘 + 淡出 ----------
    # 【为什么放在暂停 return 之后】暂停时字应该定格，不该继续飘走。
    for f in g.floaters:
        f[1] -= 34 * dt      # 逻辑坐标里每秒上移 34
        f[4] -= dt
    if g.floaters:
        g.floaters = [f for f in g.floaters if f[4] > 0]

    # ---------- ① 波次调度（v3 改过，这是最关键的一处） ----------
    # 原逻辑：队列一空就开下一波 → 实测 4 波怪在 9 秒内全倒出来，同屏 47 只。
    # 现在：上一波刷完了，还要等"场上剩得不多"并且"隔够 WAVE_GAP 秒"才开。
    if not g.ls:
        if logic.wavenumber < len(settings.waves):     # 还有波没放
            if len(g.enemies) <= settings.WAVE_CLEAR:  # 场上快清空了
                g.wave_cd -= dt
                if g.wave_cd <= 0:
                    g.ls = logic.wave_start()          # 真的开下一波
                    g.wave_cd = settings.WAVE_GAP
            else:
                g.wave_cd = settings.WAVE_GAP          # 场上还挤着，计时重置

    # ---------- ② 刷怪节拍 ----------
    group = logic.wave(dt, g.ls)     # 攒够 chongsheng 秒就吐一批，可能为空
    if group:
        n0 = len(g.enemies)          # 记住刷怪前的数量，下面靠它算出"刚刷出来的那几只"
        logic.shuaguai(group, g.enemies)
        # 【v3.7】按血量认 BOSS：shuaguai 造完，才轮到我们给它们加身份。
        #   once_number=1，所以一批通常就 1 只，但写成循环以后改了刷怪批大小也不会错位。
        # 【v3.9】同样的位置认精英：血量命中 ELITE_BY_HP 的就是精英。
        #   先判 BOSS 再判精英，是因为 BOSS 的血量门槛（3000）高于所有精英，
        #   顺序反过来也不会错，但这样写读起来是"先大后小"，不会有人怀疑漏判。
        for k, (sp, hp, dmg) in enumerate(group):
            e = g.enemies[n0 + k]
            if hp >= settings.BOSS_HP_MIN:
                _make_boss(g, e)
            else:
                kind = settings.ELITE_BY_HP.get(hp)
                if kind:
                    _make_elite(g, e, kind)
                else:
                    # 【v3.22】普通怪属性小幅上调（用户："对怪的属性再升级一点"）。
                    #   只放大【没有身份的普通怪】——BOSS/精英靠精确血量签名识别，
                    #   动它们的血量会认不出。放在识别之后，改血量不影响判定。
                    buff = getattr(settings, "NORMAL_ENEMY_BUFF", 1.0)
                    if buff != 1.0:
                        e.max_hp = int(e.max_hp * buff)
                        e.hp = e.max_hp

    # ---------- ③ 怪移动 ----------
    # 【v3.9】先处理加速光环的到期：光环要撤掉，这一帧的速度才是对的。
    _aura_step(g, dt)
    for e in g.enemies:
        e.update(dt)

    # ---------- ③.5 恶魔 BOSS 的邪能领域 ----------
    # 【为什么放在塔开火之前】技能要在这一帧就生效：先算好谁被压制，
    #   紧接着的塔循环才会用同一个结果喂 dt。放到后面就得等下一帧，差一帧而已，
    #   但"先因后果"的顺序摆在代码里，读一眼就知道谁影响谁。
    _boss_step(g, dt)

    # ---------- ③.6 精英怪的技能（v3.9）----------
    # 顺序：先精英施法 → 再推进"吞塔"的状态链 → 再开火。
    #   这样噬塔者这一帧盯上的塔，同一帧就会开始闪红预警，
    #   玩家的视觉反馈和逻辑是同帧的，不会出现"提示晚半拍"。
    _elite_step(g, dt)
    _devour_step(g, dt)
    _healer_step(g, dt)          # 【v3.14】奶怪给周围怪回血
    _fire_ring_enemy_step(g, dt) # 【v3.15】火圈里的怪减伤25%
    _lian_step(g, dt)            # 【v3.21】小莲共生链接减伤35%（必须排在火圈后，相乘叠加）
    # 【v3.10】全面封锁必须赶在塔开火之前判定：同一帧就冻住。
    _lock_step(g, dt)

    # ---------- ④ 塔开火 ----------
    # 【v3.5 音效接在这里，为什么是这么接的】
    #   音效必须长在"真的打出去了"那一刻。但 entities.py 的 update 是 void，
    #   打完什么都不说；而我又不想为了放个声音去改队友的 entities.py
    #   （那个文件以后要合并，改动越少越好）。
    #   于是看 gap_time（攻击冷却）：这两个 update 内部的写法都是
    #       「攒满冷却 → 扣掉一个周期 → 才真的打」
    #   没开火时 gap_time 只往上加，永远不会变小；
    #   一旦变小，就说明这一帧刚扣掉一个周期 = 刚开火。
    #   这是唯一不用改 entities.py 又能精确抓到开火帧的地方。
    sfx.begin_frame()

    for t in g.jztowers:
        # 【v3.10】全面封锁：整段跳过，塔的 gap_time 冻住，解锁瞬间照常开火
        if g.lock_active:
            break
        # 【v3.9】被噬塔者吞掉的塔整段跳过：不攒冷却、不攻击、不发声。
        #   冷却计时也一起冻住，所以吐出来的瞬间必有一发，补偿感更明显。
        if getattr(t, "devour_t", 0) > 0:
            continue
        before = t.gap_time
        # 【v3.14 火圈减伤】开火前临时把伤害乘上减伤系数，子弹创建时会拷走这个值；
        #   开火后立刻还原（塔的 damage 属性本身不变，只是这一发吃减伤）。
        dmg0 = t.damage
        t.damage = dmg0 * _tower_damage_mult(t, g)
        # 【v3.7】dt 乘上压制度：在恶魔领域里就只吃 45% 的时间，射速自然慢下来
        # 【v3.14】近战塔改成发子弹后，多传一个 g.bullets（签名 update(enemies,dt,bullets)）
        t.update(g.enemies, dt * _boss_rate_mult(t, g), g.bullets)
        t.damage = dmg0                      # 还原，别让减伤累积到下一发
        # 近战塔冷却到了也会在空地上扣周期，所以还要确认射程里真有怪
        if t.gap_time < before and _any_in_range(t, g.enemies):
            sfx.play("jinzhan")

    for t in g.yctowers:
        if g.lock_active:
            break
        if getattr(t, "devour_t", 0) > 0:
            continue
        before = t.gap_time
        dmg0 = t.damage
        t.damage = dmg0 * _tower_damage_mult(t, g)                   # v3.14 火圈减伤
        n_bullets = len(g.bullets)
        t.update(dt * _boss_rate_mult(t, g), g.bullets, g.enemies)   # 远程：dt 在前
        t.damage = dmg0
        # 【v3.14】冰塔在火圈里：这一发子弹不减速（火圈克制冰塔，用户确认）
        if (isinstance(t, entities.tower_yuancheng) and t.level == 4
                and _in_fire_ring(t, g)):
            for b in g.bullets[n_bullets:]:
                b.no_slow = True
        # 远程塔在 pick_target 返回空时会提前 return、不扣冷却，所以这里不用额外判空
        if t.gap_time < before:
            sfx.play(sfx.sfx_of_tower(t))

    # ---------- ⑤ 子弹飞行 ----------
    for b in g.bullets:
        target = nearest(g.enemies, b.x, b.y)
        if target is not None:
            b.shoot(target, dt, g.enemies)   # 各种子弹参数一致，一句搞定
        b.update(dt)                         # 只管寿命，飞行在 shoot 里做
    # 【v3.15】取走子弹这一帧产生的电弧/风刃特效（只取一次，避免重复画）
    if entities.FX_QUEUE:
        now = pygame.time.get_ticks()
        # 每个特效末尾附一个 born 时间戳，draw_vfx 按年龄淡出
        g.vfx.extend([f + (now,) for f in entities.FX_QUEUE if f[0] in ("chain", "wind")])
        entities.FX_QUEUE.clear()
    _burn_step(g, dt)                        # 【v3.14】火塔灼烧每帧扣血

    # ---------- ⑥ 结算：清尸体 + 发赏金 + 漏怪扣命 ----------
    # 【v3.9】分裂要在 clean_up 之前：母体还躺在名单里（hp<=0 但还没被删），
    #   才能读到它的坐标和目标点，把子怪生成在正确的路段上。
    _split_step(g, dt)
    # 【v3.9】分裂子怪的赏金回收：先算好这一帧有多少只"不给钱"的怪要死，
    #   等 clean_up 统一发完钱再一次性扣回。写在 clean_up 后面是因为钱在那一刻才加上去。
    refund = sum(settings.kill_money for e in g.enemies
                 if e.hp <= 0 and getattr(e, "no_bounty", False))
    # 顺序讲究：放在子弹之后，被打死的怪这一帧还在列表里，clean_up 才能发赏金。
    g.money, g.life = logic.clean_up(g.enemies, g.bullets, g.money, g.life)
    g.money -= refund
    # 返回值顺序是 (钱, 命)，接反了不报错、只会账目错乱。

    # ---------- ⑦ 胜负 ----------
    if logic.gameover(g.life):           # 输优先判
        g.state = "lose"
    elif (logic.wavenumber >= len(settings.waves)
          and not g.ls and not g.enemies):
        # 【为什么不能直接调 logic.win(ls, enemies)】
        #   我加了波次间隔，两波之间会短暂出现"队列空 + 场上空"，
        #   直接用 win() 会在第 1 波打完的瞬间就判定通关。
        #   所以必须再加一个"所有波都放完了"的前提。
        g.state = "win"


# ============================================================
# 五、绘制
# ============================================================

# ============================================================
# 四、背景与静态元素（v3.6 新增，只在启动时算一次）
# ============================================================
# 【为什么单独预生成】这些是"永远不变"的东西：背景光晕、路面虚线、塔的投影。
#   每帧重新画一遍同心圆 / 重算几百个虚线点，纯属浪费 CPU。
#   启动时做好存成 Surface，游戏里只 blit 一次，帧率不受影响。

_BG = None          # 背景光晕
_DASHES = None      # 路面中心虚线（线段列表）
_SHADOW = None      # 塔的投影
_AURA = None        # 恶魔领域：一张预生成的半透明紫圆，每帧只 blit
_BOSS_GLOW = None   # 恶魔身上的邪能光晕


def _lerp(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


def make_background():
    """深色底 + 中心一团极淡的暖光。

    【为什么要加】原来整屏纯色，1280×720 一片平，塔和怪像贴纸浮在上面。
      加一层几乎看不出来的光晕，画面立刻有"纵深"，成本只有一次启动计算。
    """
    w, h = settings.SCREEN_W, settings.SCREEN_H
    surf = pygame.Surface((w, h))
    surf.fill(settings.COLOR_BG)
    glow = (46, 48, 62)          # 中心色：比底色亮一点点，不能太明显
    steps = 46
    for i in range(steps):
        t = i / steps
        r = int(760 * (1 - t))
        col = _lerp(glow, settings.COLOR_BG, t)
        # 椭圆而不是正圆：屏幕是宽的，横向拉长 1.5 倍才自然
        pygame.draw.ellipse(surf, col, (w // 2 - int(r * 1.5), h // 2 - r,
                                        int(r * 3.0), r * 2))
    return surf


def make_dashes():
    """沿路径算一串短线段，用来画路中间的虚线。

    【为什么走虚线】实心粗线看起来像"一条灰带子"；中间加一条虚线，
      立刻读得出"这是一条路、往这个方向走"，而且不用画箭头。
    """
    pts = [to_screen(p[0], p[1]) for p in settings.Waypoints]
    dash, gap = 14, 20
    out = []
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        seg = math.hypot(x2 - x1, y2 - y1)
        d = 0.0
        while d < seg:
            a, b = d / seg, min(1.0, (d + dash) / seg)
            out.append(((x1 + (x2 - x1) * a, y1 + (y2 - y1) * a),
                        (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b)))
            d += dash + gap
    return out


def make_shadow():
    """塔脚下一块半透明的椭圆影子。

    【为什么用预生成的 Surface】pygame.draw 画不出半透明形状，
      要么用 SRCALPHA 的 Surface。每次现建一个 Surface 会拖帧，
      所以做一张 44×16 的图，所有塔共用，每帧只是 blit。
    """
    s = pygame.Surface((44, 18), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (0, 0, 0, 90), (0, 0, 44, 18))
    return s


def make_aura():
    """恶魔领域那层紫色圆幕。

    【为什么预生成】pygame.draw 画不出半透明色块，必须用 SRCALPHA 的 Surface。
      每帧现建一张 300×300 的 Surface 等于每帧多做一次三万个像素的填充，
      BOSS 活着的时候要一直画 —— 所以启动时算一次，之后只是 blit。

    【为什么一层层画同心圆】这就是最便宜的径向渐变：半径越小的圆 alpha 越大，
      叠出来中心浓、边缘淡，像一圈扩散的邪能，而不是一个生硬的紫色盘子。
    """
    r = int(settings.BOSS_SKILL_R * settings.SCALE)
    s = pygame.Surface((r * 2 + 1, r * 2 + 1), pygame.SRCALPHA)
    for i in range(r, 2, -3):
        a = int(9 + 44 * (1 - i / r))          # 内圈浓、外圈淡
        pygame.draw.circle(s, (150, 80, 220, a), (r, r), i)
    return s


def make_boss_glow():
    """恶魔脚下的光晕：领域开启时它自己会亮起来，提醒"这是我放的技能"。"""
    r = 52
    s = pygame.Surface((r * 2 + 1, r * 2 + 1), pygame.SRCALPHA)
    for i in range(r, 2, -3):
        a = int(7 + 40 * (1 - i / r))
        pygame.draw.circle(s, (175, 95, 255, a), (r, r), i)
    return s


def init_visuals():
    global _BG, _DASHES, _SHADOW, _AURA, _BOSS_GLOW
    _BG = make_background()
    _DASHES = make_dashes()
    _SHADOW = make_shadow()
    _AURA = make_aura()
    _BOSS_GLOW = make_boss_glow()


def draw_path(screen):
    """画那条路：外描边 → 路面 → 中心虚线，三层叠出"铺装感"。"""
    pts = [to_screen(p[0], p[1]) for p in settings.Waypoints]
    pygame.draw.lines(screen, (38, 42, 54), False, pts, 32)        # 外描边（更暗）
    pygame.draw.lines(screen, settings.COLOR_PATH, False, pts, 26)  # 路面
    if _DASHES:
        for a, b in _DASHES:
            pygame.draw.line(screen, (78, 84, 104), a, b, 2)        # 中心虚线


def draw_boss_aura(screen, g):
    """BOSS 脚下的邪能领域，画在路面上、塔和怪的下层。

    【为什么分成三段画】玩家必须能一眼分清"还没开始 / 马上开始 / 正在生效"：
      warn → 一圈细线由暗变亮、由外向内收缩（倒计时感）
      on   → 一层紫幕 + 亮边（已经生效）
      这跟技能本身的强度无关，纯粹是"让玩家能做出反应"。
    """
    for e in g.enemies:
        if not getattr(e, "is_boss", False):
            continue
        cx, cy = to_screen(e.x, e.y)
        r = int(e.skill_r * settings.SCALE)

        if e.skill_phase == "on":
            if _AURA is not None:
                screen.blit(_AURA, (cx - r, cy - r))
            pygame.draw.circle(screen, (198, 118, 255), (cx, cy), r, 2)
            pygame.draw.circle(screen, (110, 54, 170), (cx, cy), r + 3, 1)
            # 【v3.15 火圈加强】两层火：外圈 14 簇大火焰（尖形火苗）+ 内圈 28 个小火点。
            #   用户说"火元素再加多一点"，所以从原来单层 16 个加到两层共 42 个，
            #   并且大火焰画成向上蹿的三角尖，比圆点更像火。
            t_ms = pygame.time.get_ticks()
            # 内层小火点：贴着圈边密密麻麻一圈
            for i in range(28):
                a = 2 * math.pi * i / 28 + t_ms / 1100.0
                flick = 3 + 2 * math.sin(t_ms / 110.0 + i * 1.3)
                fx = cx + math.cos(a) * (r - 9)
                fy = cy + math.sin(a) * (r - 9)
                col = (255, 170, 70) if i % 3 else (255, 96, 36)
                pygame.draw.circle(screen, col, (int(fx), int(fy)), max(2, int(flick)))
            # 外层大火焰：14 簇向上蹿的三角尖
            for i in range(14):
                a = 2 * math.pi * i / 14 + t_ms / 1400.0
                fx = cx + math.cos(a) * (r - 3)
                fy = cy + math.sin(a) * (r - 3)
                h = 9 + 6 * math.sin(t_ms / 120.0 + i * 1.9)
                # 火苗尖朝上（不跟着角度转，火总是向上烧）
                pygame.draw.polygon(screen, (255, 120, 40), [
                    (int(fx - 4), int(fy + 3)), (int(fx + 4), int(fy + 3)),
                    (int(fx), int(fy - h))])
                pygame.draw.polygon(screen, (255, 214, 110), [
                    (int(fx - 2), int(fy + 2)), (int(fx + 2), int(fy + 2)),
                    (int(fx), int(fy - h * 0.6))])
        elif e.skill_phase == "warn":
            # k 从 0 走到 1：表示"还剩多少时间就要生效"
            k = 1.0 - max(0.0, e.skill_t) / settings.BOSS_SKILL_WARN
            col = _lerp((92, 58, 126), (214, 146, 255), k * k)
            pygame.draw.circle(screen, col, (cx, cy), r, 1)
            inner = int(r * (1.0 - 0.45 * k))   # 细圈往里收 = 倒计时
            pygame.draw.circle(screen, col, (cx, cy), max(4, inner), 1)


def hover_slot():
    """鼠标现在悬在哪个塔位上；不在任何一个上面返回 None。

    注意：这里用的是 mouse.get_pos()（实时鼠标位置），
    建塔用的是 event.pos（点击那一刻的位置）。两者用途不同，别混。
    """
    mx, my = pygame.mouse.get_pos()
    mx /= settings.SCALE
    my /= settings.SCALE
    for i, (sx, sy) in enumerate(settings.build_slots):
        if math.hypot(mx - sx, my - sy) <= settings.r_s:
            return i
    return None


def draw_slots(screen, g, hover):
    """画所有塔位圈 + 建造预览（v3.9 起是 12 个）。"""
    for i, (sx, sy) in enumerate(settings.build_slots):
        cx, cy = to_screen(sx, sy)
        r = int(settings.r_s * settings.SCALE)     # 圈也要乘 SCALE，否则圈比判定范围大一圈
        occupied = logic.shifou_zhanyong(i, g.jztowers, g.yctowers)

        if occupied:
            # 【v3.4】塔本身已经有形状和等级条了，这个"已占用"圈只要暗示位子被占住，
            #   原来用亮绿太抢眼，和塔的颜色糊成一片，现在压暗一档让位给塔本体。
            color = (64, 96, 64)
            pygame.draw.circle(screen, color, (cx, cy), r, 1)
        elif i == hover and logic.build_type:
            # 选了塔种 + 鼠标悬停 + 位子空 → 实心预览
            # 【v3.1】钱不够时预览变红，不然玩家点了才知道买不起
            price = settings.jzsc if logic.build_type == "jinzhan" else settings.ycsc
            if g.money >= price:
                pygame.draw.circle(screen, (60, 110, 65), (cx, cy), r)
                pygame.draw.circle(screen, (150, 230, 130), (cx, cy), r, 2)
            else:
                pygame.draw.circle(screen, (110, 58, 58), (cx, cy), r)
                pygame.draw.circle(screen, (235, 120, 110), (cx, cy), r, 2)
        else:
            pygame.draw.circle(screen, (95, 100, 120), (cx, cy), r, 2)   # 灰：空位


def draw_range(screen, g):
    """选中/升级的那座塔，画一圈它的射程 + 一个白色选中环。

    【为什么只画一座】8 个圈全画出来画面会糊成一团。
      只在"当前选中"时显示，玩家点一下就知道了。

    【v3.1】原来的圈是 1 像素黄色，在深色背景＋灰路上几乎看不见，
      玩家点了塔之后没有任何"我选中了它"的感受，也就想不到去按 U。
      现在改成外深内亮两圈，另加一个白色选中环，一眼能认出来。
    """
    t = selected_tower(g)
    if t is None:
        return
    cx, cy = to_screen(t.x, t.y)
    radius = int(t.attack_r * settings.SCALE)
    pygame.draw.circle(screen, (120, 110, 70), (cx, cy), radius, 3)
    pygame.draw.circle(screen, (255, 235, 160), (cx, cy), radius, 1)
    pygame.draw.circle(screen, (250, 250, 250), (cx, cy), 25, 2)   # 选中环（塔变大后跟着放宽）


def draw_tower_info(screen, g, small):
    """选中一座塔时，在它旁边列出"下一步能做什么、要多少钱"。

    【为什么必须做这个面板】
      上一版的全部问题可以归成一句：玩家不知道"这里能按 U"。
      塔本身只是个圆圈 + 一个等级数字，看不出可升级、也看不出价格。
      所以选中塔之后，直接把三个后续动作和价格摊在它旁边，
      钱够的写绿、钱不够的写红 —— 不用试错就知道该攒多少。
    """
    t = selected_tower(g)
    if t is None:
        return
    cx, cy = to_screen(t.x, t.y)

    lines = []
    # 【v3.15】炮塔(level3)要显示"U 升级火塔"，不能再归到"已进化"里
    is_paota = isinstance(t, entities.tower_yuancheng) and t.level == 3
    if t.level >= 3 and not is_paota:
        name = {4: "冰塔 或 风塔", 5: "火塔"}.get(t.level, "进化塔")
        lines.append((name, (215, 220, 240)))
        lines.append(("已进化", (150, 155, 175)))
    else:
        lines.append((f"{t.level + 1} 级塔", (215, 220, 240)))
        if is_paota:
            lines.append((f"U  升级火塔 {settings.huota}",
                          C_OK if g.money >= settings.huota else C_WARN))
        else:
            price = upgrade_price(t)
            if price is None:
                lines.append(("U  已满级", (150, 155, 175)))
            else:
                lines.append((f"U  升级 {price}", C_OK if g.money >= price else C_WARN))

        # 【v3.14】列出当前塔能走的所有进化路线（按塔类型和等级筛）
        evolve_lines = []
        if isinstance(t, entities.tower_yuancheng):
            if t.level == 2:
                evolve_lines = [("3  炮塔", settings.paota), ("4  冰塔", settings.bingta)]
            elif t.level == 3:
                evolve_lines = [("5  火塔", settings.huota)]     # 炮塔 → 火塔
            elif t.level in (4, 5):
                evolve_lines = [("已进化", None)]
            else:
                evolve_lines = [("进化需满级", None)]
        else:  # 近战塔
            if t.level == 2:
                evolve_lines = [("6  雷塔", settings.leita), ("7  风塔", settings.fengta)]
            elif t.level in (3, 4):
                evolve_lines = [("已进化", None)]
            else:
                evolve_lines = [("进化需满级", None)]
        for text, cost in evolve_lines:
            if cost is None:
                lines.append((text, (140, 145, 165)))
            else:
                lines.append((f"{text} {cost}", C_OK if g.money >= cost else C_WARN))

    pad = 7
    w = max(small.size(s)[0] for s, _ in lines) + pad * 2
    h = len(lines) * 21 + pad * 2
    # 默认放在塔的右边；贴边了就翻到左边；再不行就夹在屏幕内
    bx = cx + 34
    if bx + w > settings.SCREEN_W - 8:
        bx = cx - 34 - w
    bx = max(8, bx)
    by = max(8, min(cy - h // 2, settings.SCREEN_H - h - 78))
    # 别压住左上角那个金币/生命/波次面板——0 号塔位就在它旁边
    if bx < 355 and by < 50:
        by = 50

    box = pygame.Surface((w, h), pygame.SRCALPHA)
    box.fill((16, 18, 24, 225))
    screen.blit(box, (bx, by))
    pygame.draw.rect(screen, (110, 115, 140), (bx, by, w, h), 1)

    yy = by + pad
    for text, color in lines:
        screen.blit(small.render(text, True, color), (bx + pad, yy))
        yy += 21


def draw_floaters(screen, g, big):
    """画塔顶上那些"Lv.2 ↑"之类的飘字。

    【为什么用 big 字体】这是全屏最重要的反馈，用 14 号小字等于白做。
      配描影（text_shadow）保证压在塔、怪、路面上都看得清。
    """
    for x, y, text, color, life in g.floaters:
        sx, sy = to_screen(x, y)
        alpha = int(255 * min(1.0, life / 0.5))     # 最后 0.5 秒淡出
        img = big.render(text, True, color)
        img.set_alpha(max(0, min(255, alpha)))
        sh = big.render(text, True, (10, 10, 12))
        sh.set_alpha(max(0, min(255, alpha)))
        px = sx - img.get_width() // 2
        py = sy - img.get_height()
        screen.blit(sh, (px + 2, py + 2))
        screen.blit(img, (px, py))


def _poly_points(cx, cy, r, n, rot=0.0):
    """正 n 边形的顶点列表。rot 是起始角度（弧度），用来转方向。

    【为什么要这个函数】菱形=转 45° 的正方形，六边形=6 个等分点。
      与其写死一堆坐标，不如算出来：n=4、rot=π/4 就是菱形，
      以后想做八角塔就是 n=8，改一个数字的事。
    """
    pts = []
    for i in range(n):
        a = rot + 2 * math.pi * i / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _aim_angle(g, t):
    """这座塔朝向最近一只怪的连线角度（弧度）。场上没怪就朝右（0）。

    【为什么塔要有朝向】一画面全是圈的时候，塔像地毯上的图钉，死的。
      炮管朝怪物转过去，玩家立刻能感到"这东西在瞄"。
    """
    best = None
    ang = 0.0
    for e in g.enemies:
        d = math.hypot(e.x - t.x, e.y - t.y)
        if best is None or d < best:
            best = d
            ang = math.atan2(e.y - t.y, e.x - t.x)   # 屏幕坐标 y 向下，atan2 正好对
    return ang


def _level_bar(screen, cx, cy, level, color):
    """塔顶三条小格子：亮几条就是几级。

    【为什么不再在圆圈里写数字】
      塔身加形状和装饰之后，14 号字挤在中间会糊成一团，
      而且玩家读数字比看"亮了几格"慢。三格条不占地方，扫一眼就知道。
    """
    on = min(level + 1, 3)          # level 从 0 起；进化后（3/4）三条全亮
    w, h, gap = 9, 4, 3
    x0 = cx - (3 * w + 2 * gap) // 2
    y0 = cy - 34
    # 先垫一条深色槽，不然未升级的暗格子会在深色背景里彻底消失
    pygame.draw.rect(screen, (30, 32, 42), (x0 - 2, y0 - 2, 3 * w + 2 * gap + 4, h + 4))
    for i in range(3):
        col = color if i < on else (58, 62, 74)
        pygame.draw.rect(screen, col, (x0 + i * (w + gap), y0, w, h))


def _draw_swallowed(screen, t, cx, cy, tiny):
    """塔被吞掉时的替代画面：一个转动的暗绿漩涡 + 剩余秒数。

    【为什么还要画个圈】如果什么都不画，那块地就空出来了，玩家会以为
      "塔被摧毁了"，接下来会去别的位置重新建一座 —— 而 8 秒后真塔回来了，
      两座塔叠在一起，逻辑上会打架（位置判定靠坐标）。
      画漩涡等于说"这座塔还在这儿，只是暂时用不了"。
    """
    t_ms = pygame.time.get_ticks()
    pygame.draw.circle(screen, (44, 56, 34), (cx, cy), 20)
    pygame.draw.circle(screen, (92, 136, 66), (cx, cy), 20, 2)

    # 三段转动的弧 = 被"消化"的动感
    a0 = (t_ms / 190.0) % (math.pi * 2)
    for k in range(3):
        a = a0 + k * 2.0944
        pygame.draw.arc(screen, (156, 214, 112),
                        (cx - 15, cy - 15, 30, 30), a, a + 0.95, 2)

    secs = max(1, int(math.ceil(t.devour_t)))
    txt = tiny.render(str(secs), True, (214, 244, 180))
    screen.blit(txt, (cx - txt.get_width() // 2, cy - txt.get_height() // 2))


def draw_towers(screen, g, tiny):
    """画塔。**形状分兵种、层数分等级**，最后还有顶部三格等级条。

    【v3.4 为什么整个重写】原来所有塔都是同一个圆，只在颜色和圈里那个
      数字上区分。玩家建完升完，看到的就是"一个圆变成另一个圆"，
      完全感受不到"我花钱变强了"。现在：

        近战塔   圆形，金色      1级素圆 → 2级内环 → 3级外圈八根刺
        远程塔   菱形，蓝色      1级素菱形 → 2级双层菱形 → 3级四角伸出弩臂
        炮塔     六边形，橙色    外圈转 30° 的双六边形 + 一根朝怪物的粗炮管
        冰塔     雪花，冰蓝      六条带枝的冰棱 + 两层寒气环

      升级是"加东西"，进化是"换形状"，两者都不会和别的状态混淆。
    """
    for t in g.jztowers + g.yctowers:              # 两个列表拼一起，一次遍历
        cx, cy = to_screen(t.x, t.y)
        lv = t.level                               # 0/1/2 = 1~3 级；3 = 炮塔；4 = 冰塔

        # 【v3.9】被噬塔者吞掉：塔身整个不画，改画一个"消化中"的黑洞 + 倒计时。
        #   为什么必须整座消失：如果只是变灰，玩家会以为"这座塔坏了"，
        #   而不是"它被怪物吞下去了"。消失 + 倒计时才有"会回来"的预期。
        if getattr(t, "devour_t", 0) > 0:
            _draw_swallowed(screen, t, cx, cy, tiny)
            continue

        # 先垫影子：塔身是扁的几何图形，没有影子会像贴纸贴在路面上
        if _SHADOW:
            screen.blit(_SHADOW, (cx - 22, cy + 8))

        t_ms = pygame.time.get_ticks()
        if isinstance(t, entities.tower_yuancheng):
            if lv == 3:
                _draw_paota(screen, g, t, cx, cy)
            elif lv == 4:
                _draw_bingta(screen, cx, cy)
            elif lv == 5:                          # v3.14 火塔
                _draw_huota(screen, g, t, cx, cy)
            else:
                _draw_yuancheng(screen, cx, cy, lv)
        else:
            if lv == 3:                            # v3.14 雷塔
                _draw_leita(screen, cx, cy, t_ms)
            elif lv == 4:                          # v3.14 风塔
                _draw_fengta(screen, cx, cy, t_ms)
            else:
                _draw_jinzhan(screen, cx, cy, lv)

        # 【v3.9】预警：1.5 秒内塔就会被吞，画一圈闪烁的红环 + 四个角上的准星。
        #   这段时间是玩家唯一的反击窗口，视觉上必须比任何东西都刺眼。
        if getattr(t, "devour_warn", 0) > 0:
            k = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 80.0)
            red = (int(190 + 65 * k), 70, 60)
            pygame.draw.circle(screen, red, (cx, cy), 25, 2)
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                x1, y1 = cx + sx * 22, cy + sy * 22
                x2, y2 = cx + sx * 30, cy + sy * 22
                x3, y3 = cx + sx * 22, cy + sy * 30
                pygame.draw.line(screen, red, (x1, y1), (x2, y2), 2)
                pygame.draw.line(screen, red, (x1, y1), (x3, y3), 2)

        # 【v3.7】被邪能领域压制的塔：脚下一圈转动的紫色电弧。
        #   为什么一定要画：技能让塔变慢 55%，但"变慢"本身在屏幕上没有形状，
        #   玩家只会觉得"这塔怎么不打了"。电弧是把这个状态做成一眼可见的东西。
        if _boss_rate_mult(t, g) < 1.0:
            t_ms = pygame.time.get_ticks()
            a0 = (t_ms / 260.0) % (math.pi * 2)
            for k in range(3):
                a = a0 + k * 2.0944
                p1 = (cx + math.cos(a) * 19, cy + math.sin(a) * 19)
                p2 = (cx + math.cos(a + 0.55) * 28, cy + math.sin(a + 0.55) * 28)
                pygame.draw.line(screen, (206, 136, 255), p1, p2, 3)


def _draw_jinzhan(screen, cx, cy, lv):
    """近战塔：实心圆，越升级越大、装饰越多。

    【尺寸怎么定】R 从 13 长到 16，肉眼能看出来"它变粗了"，
      但不至于大到压住旁边的塔位圈（半径 27 屏幕像素）。
    """
    gold = (232, 186, 90)
    edge = (28, 24, 18)
    R = 13 + lv * 1.6

    # 底座：升级后才出现，给"厚重感"
    if lv >= 1:
        pygame.draw.circle(screen, (168, 134, 62), (cx, cy), int(R + 4), 2)
    pygame.draw.circle(screen, gold, (cx, cy), int(R))
    pygame.draw.circle(screen, edge, (cx, cy), int(R), 2)

    if lv >= 1:                      # 2 级：内圈一道环
        pygame.draw.circle(screen, (150, 112, 46), (cx, cy), int(R - 4), 2)
    if lv >= 2:                      # 3 级：外圈八根刺
        for i in range(8):
            a = 2 * math.pi * i / 8
            x1 = cx + (R + 1) * math.cos(a)
            y1 = cy + (R + 1) * math.sin(a)
            x2 = cx + (R + 6) * math.cos(a)
            y2 = cy + (R + 6) * math.sin(a)
            pygame.draw.line(screen, (250, 214, 130), (x1, y1), (x2, y2), 2)

    _level_bar(screen, cx, cy, lv, (250, 214, 130))


def _draw_yuancheng(screen, cx, cy, lv):
    """远程塔：菱形。升级 = 多一层轮廓 + 四角伸出弩臂。"""
    blue = (110, 170, 240)
    edge = (22, 28, 40)
    R = 15 + lv * 1.5
    body = _poly_points(cx, cy, R, 4, math.pi / 4)      # 4 边 + 转 45° = 菱形

    if lv >= 1:                      # 2 级：外面再套一层菱形
        outer = _poly_points(cx, cy, R + 5, 4, math.pi / 4)
        pygame.draw.polygon(screen, (135, 190, 255), outer, 2)

    pygame.draw.polygon(screen, blue, body)
    pygame.draw.polygon(screen, edge, body, 2)

    if lv >= 2:                      # 3 级：四个角往外伸一小截，像弩臂
        for i in range(4):
            a = math.pi / 4 + 2 * math.pi * i / 4
            x1 = cx + (R + 2) * math.cos(a)
            y1 = cy + (R + 2) * math.sin(a)
            x2 = cx + (R + 8) * math.cos(a)
            y2 = cy + (R + 8) * math.sin(a)
            pygame.draw.line(screen, (170, 215, 255), (x1, y1), (x2, y2), 2)

    pygame.draw.circle(screen, (230, 244, 255), (cx, cy), 3)   # 中心炮口
    _level_bar(screen, cx, cy, lv, (170, 215, 255))


def _draw_paota(screen, g, t, cx, cy):
    """炮塔：六边形 + 双层外框 + 一根朝向最近怪物的粗炮管。"""
    orange = (245, 130, 60)
    edge = (40, 20, 12)
    R = 18

    # 炮管画在塔身之前，这样根部会被塔身盖住，看不出接缝
    # 【长度为什么给到 R+16】短炮管会被六边形本身吃掉，玩家看不出"它在瞄谁"
    ang = _aim_angle(g, t)
    bx = cx + R * 0.7 * math.cos(ang)
    by = cy + R * 0.7 * math.sin(ang)
    ex = cx + (R + 16) * math.cos(ang)
    ey = cy + (R + 16) * math.sin(ang)
    pygame.draw.line(screen, (90, 48, 22), (bx, by), (ex, ey), 10)
    pygame.draw.line(screen, (255, 190, 120), (bx, by), (ex, ey), 5)
    pygame.draw.circle(screen, (255, 236, 190), (int(ex), int(ey)), 3)   # 炮口亮点

    body = _poly_points(cx, cy, R, 6, 0)
    pygame.draw.polygon(screen, orange, body)
    pygame.draw.polygon(screen, edge, body, 2)
    # 外面再套一个转 30° 的六边形，形成"齿轮"感，和远程塔一眼分开
    ring = _poly_points(cx, cy, R + 4, 6, math.pi / 6)
    pygame.draw.polygon(screen, (255, 178, 108), ring, 2)

    pygame.draw.circle(screen, (255, 236, 190), (cx, cy), 5)    # 弹药口
    _level_bar(screen, cx, cy, 3, (255, 178, 108))


def _draw_bingta(screen, cx, cy):
    """冰塔：雪花。六条冰棱带分枝，外面两圈寒气。

    【为什么用雪花不用圆】冰塔是全游戏最贵的东西（350 金币 + 前置升级），
      它必须是"一眼就知道这是大招"的形状。圆和菱形都已经被占了，雪花最合适。
    """
    ice = (110, 205, 255)
    deep = (40, 110, 170)
    R = 19

    # 两层寒气环：越外越暗，做出"冷气扩散"的感觉
    pygame.draw.circle(screen, (60, 110, 160), (cx, cy), R + 6, 1)
    pygame.draw.circle(screen, (80, 150, 205), (cx, cy), R + 2, 1)

    for i in range(6):                       # 六条主棱
        a = 2 * math.pi * i / 6
        x2 = cx + R * math.cos(a)
        y2 = cy + R * math.sin(a)
        pygame.draw.line(screen, deep, (cx, cy), (x2, y2), 3)
        pygame.draw.line(screen, ice, (cx, cy), (x2, y2), 1)

        # 每条棱在 2/3 处左右分出两根小枝，雪花才不像是米字
        for side in (-1, 1):
            ba = a + side * math.pi / 3
            sx = cx + R * 0.62 * math.cos(a)
            sy = cy + R * 0.62 * math.sin(a)
            tx = sx + R * 0.34 * math.cos(ba)
            ty = sy + R * 0.34 * math.sin(ba)
            pygame.draw.line(screen, ice, (sx, sy), (tx, ty), 2)

    pygame.draw.circle(screen, (225, 245, 255), (cx, cy), 5)
    pygame.draw.circle(screen, deep, (cx, cy), 5, 1)
    _level_bar(screen, cx, cy, 3, (170, 225, 255))


def _draw_huota(screen, g, t, cx, cy):
    """火塔（v3.14）：炮塔的火系进化。深红六边形 + 跳动的火焰 + 朝怪的火炮口。"""
    t_ms = pygame.time.get_ticks()
    R = 19
    ang = _aim_angle(g, t)
    # 火炮口
    ex = cx + (R + 14) * math.cos(ang)
    ey = cy + (R + 14) * math.sin(ang)
    pygame.draw.line(screen, (120, 30, 16), (cx, cy), (ex, ey), 10)
    pygame.draw.line(screen, (255, 140, 60), (cx, cy), (ex, ey), 5)
    pygame.draw.circle(screen, (255, 220, 130), (int(ex), int(ey)), 4)
    # 塔身：深红六边形
    body = _poly_points(cx, cy, R, 6, 0)
    pygame.draw.polygon(screen, (170, 48, 32), body)
    pygame.draw.polygon(screen, (70, 18, 12), body, 2)
    # 跳动的三簇火苗（装饰）
    for i in range(3):
        a = 2 * math.pi * i / 3 + t_ms / 700.0
        h = 7 + 4 * math.sin(t_ms / 110.0 + i * 2)
        fx = cx + (R + 3) * math.cos(a)
        fy = cy + (R + 3) * math.sin(a)
        pygame.draw.circle(screen, (255, 160, 50), (int(fx), int(fy)), max(2, int(h / 2)))
        pygame.draw.circle(screen, (255, 226, 120), (int(fx), int(fy - 2)), 2)
    _level_bar(screen, cx, cy, 3, (255, 140, 60))


def _draw_leita(screen, cx, cy, t_ms):
    """雷塔（v3.14）：近战进化。青紫菱形 + 四角电弧，中心一颗亮点。"""
    R = 17
    body = _poly_points(cx, cy, R, 4, math.pi / 4)
    pygame.draw.polygon(screen, (92, 120, 210), body)
    pygame.draw.polygon(screen, (26, 30, 70), body, 2)
    # 四角跳动的电弧
    for i in range(4):
        a = math.pi / 4 + 2 * math.pi * i / 4
        flick = 6 + 4 * math.sin(t_ms / 90.0 + i * 1.9)
        x1 = cx + (R - 2) * math.cos(a)
        y1 = cy + (R - 2) * math.sin(a)
        x2 = cx + (R + flick) * math.cos(a + 0.15)
        y2 = cy + (R + flick) * math.sin(a + 0.15)
        pygame.draw.line(screen, (170, 210, 255), (x1, y1), (x2, y2), 2)
    pygame.draw.circle(screen, (220, 240, 255), (cx, cy), 4)
    _level_bar(screen, cx, cy, 3, (170, 210, 255))


def _draw_fengta(screen, cx, cy, t_ms):
    """风塔（v3.14）：近战进化。青绿三角 + 三道旋涡风刃。"""
    R = 17
    body = _poly_points(cx, cy, R, 3, -math.pi / 2)
    pygame.draw.polygon(screen, (96, 200, 172), body)
    pygame.draw.polygon(screen, (26, 72, 60), body, 2)
    # 三道旋转的风刃弧线
    for i in range(3):
        a = t_ms / 420.0 + 2 * math.pi * i / 3
        sx = cx + (R + 4) * math.cos(a)
        sy = cy + (R + 4) * math.sin(a)
        pygame.draw.arc(screen, (200, 255, 232),
                        (sx - 5, sy - 5, 10, 10), 0, math.pi * 1.4, 2)
    pygame.draw.circle(screen, (230, 255, 244), (cx, cy), 4)
    _level_bar(screen, cx, cy, 3, (150, 235, 205))


def _draw_priest(screen, e, cx, cy, t_ms):
    """血祭司：白袍 + 头顶光环 + 法杖。

    【为什么是"人形"】三种精英必须在一眼之内分得开，最快的办法是给它们
      完全不同的轮廓：祭司是竖着的人形，噬塔者是横着的嘴，分裂体是圆球。
      圆形、椭圆、三角三种基本形，比"三种不同的红"可靠得多。
    """
    bob = math.sin(t_ms / 320.0) * 1.5
    cy += bob
    cx = int(cx)
    cy = int(cy)

    # 光环（在头顶，先画，被兜帽压住一部分才像"套在头上"）
    halo_y = cy - 23
    pygame.draw.ellipse(screen, (255, 232, 150), (cx - 13, halo_y - 5, 26, 9), 2)
    pygame.draw.ellipse(screen, (200, 170, 90), (cx - 13, halo_y - 5, 26, 9), 1)

    # 法杖：右侧一根竖线 + 顶端青绿宝珠
    pygame.draw.line(screen, (120, 96, 70), (cx + 15, cy - 14), (cx + 15, cy + 17), 3)
    pygame.draw.circle(screen, (140, 240, 210), (cx + 15, cy - 16), 4)
    pygame.draw.circle(screen, (255, 255, 255), (cx + 14, cy - 17), 2)

    # 袍子：上窄下宽的梯形，比圆更好认
    robe = [(cx - 9, cy - 9), (cx + 9, cy - 9), (cx + 15, cy + 18), (cx - 15, cy + 18)]
    pygame.draw.polygon(screen, (236, 238, 232), robe)
    pygame.draw.polygon(screen, (96, 108, 112), robe, 2)
    # 袍摆一道青边：白袍在浅色路面上容易糊成一块，这条线是它的轮廓
    pygame.draw.line(screen, (120, 210, 190), (cx - 14, cy + 17), (cx + 14, cy + 17), 2)

    # 兜帽
    hood = [(cx - 10, cy - 9), (cx, cy - 22), (cx + 10, cy - 9)]
    pygame.draw.polygon(screen, (250, 250, 246), hood)
    pygame.draw.polygon(screen, (96, 108, 112), hood, 2)
    # 兜帽里两点发光的眼
    for sgn in (-1, 1):
        pygame.draw.circle(screen, (120, 240, 200), (cx + sgn * 3, cy - 10), 2)

    # 施法瞬间：一圈青白脉冲，从身上往外扩
    if e.pulse_t > 0:
        k = 1.0 - e.pulse_t / 0.7
        r = int(settings.PRIEST_R * settings.SCALE * (0.25 + 0.75 * k))
        pygame.draw.circle(screen, (150, 245, 210), (cx, cy), r, max(1, int(3 * (1 - k))))


def _draw_devourer(screen, e, cx, cy, t_ms):
    """噬塔者：暗绿的横长身子 + 一张占半个身子的大嘴 + 触须。"""
    cx, cy = int(cx), int(cy)
    wob = math.sin(t_ms / 210.0) * 2.0
    body = (94, 146, 74)
    dark = (34, 52, 30)

    # 触须：三根，末端上下摆动，静止的怪像贴纸
    for i, (sx, sy, ax, ay) in enumerate([(-17, 2, -32, -8), (-13, 12, -27, 19), (17, 2, 32, -8)]):
        pygame.draw.line(screen, (70, 110, 58),
                         (cx + sx, cy + sy),
                         (cx + ax, cy + ay + math.sin(t_ms / 190.0 + i) * 3), 3)

    # 身子：横向椭圆，和祭司的竖人形、分裂体的圆球都不同
    pygame.draw.ellipse(screen, body, (cx - 20, cy - 12, 40, 26))
    pygame.draw.ellipse(screen, dark, (cx - 20, cy - 12, 40, 26), 2)

    # 大嘴：下半部一个黑色半圆 + 上下各 3 颗牙
    pygame.draw.ellipse(screen, (28, 16, 14), (cx - 14, cy + wob * 0.3, 28, 13))
    for i in range(3):
        tx = cx - 10 + i * 9
        pygame.draw.polygon(screen, (238, 236, 224),
                            [(tx, cy + 3), (tx + 7, cy + 3), (tx + 3.5, cy + 9)])
        pygame.draw.polygon(screen, (206, 204, 190),
                            [(tx + 2, cy + 13), (tx + 7, cy + 13), (tx + 4, cy + 9)])

    # 独眼：一只竖瞳，比两只眼睛更像"怪物"
    pygame.draw.circle(screen, (250, 226, 130), (cx, cy - 6), 6)
    pygame.draw.circle(screen, (30, 20, 10), (cx, cy - 6), 2)

    # 盯住塔时：一条暗绿锁链连到那座塔，玩家立刻知道"它在吃哪一座"
    # 【只画预警期】锁链一旦延长到"吞完之后"就会横穿半个屏幕（噬塔者已经走远了），
    #   看起来像一条和塔无关的怪线。它要表达的只是"我现在盯上了这座"，
    #   所以预警 1.5 秒一过就收掉。
    tgt = getattr(e, "devour_target", None)
    if tgt is not None and getattr(tgt, "devour_warn", 0) > 0:
        tx, ty = to_screen(tgt.x, tgt.y)
        pygame.draw.line(screen, (150, 210, 110), (cx, cy), (tx, ty), 2)
        for k in range(1, 6):
            px = cx + (tx - cx) * k / 6.0
            py = cy + (ty - cy) * k / 6.0
            pygame.draw.circle(screen, (196, 236, 150), (int(px), int(py)), 2, 1)


def _draw_splitter(screen, e, cx, cy, t_ms):
    """分裂体：紫色胶球 + 三道裂纹 + 一层半透明外膜（随时要裂开的样子）。"""
    cx, cy = int(cx), int(cy)
    pulse = 1.0 + 0.09 * math.sin(t_ms / 160.0)     # 呼吸：它在"鼓"
    R = int(15 * pulse)

    pygame.draw.circle(screen, (108, 62, 150), (cx, cy), R + 3, 2)     # 外膜
    pygame.draw.circle(screen, (168, 104, 214), (cx, cy), R)
    pygame.draw.circle(screen, (56, 28, 82), (cx, cy), R, 2)
    pygame.draw.circle(screen, (214, 176, 240), (cx - 4, cy - 5), 4)   # 高光

    # 三道裂纹：这是"会分裂"这件事在画面上唯一的预告
    for dx, dy in ((-1, 1), (7, -3), (-6, 6)):
        pygame.draw.line(screen, (240, 224, 255),
                         (cx + dx, cy + dy - 4), (cx + dx + 2, cy + dy + 4), 2)


def _draw_healer(screen, e, cx, cy, t_ms):
    """奶怪（v3.14）：绿色法球 + 白色十字（医护标识）+ 放电时的绿环。"""
    cx, cy = int(cx), int(cy)
    pulse = 1.0 + 0.08 * math.sin(t_ms / 200.0)
    R = int(15 * pulse)
    pygame.draw.circle(screen, (76, 168, 104), (cx, cy), R)
    pygame.draw.circle(screen, (28, 72, 40), (cx, cy), R, 2)
    # 白十字：一眼看出"这是奶妈"
    pygame.draw.rect(screen, (238, 255, 240), (cx - 2, cy - 8, 4, 16))
    pygame.draw.rect(screen, (238, 255, 240), (cx - 8, cy - 2, 16, 4))
    # 【v3.15】音符缠绕：三枚绿色音符绕着奶怪缓慢转圈 + 上下浮动。
    #   用文字渲染的音符字符（♪ ♫）——比手画符头省事，而且一眼就是"音乐/治疗"。
    note_font = _get_note_font()
    notes = [("♪", -1), ("♫", 0), ("♪", 1)]
    for i, (ch, side) in enumerate(notes):
        a = t_ms / 700.0 + i * 2.0944
        nx = cx + math.cos(a) * 22
        ny = cy + math.sin(a) * 16 - 6 + 3 * math.sin(t_ms / 260.0 + i)
        img = note_font.render(ch, True, (190, 255, 204))
        screen.blit(img, (int(nx) - img.get_width() // 2, int(ny) - img.get_height() // 2))

    # 回血时的一圈扩散绿环（heal_fx 由 _healer_step 设为 0.5 后递减）
    fx = getattr(e, "heal_fx", 0)
    if fx > 0:
        k = 1.0 - fx / 0.5
        pygame.draw.circle(screen, (140, 255, 170), (cx, cy),
                           int(16 + settings.HEALER_R * settings.SCALE * k), 2)


def _draw_lian(screen, e, cx, cy, t_ms):
    """小莲（v3.21）：并蒂莲 —— 两朵粉色花瓣 + 一根青茎 + 链在时的脉光。"""
    cx, cy = int(cx), int(cy)
    pulse = 1.0 + 0.08 * math.sin(t_ms / 240.0)
    R = int(settings.LIAN_R * pulse)
    # 茎：一条向下的青线
    pygame.draw.line(screen, (86, 176, 132), (cx, cy), (cx, cy + R + 7), 3)
    # 两朵花：左右各一，用花瓣椭圆拼成
    for side in (-1, 1):
        fx = cx + side * (R * 0.55)
        for a in range(5):
            ang = 2 * math.pi * a / 5 + (t_ms / 1400.0 if side < 0 else -t_ms / 1400.0)
            px = fx + math.cos(ang) * R * 0.5
            py = cy + math.sin(ang) * R * 0.5 - 3
            pygame.draw.ellipse(screen, (246, 150, 200),
                                (px - 5, py - 4, 10, 8))
        pygame.draw.circle(screen, (255, 232, 150), (int(fx), int(cy - 3)), 3)
    # 链在时：中心一颗跳动的亮点，提示"它正被连着"
    if getattr(e, "lian_partner", None) is not None:
        g_low = 0.6 + 0.4 * math.sin(t_ms / 110.0)
        pygame.draw.circle(screen, (255, 220, 255), (cx, cy - R - 8), int(3 + 2 * g_low))


def _draw_demon(screen, e, cx, cy, t_ms):
    """恶魔头。

    【为什么画"头"而不是画个更大的圆】
      BOSS 必须是"形状不同"，不是"同一种东西放大"。圆放大两倍还是一片红球，
      玩家读到的是"这只怪血条长"，读不到"这是一只不同的东西"。
      两只角 + 斜眉 + 锯齿嘴，是三笔就能认出的恶魔符号，
      而且全是基本图形，不需要任何图片素材，你想改也只改几行数字。
    """
    on = getattr(e, "skill_phase", "") == "on"
    R = 23
    cy += math.sin(t_ms / 190.0) * 1.8        # 轻微上下浮：完全静止的怪像贴纸

    if on and _BOSS_GLOW is not None:
        screen.blit(_BOSS_GLOW, (cx - 52, cy - 52))

    # ---- 角：先画，根部会被脸盖住，接缝就看不见了 ----
    #   【尺寸为什么这么大】脸只有 46 像素，角若和内脸差不多长，
    #   远看就是一个带毛刺的红点。角要伸出脸外一小截，"恶魔"才认得出来。
    #   底边留 12 像素宽，太细会变成兔耳朵。
    for sgn in (-1, 1):
        pts = [(cx + sgn * 8, cy - 14),
               (cx + sgn * 25, cy - 41),
               (cx + sgn * 17, cy - 6)]
        pygame.draw.polygon(screen, (226, 212, 188), pts)
        pygame.draw.polygon(screen, (96, 78, 66), pts, 2)
        # 角内侧一条暗线：两个三角形拼出来的"空心角"，比纯色有体积
        pygame.draw.line(screen, (168, 152, 132),
                         (cx + sgn * 12, cy - 16), (cx + sgn * 22, cy - 35), 2)

    # ---- 脸 ----
    # 【为什么用暗血红而不是鲜红】鲜红 (220,60,60) 在这个尺寸下和普通怪同色，
    #   远看只是"一只大的红球"。压暗到接近瘀血的颜色，跟普通怪一眼分得开。
    face = (168, 44, 72) if on else (146, 36, 60)
    pygame.draw.circle(screen, face, (cx, cy), R)
    pygame.draw.circle(screen, (40, 10, 20), (cx, cy), R, 2)
    pygame.draw.circle(screen, (206, 100, 124), (cx - 7, cy - 9), 5)   # 高光

    # 额纹：一个向下的 V。就两笔，但"皱眉的恶魔"和"圆脸"的区别全在这两笔上。
    pygame.draw.line(screen, (96, 20, 38), (cx - 7, cy - 15), (cx, cy - 9), 2)
    pygame.draw.line(screen, (96, 20, 38), (cx + 7, cy - 15), (cx, cy - 9), 2)

    # ---- 眼：竖菱形 + 斜眉，内高外低 = 皱眉 ----
    eye = (255, 246, 180) if on else (255, 214, 96)
    for sgn in (-1, 1):
        pygame.draw.line(screen, (40, 10, 20),
                         (cx + sgn * 3, cy - 13), (cx + sgn * 15, cy - 8), 4)
        ex, ey = cx + sgn * 8, cy - 2
        pts = [(ex, ey - 7), (ex + 4, ey), (ex, ey + 7), (ex - 4, ey)]
        pygame.draw.polygon(screen, eye, pts)
        pygame.draw.polygon(screen, (108, 62, 16), pts, 1)

    # ---- 嘴：黑口 + 四颗牙 ----
    mx0, my0, mw, mh = cx - 10, cy + 8, 20, 6
    pygame.draw.rect(screen, (36, 8, 16), (mx0, my0, mw, mh), border_radius=2)
    for i in range(4):
        tx = mx0 + 2 + i * 5
        pygame.draw.polygon(screen, (242, 234, 216), [
            (tx, my0 + mh), (tx + 3, my0 + mh), (tx + 1, my0 + 1)])


def draw_enemies(screen, g):
    """画怪 + 血条。

    形状 = 身份：普通怪是红球，冰塔减速变蓝，恶魔是恶魔头，
    三种精英各有一套完全不同的轮廓（人形 / 大嘴 / 裂纹球）。
    """
    t_ms = pygame.time.get_ticks()
    for e in g.enemies:
        cx, cy = to_screen(e.x, e.y)
        boss = getattr(e, "is_boss", False)
        elite = getattr(e, "is_elite", None)
        # 【v3.13】跳跃子体：只把"画出来的 y"往上抬，逻辑坐标 e.x/e.y 一点不动。
        #   塔打它、光环罩它、走到终点扣命，全部按地面位置算，手感不变。
        lift = _jump_offset(e, t_ms)
        if lift > 0.5:
            # 地面影子：跳得越高影子越小越淡，给"离地"一个参照物。
            # 【v3.15】k 必须夹在 0~1：出生大跳 lift 到 110，除以常规 60 会得 1.8，
            #   影子宽 18-8*1.8 变负数 → pygame 画负尺寸椭圆会异常。
            k = min(1.0, lift / settings.JUMP_VIS_HEIGHT)
            pygame.draw.ellipse(screen, (0, 0, 0, 40),
                                (cx - 9 + 4 * k, cy + 7, 18 - 8 * k, 6 - 2 * k))
        # 【v3.15 夹屏】出生大跳 110 像素，怪若正好在屏幕上方路段会顶出画面。
        #   画不出来没关系，但血条必须留在屏内（血条是玩家判断的唯一依据）。
        draw_y = max(28, cy - lift)
        # 有没有被某个恶魔的领域罩着（罩着的怪在回血，给血条加个紫框提示）
        shielded = False
        if not boss:
            for b in g.enemies:
                if (getattr(b, "is_boss", False) and b.skill_phase == "on"
                        and math.hypot(e.x - b.x, e.y - b.y) <= b.skill_r):
                    shielded = True
                    break

        if boss:
            _draw_demon(screen, e, cx, cy, t_ms)
        elif elite == "priest":
            _draw_priest(screen, e, cx, cy, t_ms)
        elif elite == "devourer":
            _draw_devourer(screen, e, cx, cy, t_ms)
        elif elite == "splitter":
            _draw_splitter(screen, e, cx, cy, t_ms)
        elif elite == "healer":
            _draw_healer(screen, e, cx, cy, t_ms)
        elif elite == "lian":
            _draw_lian(screen, e, cx, cy, t_ms)
        elif elite == "jumper":
            # 【v3.13】跳跃母体：橙色大球 + 背上的孵化囊（两道弧），
            #   和它的橙色子体是"一家"，但 bigger + 有囊，一眼分得出母子。
            pygame.draw.circle(screen, (232, 150, 70), (cx, cy), 15)
            pygame.draw.circle(screen, (110, 56, 24), (cx, cy), 15, 2)
            pygame.draw.arc(screen, (255, 214, 150),
                            (cx - 11, cy - 12, 22, 18), 3.5, 5.9, 2)
            pygame.draw.arc(screen, (255, 214, 150),
                            (cx - 11, cy - 4, 22, 18), 3.5, 5.9, 2)
            pygame.draw.circle(screen, (255, 246, 220), (cx - 5, cy - 5), 2)
            pygame.draw.circle(screen, (255, 246, 220), (cx + 5, cy - 5), 2)
        elif getattr(e, "is_jump_child", False):
            # 【v3.13】跳跃子体：橙色小球 + 一道横向裂口，和红球(普通)、
            #   紫球(分裂子怪)一眼分开。半径 9，比普通怪小一圈，显得轻。
            r = settings.JUMP_CHILD_R
            col = (255, 176, 92) if e.sudubeilu >= 1 else (120, 178, 230)
            pygame.draw.circle(screen, col, (cx, draw_y), r)
            pygame.draw.circle(screen, (92, 48, 20), (cx, draw_y), r, 2)
            # 裂口：一条深色横线 + 上下两颗亮点，像"张开的壳"
            pygame.draw.line(screen, (110, 52, 24), (cx - r + 2, draw_y), (cx + r - 2, draw_y), 2)
            pygame.draw.circle(screen, (255, 240, 200), (cx - 3, draw_y - 4), 2)
            pygame.draw.circle(screen, (255, 240, 200), (cx + 3, draw_y - 4), 2)
        else:
            # 冰塔会给怪上 sudubeilu < 1 的状态，顺手做个视觉反馈
            color = (90, 160, 255) if e.sudubeilu < 1 else settings.COLOR_ENEMY
            pygame.draw.circle(screen, color, (cx, draw_y), 11)
            pygame.draw.circle(screen, (35, 20, 20), (cx, draw_y), 11, 2)
            # 左上角一小块亮斑：平面圆看着像贴纸，有高光才像个球
            pygame.draw.circle(screen, _lerp(color, (255, 255, 255), 0.45), (cx - 4, draw_y - 4), 4)
            # 【v3.9】被血祭司加速的怪：外面套一圈青环。
            #   加速本身没有形状，玩家只会觉得"怎么突然跑快了"，青环是唯一的解释。
            if getattr(e, "aura_t", 0) > 0:
                pygame.draw.circle(screen, (140, 240, 200), (cx, draw_y), 14, 1)

        # 【v3.14】灼烧中的怪：头顶一簇跳动的小火苗，表示"它在持续掉血"
        if getattr(e, "burn_t", 0) > 0:
            f = 3 + int(2 * math.sin(t_ms / 90.0 + e.x))
            pygame.draw.circle(screen, (255, 130, 50), (int(cx), int(draw_y - 16)), f)
            pygame.draw.circle(screen, (255, 220, 120), (int(cx), int(draw_y - 18)), max(1, f - 2))

        # 血条：暗底框 + 按剩余血量变色（绿 → 黄 → 红）
        # 【为什么变色】固定绿色的血条，剩 5% 和剩 80% 远看是一样的，
        #   玩家要凑近读条长度才知道哪只快死了。变色等于替你做了这个判断。
        rate = max(0.0, min(1.0, e.hp / e.max_hp))
        if boss:
            bw, bh = 54, 8
        elif elite:
            bw, bh = 38, 6        # 精英比普通怪宽一档，一眼能看出"这不是小兵"
        else:
            bw, bh = 28, 5
        bx = cx - bw // 2
        # 血条跟着身体走：跳跃子体用 draw_y（抬起来的位置），其余用 cy。
        # 否则会出现"球在半空、血条留在地上"，玩家以为打的是两只怪。
        bar_base_y = draw_y if getattr(e, "is_jump_child", False) else cy
        if boss:
            by = bar_base_y - 54  # BOSS 的角伸到 cy-42，血条要让开
        elif elite:
            by = bar_base_y - 27  # 祭司的兜帽顶到 cy-19
        else:
            by = bar_base_y - 22
        if by < 46:
            # 贴到屏幕顶部时，血条会被左上角那块 HUD 板盖住（板子后画）。
            # 血条是玩家判断"还差多少"的唯一依据，宁可翻到脚下也不能被吃掉。
            by = cy + (34 if boss else (26 if elite else 20))
        if shielded:
            frame = (128, 72, 190)
        elif elite:
            frame = (226, 186, 96)          # 精英：金框，和普通怪的黑框区分开
        else:
            frame = (16, 13, 15)
        pygame.draw.rect(screen, frame, (bx - 1, by - 1, bw + 2, bh + 2), border_radius=3)
        if boss:
            # BOSS 血条再加一圈紫框 + 两端菱形：它出现的位置常常在屏幕边缘
            # （地图第一段路在最上面），只靠 8 像素高的血条根本找不到。
            # 这两个菱形相当于"旗帜"，扫一眼就知道大怪在哪。
            pygame.draw.rect(screen, (168, 96, 230), (bx - 2, by - 2, bw + 4, bh + 4), 1, border_radius=3)
            for px in (bx - 7, bx + bw + 7):
                mid_y = by + bh // 2
                pygame.draw.polygon(screen, (206, 140, 255), [
                    (px, mid_y - 5), (px + 4, mid_y), (px, mid_y + 5), (px - 4, mid_y)])
        elif elite:
            # 精英血条两端各一个小菱形（金）：不加这个的话，
            # 满血时精英血条和普通怪只是"长一点"，扫一眼分不出来。
            for px in (bx - 5, bx + bw + 5):
                mid_y = by + bh // 2
                pygame.draw.polygon(screen, (250, 208, 120), [
                    (px, mid_y - 4), (px + 3, mid_y), (px, mid_y + 4), (px - 3, mid_y)])
        pygame.draw.rect(screen, (54, 32, 34), (bx, by, bw, bh), border_radius=2)
        if rate > 0.6:
            hp_col = (96, 214, 126)
        elif rate > 0.3:
            hp_col = (240, 196, 90)
        else:
            hp_col = (238, 96, 88)
        if rate > 0:
            pygame.draw.rect(screen, hp_col,
                             (bx, by, max(2, int(bw * rate)), bh), border_radius=2)

    # ---------- v3.21 小莲共生能量链 ----------
    # 只画一次：每对只由 id 小的那只负责画，避免 A→B 和 B→A 画两遍。
    # 链条做成"流动的光带"：底下一层粗粉线 + 上面几个沿链滑动的光点。
    for e in g.enemies:
        p = getattr(e, "lian_partner", None)
        if p is None or p not in g.enemies or p.hp <= 0 or id(p) < id(e):
            continue
        x1, y1 = to_screen(e.x, e.y)
        x2, y2 = to_screen(p.x, p.y)
        pygame.draw.line(screen, (150, 70, 130), (x1, y1), (x2, y2), 5)
        pygame.draw.line(screen, (255, 176, 226), (x1, y1), (x2, y2), 2)
        # 3 个光点沿链流动，方向随时间走 —— 看出"能量在两端之间传"
        for k in range(3):
            t = ((t_ms / 700.0) + k / 3.0) % 1.0
            px = int(x1 + (x2 - x1) * t)
            py = int(y1 + (y2 - y1) * t)
            pygame.draw.circle(screen, (255, 236, 250), (px, py), 3)

    # ---------- 分裂特效：一圈往外炸开的紫环 ----------
    # 【为什么要有】分裂体死掉那一瞬间，母体立刻被移除、两只子怪出现在同一个点上，
    #   如果不给一个"炸开"的过程，玩家看到的是"一个球凭空变成两个球"，像 bug。
    for fx, fy, ft in g.split_fx:
        cx, cy = to_screen(fx, fy)
        k = min(1.0, ft / 0.45)
        r = int(6 + 38 * k)
        col = _lerp((240, 210, 255), (120, 60, 170), k)
        pygame.draw.circle(screen, col, (cx, cy), r, max(1, int(5 * (1 - k))))
        # 中心的白闪：头 0.12 秒最亮，让"爆开"有一个明确的起点
        if k < 0.4:
            pygame.draw.circle(screen, (255, 250, 255), (cx, cy), int(10 * (1 - k * 2)))
        for i in range(6):
            a = i * math.pi / 3
            px = cx + math.cos(a) * r
            py = cy + math.sin(a) * r
            pygame.draw.circle(screen, (246, 232, 255), (int(px), int(py)), 2)


def draw_info_card(screen, g, small, tiny):
    """点恶魔 / 精英弹出的介绍卡：跟着它走，4 秒后消失，再点同一只收起。

    【为什么贴着怪画，不固定角落】卡片要说明的就是眼前这只，
      放在它旁边才不用玩家来回找对应关系。位置会夹在屏幕内，
      所以怪走到最右边时卡片会翻到它左边，不会被切掉。
    【全场只显示一张】12 塔同屏已经很挤，两张卡叠一起会挡路；
      点另一只就是切换目标，不是再开一张。
    【为什么不用暂停】一暂停，玩家就没法观察"领域期间塔到底慢了多少"；
      卡片是随手查的说明书，不是考试时的暂停键。
    【文案从 settings 读】数值以后再调，卡片会跟着变，不会说过期的话。
    """
    if g.info_card_t <= 0 or g.info_card_e is None:
        return
    e = g.info_card_e
    if e not in g.enemies or e.hp <= 0:
        return

    is_boss = getattr(e, "is_boss", False)
    kind = getattr(e, "is_elite", None)
    if not is_boss and not kind:
        return

    # 四种怪各一套配色 + 三行说明，格式统一：名字 / 血量 / 技能 / 技能 / 应对
    if is_boss:
        title = "恶魔 BOSS（再点一次收起）"
        accent, head = (196, 120, 255), (96, 48, 126)
        lines = [
            f"邪能领域：{settings.BOSS_SKILL_CD:.0f}s 一次，持续 {settings.BOSS_SKILL_DUR}s",
            f"圈内塔攻速 -{int((1-settings.BOSS_TOWER_RATE)*100)}%，"
            f"友军每秒回 {int(settings.BOSS_HEAL_RATE*100)}%",
            "应对：圈外塔继续打，结束后集火",
        ]
        anchor_dy = 8
    elif kind == "priest":
        title = "血祭司（再点一次收起）"
        accent, head = (146, 236, 206), (38, 96, 82)
        lines = [
            f"加速光环：每 {settings.PRIEST_CD:.0f}s 一次，半径 {settings.PRIEST_R}",
            f"圈内怪速度 +{int((settings.PRIEST_BUFF-1)*100)}%，"
            f"持续 {settings.PRIEST_BUFF_DUR:.0f}s",
            "应对：优先集火；冰塔能把怪拖回火力窗口",
        ]
        anchor_dy = 4
    elif kind == "devourer":
        title = "噬塔者（再点一次收起）"
        accent, head = (196, 228, 132), (82, 94, 38)
        lines = [
            f"吞噬：每 {settings.DEVOUR_CD:.0f}s 盯上一座塔（{settings.DEVOUR_R} 内）",
            f"预警 {settings.DEVOUR_WARN}s → 塔失效 {settings.DEVOUR_DUR:.0f}s，之后归还",
            "应对：预警时集火，或把塔建远一点",
        ]
        anchor_dy = 4
    elif kind == "splitter":
        title = "分裂体（再点一次收起）"
        accent, head = (206, 140, 255), (86, 46, 124)
        lines = [
            f"分裂：死亡后原地分成 {settings.SPLIT_TIMES} 只",
            f"子怪 {settings.SPLIT_CHILD_HP} 血 / {settings.SPLIT_CHILD_SPEED} 速，且不给赏金",
            "应对：炮塔范围伤害能连母体带子体一起清",
        ]
        anchor_dy = 4
    elif kind == "jumper":
        title = "跳跃母体（再点一次收起）"
        accent, head = (255, 186, 120), (120, 72, 32)
        lines = [
            f"分裂：死亡后蹦出 {settings.JUMP_SPLIT_TIMES} 只跳跃子体",
            f"子体 {settings.JUMP_CHILD_HP} 血 / {settings.JUMP_CHILD_SPEED} 速，跳跃只是样子",
            "应对：子体血薄，炮塔范围伤害一锅端",
        ]
        anchor_dy = 4
    elif kind == "healer":
        title = "奶怪（再点一次收起）"
        accent, head = (150, 255, 170), (46, 110, 62)
        lines = [
            f"治疗：每 {settings.HEALER_CD:.0f}s 给半径 {settings.HEALER_R} 内队友回血",
            f"每只回最大血量的 {int(settings.HEALER_RATE*100)}%，不回自己",
            "应对：优先集火，别让它一直奶着肉怪",
        ]
        anchor_dy = 4
    else:  # lian（v3.21）
        title = "小莲·共生（再点一次收起）"
        accent, head = (255, 170, 220), (110, 50, 86)
        lines = [
            f"共生链：两只小莲互连，落单时连其他 boss",
            f"链在时双方减伤 {int(settings.LIAN_LINK_DMG_CUT*100)}%，打死一只链就断",
            "应对：先集火秒掉一只，另一只立刻变脆",
        ]
        anchor_dy = 4

    bx, by = to_screen(e.x, e.y)
    bw, bh = 310, 112
    x = bx + 42
    if x + bw > settings.SCREEN_W - 8:
        x = bx - bw - 42
    x = max(8, min(x, settings.SCREEN_W - bw - 8))
    y = max(48, min(by - 60, settings.SCREEN_H - bh - 12))

    # 最后 0.8 秒淡出，避免"啪"一下消失得毫无预兆
    fade = min(1.0, g.info_card_t / 0.8) if g.info_card_t < 0.8 else 1.0
    if fade <= 0:
        return
    def dim(col):
        return tuple(int(v * fade) for v in col)

    # 引线先画，卡片后画，这样线不会横穿文字
    edge_x = x if x > bx else x + bw
    pygame.draw.line(screen, dim(accent), (edge_x, y + 50), (bx, by - anchor_dy), 2)

    panel = pygame.Surface((bw, bh), pygame.SRCALPHA)
    a = int(232 * fade)
    panel.fill((18, 12, 24, a))
    pygame.draw.rect(panel, (*accent, a), (0, 0, bw, bh), 2, border_radius=8)
    pygame.draw.rect(panel, (*head, a), (2, 2, bw - 4, 24), border_radius=6)
    screen.blit(panel, (x, y))

    title_col = tuple(min(255, v + 45) for v in accent)
    text_shadow(screen, small, title, (x + 10, y + 5), dim(title_col))
    text_shadow(screen, tiny, f"血量  {int(e.hp)} / {int(e.max_hp)}",
                (x + 12, y + 33), dim((255, 190, 190)))
    for j, line in enumerate(lines):
        col = (255, 220, 130) if j == 2 else (214, 202, 226)
        text_shadow(screen, tiny, line, (x + 12, y + 54 + j * 18), dim(col))


def draw_bullets(screen, g):
    for b in g.bullets:
        cx, cy = to_screen(b.x, b.y)
        # 【v3.14】不同子弹不同颜色/形状，一眼看出是谁在打：
        #   散弹=金色小点  闪电=青白菱形  风刃=青绿小三角  火弹=橙红带光晕
        if isinstance(b, entities.bullet_shandian):
            pygame.draw.polygon(screen, (190, 230, 255),
                                [(cx, cy - 5), (cx + 4, cy), (cx, cy + 5), (cx - 4, cy)])
        elif isinstance(b, entities.bullet_feng):
            pygame.draw.polygon(screen, (170, 255, 220),
                                [(cx, cy - 5), (cx + 5, cy + 4), (cx - 5, cy + 4)])
        elif isinstance(b, entities.bullet_huota):
            pygame.draw.circle(screen, (255, 110, 50), (cx, cy), 6)
            pygame.draw.circle(screen, (255, 220, 130), (cx, cy), 3)
        elif isinstance(b, entities.bullet_scatter):
            pygame.draw.circle(screen, (255, 214, 110), (cx, cy), 3)
        elif isinstance(b, entities.bullet_paota):
            pygame.draw.circle(screen, (255, 150, 70), (cx, cy), 6)
        elif isinstance(b, entities.bullet_bingta):
            pygame.draw.circle(screen, (150, 220, 255), (cx, cy), 5)
        else:
            pygame.draw.circle(screen, (255, 240, 140), (cx, cy), 4)


def draw_vfx(screen, g):
    """画并清理通用特效（电弧 chain / 风刃 wind / 回血 heal）。

    【生命周期】每个特效末尾带了 born 时间戳（毫秒），活 0.28 秒后淡出移除。
      用真实时间而不是帧数：2x 倍速下特效也该闪一样快，否则会拖影。
    """
    now = pygame.time.get_ticks()
    LIFE = 280
    keep = []
    for f in g.vfx:
        age = now - f[-1]
        if age > LIFE:
            continue                      # 过期，不画也不留
        fade = 1.0 - age / LIFE           # 1 → 0 淡出
        keep.append(f)
        kind = f[0]
        if kind == "chain":
            _, x1, y1, x2, y2, _ = f
            sx1, sy1 = to_screen(x1, y1)
            sx2, sy2 = to_screen(x2, y2)
            # 锯齿闪电：沿两点连线分 6 段，中间各点左右抖动，每帧重算 = 噼啪跳动
            n = 6
            pts = []
            for i in range(n + 1):
                k = i / n
                px = sx1 + (sx2 - sx1) * k
                py = sy1 + (sy2 - sy1) * k
                if 0 < i < n:
                    jitter = 7 * fade * math.sin(now / 28.0 + i * 2.7)
                    px += jitter
                    py -= jitter * 0.6
                pts.append((int(px), int(py)))
            pygame.draw.lines(screen, (110, 180, 255), False, pts, 4)
            pygame.draw.lines(screen, (235, 250, 255), False, pts, 2)
            pygame.draw.circle(screen, (200, 235, 255), (int(sx2), int(sy2)), int(6 * fade + 2), 2)
        elif kind == "wind":
            _, x, y, dx, dy, _ = f
            cx, cy = to_screen(x, y)
            ang = math.atan2(dy, dx)
            # 三道弧线顺着风向叠出去 = "一阵风吹过去"，随年龄向前飘
            drift = (1.0 - fade) * 26
            for k in range(3):
                px = cx + dx * (drift + k * 8)
                py = cy + dy * (drift + k * 8)
                r = 12 + k * 5
                pygame.draw.arc(screen, (190, 255, 226),
                                (px - r, py - r, r * 2, r * 2),
                                ang - 0.9, ang + 0.9, 3)
        elif kind == "heal":
            _, x, y, _ = f
            cx, cy = to_screen(x, y)
            # 回血绿环向外扩 + 淡出
            r = int(8 + 22 * (1.0 - fade))
            pygame.draw.circle(screen, (140, 255, 170), (int(cx), int(cy)), r, 2)
    g.vfx = keep


def text_shadow(screen, font, text, pos, color, shadow=(0, 0, 0)):
    """带黑色描影的文字。

    【为什么要描影】地图左上角正好是怪的出生段，纯白字压上去会和红色怪糊在一起。
      先在同位置偏 2 像素画一遍深色字，再画彩色字，就等于给字描了边，
      既不用盖半透明黑条（那会把刚出生的怪挡住），文字又永远清晰。
    """
    img = font.render(text, True, shadow)
    screen.blit(img, (pos[0] + 2, pos[1] + 2))
    img = font.render(text, True, color)
    screen.blit(img, pos)


def draw_hud(screen, g, big, small):
    """状态栏：金币 / 生命 / 波次 / 当前塔种 / 倍速 / 下一波倒计时。"""
    # ---------- 左上角：先垫一块半透明底板（v3.1） ----------
    # 【为什么光有描影不够】怪是从屏幕左边走进来的，第一段路在屏幕 y≈97 处，
    # 正好压在左上角那几行字上，红色怪直接从"波次 2/4"上碾过去，
    # 2 像素描影救不了。所以：①三行压成一行、整体上移到 y=8 一带（让开 y=97 的路）
    # ②再垫一层深色板，怪从下面经过也不会糊住数字。
    # 板高只做到 40：再高就会切到怪头顶的血条（血条在 y≈70）。
    panel = pygame.Surface((336, 40), pygame.SRCALPHA)
    panel.fill((12, 14, 18, 205))
    screen.blit(panel, (6, 4))

    shown_wave = min(logic.wavenumber, len(settings.waves))
    text_shadow(screen, big, f"金币 {g.money}", (16, 8), (255, 215, 90))
    text_shadow(screen, big, f"生命 {g.life}", (152, 8), (255, 120, 120))
    text_shadow(screen, big, f"波次 {shown_wave}/{len(settings.waves)}", (266, 8), (205, 215, 240))

    # 右上角：当前塔种 + 倍速
    if logic.build_type == "jinzhan":
        type_text, type_color = "近战塔 100", (255, 205, 120)
    elif logic.build_type == "yancheng":
        type_text, type_color = "远程塔 120", (140, 200, 255)
    else:
        type_text, type_color = "未选塔种", (160, 165, 185)
    # font.size(文字) 返回这段文字渲染后占的 (宽, 高)，用来算右对齐的 x
    w = small.size(type_text)[0]
    text_shadow(screen, small, type_text,
                (settings.SCREEN_W - w - 16, 12), type_color)

    speed_text = "1x" if g.speed == 1.0 else "2x"
    label = f"速度 {speed_text}"
    text_shadow(screen, small, label,
                (settings.SCREEN_W - small.size(label)[0] - 16, 38), (190, 195, 215))

    # 下一波倒计时：放到屏幕顶部正中（左上角那块让给金币/生命/波次了，
    # 两行叠在一起会顶到怪头顶的血条）
    if not g.ls and logic.wavenumber < len(settings.waves) and len(g.enemies) <= settings.WAVE_CLEAR:
        txt = f"下一波  {max(0.0, g.wave_cd):.1f}s"
        w = small.size(txt)[0]
        text_shadow(screen, small, txt, ((settings.SCREEN_W - w) // 2, 12), (255, 180, 90))

    # ---------- BOSS 领域状态（v3.7） ----------
    # 【为什么常驻在屏幕上方】这是玩家做决策的唯一依据：
    #   圈亮着 = 这附近别指望塔，先扛；圈灭 = 该反打。藏进角落等于凭感觉玩。
    boss_txt, boss_col = "", None
    for e in g.enemies:
        if not getattr(e, "is_boss", False):
            continue
        if e.skill_phase == "on":
            cut = int((1 - settings.BOSS_TOWER_RATE) * 100)
            boss_txt, boss_col = f"恶魔领域 · 塔攻速 -{cut}%", (220, 156, 255)
            break
        if e.skill_phase == "warn" and not boss_txt:
            boss_txt, boss_col = "恶魔正在凝聚邪能", (176, 130, 210)
    if boss_txt:
        w = small.size(boss_txt)[0]
        text_shadow(screen, small, boss_txt,
                    ((settings.SCREEN_W - w) // 2, 38), boss_col)

    # ---------- 底部：带价格的按键表（v3.1 重写） ----------
    # 【为什么把价格直接焊在按键后面】
    #   原来价格只藏在"选了塔种之后"那一行右上角，而且只有建塔价。
    #   升级价、进化价全程看不见 → 玩家不知道要攒多少，也不知道 500 的冰塔
    #   到底该不该买。价格透明是塔防最基本的可玩性，藏价格等于劝退。
    # ---------- 底部：一行按键提示（v3.6 从两行压成一行） ----------
    # 【为什么压成一行】原文案写了价格、写了"返60%"、写了每种塔的特点，
    #   两行铺满屏幕底部，玩的时候像在看说明书。按键表只需要"哪个键干什么"，
    #   具体价格看右上角状态和塔旁边的信息框就够了。
    line = ("1 近战 100 · 2 远程 120 · 左键建塔 · U 升级 · "
            "3/4 炮冰 · 5 火塔 · 6/7 雷风 · "
            "右键卖 · 空格倍速 · P 暂停 · R 重开 · M ")
    text_shadow(screen, small, line, (16, settings.SCREEN_H - 34), (150, 156, 175))

    # M 后面接一句当前状态：静音中要一眼看得见，否则玩家会以为音效坏了。
    if not sfx.available():
        mute_txt, mute_col = "音效不可用", (120, 125, 145)
    elif sfx.is_muted():
        mute_txt, mute_col = "静音中", (240, 140, 130)
    else:
        mute_txt, mute_col = "音效开", (130, 190, 145)
    mx = 16 + small.size(line)[0]
    text_shadow(screen, small, mute_txt, (mx, settings.SCREEN_H - 34), mute_col)

    # ---------- 右上角：最近按下的键（v3.2 键盘自检） ----------
    # 【为什么要把这个显示出来】"按 U 没反应"有一半情况键盘事件根本没进来：
    #   中文输入法吞掉字母键，或者窗口丢了焦点（刚点过浏览器再切回来）。
    #   这里按一下就闪 1.2 秒键名 —— 如果按了 U 这里一动不动，
    #   问题 100% 在输入法/焦点，不在游戏代码，把输入法切英文即可。
    if g.key_time > 0 and g.last_key:
        ktxt = f"按键 {g.last_key}"
        kw = small.size(ktxt)[0]
        text_shadow(screen, small, ktxt,
                    (settings.SCREEN_W - kw - 16, 62), (140, 220, 160))

    # 右下角版本水印：一眼确认自己跑的是哪一份，别再对着旧版本较劲
    vw = small.size("v3.24")[0]
    text_shadow(screen, small, "v3.24",
                (settings.SCREEN_W - vw - 8, settings.SCREEN_H - 26), (115, 120, 140))


def draw_feedback(screen, g, big):
    """屏幕下方中央那一行：优先显示刚发生的提示；没有提示时，常驻显示选中的塔。

    【为什么两件事挤同一个位置】
      底部已经被两行按键说明占满，再开一行就顶到路上了。
      而且这两条信息的用途完全一样 —— 都在回答"我现在能干什么"。
      有事就先说事，没事就退回常驻状态，屏幕任何时候都有一行字可看。
      常驻这一行是 v3.2 加的：原来只有 2 秒提示，玩家按完 U 之后再想确认
      "我刚才升的是哪座塔、下一级多少钱"，屏幕上什么都没有。
    """
    if g.state != "playing":          # 结算画面上不要再挂旧提示
        return

    y = settings.SCREEN_H - 112

    if g.toast_time > 0 and g.toast_text:
        img = big.render(g.toast_text, True, g.toast_color)
        # 【为什么要有淡出】直接消失会让玩家怀疑自己看错了；
        #   淡出等于告诉他"这句话说完了，没了"。
        alpha = 255 if g.toast_time > 0.4 else int(255 * g.toast_time / 0.4)
        img.set_alpha(max(0, min(255, alpha)))

        x = (settings.SCREEN_W - img.get_width()) // 2
        bg = pygame.Surface((img.get_width() + 26, img.get_height() + 10), pygame.SRCALPHA)
        bg.fill((10, 12, 16, int(210 * alpha / 255)))
        screen.blit(bg, (x - 13, y - 5))
        pygame.draw.rect(screen, tuple(int(c * 0.5) for c in g.toast_color),
                         (x - 13, y - 5, img.get_width() + 26, img.get_height() + 10), 1)
        screen.blit(img, (x, y))
        return

    # ---------- 没有提示：常驻显示"当前选中的是谁、下一步要多少钱" ----------
    t = selected_tower(g)
    if t is None:
        return

    if t.level == 3:
        kind = "炮塔"
    elif t.level == 4:
        kind = "冰塔"
    elif isinstance(t, entities.tower_yuancheng):
        kind = "远程塔"
    else:
        kind = "近战塔"

    if isinstance(t, entities.tower_yuancheng) and t.level == 3:
        # 【v3.15】炮塔按 U 就能升火塔，不再显示"不能再升级"
        text = f"选中 {logic.selected} 号位 · 炮塔 · U 升级火塔 {settings.huota}"
        color = C_OK if g.money >= settings.huota else C_WARN
    elif t.level >= 3:
        text, color = f"选中 {logic.selected} 号位 · {kind}（已进化，不能再升级）", (150, 155, 175)
    elif t.level >= 2:
        if isinstance(t, entities.tower_yuancheng):
            text = (f"选中 {logic.selected} 号位 · {kind} 3 级（满）"
                    f" · 3 炮塔 {settings.paota} · 4 冰塔 {settings.bingta}")
            color = C_OK if g.money >= min(settings.paota, settings.bingta) else C_WARN
        else:
            text = (f"选中 {logic.selected} 号位 · 近战 3 级（满）"
                    f" · 6 雷塔 {settings.leita} · 7 风塔 {settings.fengta}")
            color = C_OK if g.money >= min(settings.leita, settings.fengta) else C_WARN
    else:
        price = upgrade_price(t)
        text = f"选中 {logic.selected} 号位 · {kind} {t.level + 1} 级 · 按 U 升级要 {price}"
        color = C_OK if g.money >= price else C_WARN

    img = big.render(text, True, color)
    img.set_alpha(200)
    x = (settings.SCREEN_W - img.get_width()) // 2
    bg = pygame.Surface((img.get_width() + 22, img.get_height() + 8), pygame.SRCALPHA)
    bg.fill((10, 12, 16, 150))
    screen.blit(bg, (x - 11, y - 4))
    screen.blit(img, (x, y))


def draw_lockdown(screen, g, huge, big, small):
    """全面封锁的画面：整场压一层淡红、塔顶挂锁、屏幕正中闪动提示。

    【为什么大字不暂停游戏】大字是给玩家的"当前该干什么"，不是过场动画。
      怪照常走、子弹照常飞，只是塔不动 —— 玩家必须一边慌一边敲。
    【为什么显示已锁定秒数而不是倒计时】这次没有超时失败，
      显示倒计时会让人误以为会失败。只报"已经锁了多久"。
    """
    if not g.lock_active:
        return

    veil = pygame.Surface((settings.SCREEN_W, settings.SCREEN_H), pygame.SRCALPHA)
    veil.fill((72, 8, 22, 44))
    screen.blit(veil, (0, 0))

    # 每座塔顶一把小锁：一眼看出"是所有塔，不是某几座"
    for t in g.jztowers + g.yctowers:
        cx, cy = to_screen(t.x, t.y)
        ly = cy - 30
        pygame.draw.arc(screen, (242, 106, 106),
                        (cx - 5, ly - 7, 10, 10), math.pi, 0, 2)
        pygame.draw.rect(screen, (242, 106, 106), (cx - 7, ly, 14, 10), border_radius=2)
        pygame.draw.circle(screen, (60, 12, 20), (cx, ly + 5), 2)

    ticks = pygame.time.get_ticks()
    shake_x = int(3 * math.sin(ticks / 38.0))
    shake_y = int(2 * math.cos(ticks / 29.0))
    txt = "快速点击！"
    col = (255, 96, 96) if (ticks // 180) % 2 == 0 else (255, 178, 92)
    tw, th = huge.size(txt)
    text_shadow(screen, huge, txt,
                ((settings.SCREEN_W - tw) // 2 + shake_x,
                 (settings.SCREEN_H - th) // 2 - 62 + shake_y), col)

    cnt = f"空格  {min(g.lock_taps, settings.LOCK_TAPS)} / {settings.LOCK_TAPS}"
    cw, _ = big.size(cnt)
    text_shadow(screen, big, cnt,
                ((settings.SCREEN_W - cw) // 2, (settings.SCREEN_H - th) // 2 - 6),
                (255, 226, 140))

    bar_w, bar_h = 320, 14
    bx = (settings.SCREEN_W - bar_w) // 2
    by = (settings.SCREEN_H - th) // 2 + 28
    pygame.draw.rect(screen, (54, 24, 30), (bx - 2, by - 2, bar_w + 4, bar_h + 4),
                     border_radius=4)
    pygame.draw.rect(screen, (90, 50, 58), (bx, by, bar_w, bar_h), border_radius=3)
    fill = int(bar_w * min(1.0, g.lock_taps / settings.LOCK_TAPS))
    if fill > 0:
        pygame.draw.rect(screen, (244, 132, 92), (bx, by, fill, bar_h), border_radius=3)

    tm = f"已锁定  {g.lock_elapsed:.1f}s"
    lw, _ = small.size(tm)
    text_shadow(screen, small, tm,
                ((settings.SCREEN_W - lw) // 2, by + 24), (214, 196, 204))


def draw_overlay(screen, g, fonts, mask):
    """暂停遮罩 + 胜负结算画面。

    【为什么用 Surface 而不是给颜色加 alpha】
      pygame.draw.circle / rect 传 (0,0,0,150) 这种四元组**不会混合**，
      只会当成无效颜色。半透明必须建一个带 alpha 的 Surface 再 blit 上去。
    """
    big, small = fonts[0], fonts[1]

    if logic.paused and g.state == "playing":
        screen.blit(mask, (0, 0))
        img = big.render("暂停中 —— 按 P 继续", True, (240, 240, 240))
        screen.blit(img, ((settings.SCREEN_W - img.get_width()) // 2,
                          settings.SCREEN_H // 2 - 28))
        sub = small.render("想重新开始就按 R", True, (185, 190, 210))
        screen.blit(sub, ((settings.SCREEN_W - sub.get_width()) // 2,
                          settings.SCREEN_H // 2 + 16))

    if g.state == "win":
        screen.blit(mask, (0, 0))
        img = big.render("通关！按 R（或点一下画面）再来一局", True, (120, 230, 150))
        screen.blit(img, ((settings.SCREEN_W - img.get_width()) // 2,
                          settings.SCREEN_H // 2 - 30))
        sub = small.render(f"剩余生命 {g.life}/{settings.player_life}   剩余金币 {g.money}",
                           True, (225, 225, 235))
        screen.blit(sub, ((settings.SCREEN_W - sub.get_width()) // 2,
                          settings.SCREEN_H // 2 + 20))

    elif g.state == "lose":
        screen.blit(mask, (0, 0))
        img = big.render("生命耗尽 —— 按 R（或点一下画面）重开", True, (255, 110, 110))
        screen.blit(img, ((settings.SCREEN_W - img.get_width()) // 2,
                          settings.SCREEN_H // 2 - 30))
        sub = small.render(f"坚持到第 {logic.wavenumber}/{len(settings.waves)} 波",
                           True, (225, 225, 235))
        screen.blit(sub, ((settings.SCREEN_W - sub.get_width()) // 2,
                          settings.SCREEN_H // 2 + 20))


# ============================================================
# 六、主循环
# ============================================================

def main():
    pygame.init()

    # 【音频在这里起，不能更早也不能更晚】
    #   比 pygame.init() 早 → mixer 还没就绪；更晚就要在窗口建好之后再改音频参数，
    #   有些机器上会直接静音。所以夹在 init 和 set_mode 中间最稳。
    #   失败也只是没有声音，游戏照常能玩（sfx.init 内部全部 try 住了）。
    audio_ok = sfx.init()

    screen = pygame.display.set_mode((settings.SCREEN_W, settings.SCREEN_H))
    pygame.display.set_caption("塔防 v3.24")

    # 每次启动在日志里划一道线，方便看清"这一次"发生了什么
    log("=" * 56)
    log("启动 塔防 v3.24 | 本文件 = " + os.path.abspath(__file__))
    log("音效 " + ("已就绪" if audio_ok else "不可用（静音运行，不影响游戏）"))

    init_visuals()      # 背景光晕 / 路面虚线 / 塔影子：只算一次，之后每帧只是 blit
    clock = pygame.time.Clock()

    big = load_font(26)
    small = load_font(19)
    tiny = load_font(14)
    huge = load_font(46)          # 全面封锁的闪动大字，只建一次，不每帧加载
    fonts = (big, small)

    # 遮罩在循环外建一次。每帧新建一个 Surface 是在浪费内存，还会掉帧。
    mask = pygame.Surface((settings.SCREEN_W, settings.SCREEN_H))
    mask.set_alpha(150)
    mask.fill((0, 0, 0))

    g = Game()
    running = True

    while running:
        # ① 计时：/1000 直接把毫秒转秒。忘了除，怪一帧瞬移到终点。
        dt = clock.tick(settings.FPS) / 1000.0

        # ② 收事件（每帧必须做，否则窗口会"未响应"）
        running, g = handle_events(g)

        # ③ 更新数据
        update(g, dt)

        # ④ 绘制：fill 第一句 → 画东西 → 遮罩 → flip 最后一句
        screen.blit(_BG, (0, 0))          # 预生成的背景，比 fill 多了中心光晕
        draw_path(screen)
        draw_boss_aura(screen, g)         # 邪能领域在地面层：塔和怪要压在它上面
        hover = hover_slot()
        draw_slots(screen, g, hover)
        draw_range(screen, g)
        draw_towers(screen, g, tiny)
        draw_floaters(screen, g, big)         # 升级飘字压在塔上面
        draw_tower_info(screen, g, small)     # 塔的信息框要压在塔上面
        draw_enemies(screen, g)
        draw_bullets(screen, g)
        draw_vfx(screen, g)                       # v3.15：电弧/风刃/回血，压在子弹上
        draw_info_card(screen, g, small, tiny)    # 卡片压在怪上，但在 HUD 之下
        draw_hud(screen, g, big, small)
        draw_feedback(screen, g, big)         # 提示条 / 选中状态行，压在 HUD 上面
        draw_lockdown(screen, g, huge, big, small)   # 全面封锁：压在所有 UI 上面
        draw_overlay(screen, g, fonts, mask)
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
