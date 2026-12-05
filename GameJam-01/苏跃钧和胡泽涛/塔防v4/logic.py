# -*- coding: utf-8 -*-
# ============================================================
# logic.py —— 游戏规则层（按分工表 A 独占，只有 A 改这个文件）
#
# 【红线】这里不许出现 pygame.draw，也不许出现 event。
#         不画一个像素、不读一个按键——画面和输入全部归 main。
#
# 【运行时状态就住在这里】计时器、当前波次这些"活数据"由 logic 自己记账，
#   settings.py 里同名的 wavenumber 只是初始值，别拿它判断进度。
#
# ------------------------------------------------------------
# 【写 main 的队友·调用契约】（签名、返回、顺序都不能改，改了 logic 不认）
#
#   开局一次：
#     ls = logic.wave_start()                    # 建第一波的刷怪队列
#
#   每帧（顺序照抄）：
#     if not ls:                                 # 上一波刷完了
#         ls = logic.wave_start()                #   开下一波；所有波放完会返回 []
#     group = logic.wave(dt, ls)                 # 这一帧该刷哪批怪（list，可能空）
#     logic.shuaguai(group, enemies)             # 把这一批怪造进 enemies
#     money, player_life = logic.clean_up(enemies, bullets, money, player_life)
#                                                # 清尸体+发赏金+漏怪扣命
#
#   买到/升级时：
#     ok, money = logic.jianta(money, jzsc)      # ok=True 才 append 塔
#     money = logic.lvup(选中的那座塔, money)     # 单座塔升级，钱在这里扣，别再扣第二次
#     money = logic.jinhua(选中的那座塔, money, "paota")
#                                                # 2级远程塔 → 3级炮塔（花 paota=300）
#     money = logic.jinhua(选中的那座塔, money, "bingta")
#                                                # 2级远程塔 → 4级冰塔（花 bingta=500）
#
#   ⚠ 这三个函数都靠 return 把钱还回来，main 必须写 money = logic.xxx(...)，
#     漏了 = 钱没扣；自己再补一句 money -= 价格 = 扣两次。
#
#   注意返回值顺序：
#     clean_up 返回 (money, player_life)   ← 钱在前
#     jianta   返回 (ok, money)            ← 布尔在前
#   接反了不会报错，只会账目错乱，务必照抄。
# ============================================================

from settings import *        # 所有数值配置（waves/money/塔数值/路径点…）
from entities import enemy 
import math   # 波次要造怪，得把敌人类拿进来
import entities


# ---------------- 一、运行时状态（logic 自己记账） ----------------
# 这几个是"活数据"，跟 settings 里的配置不同：它们会随着时间变化。
# ⚠ 函数里要给它们赋值，必须先在函数内写 global，否则 Python 会另建一个局部变量。
spawn_timer = 0       # 距上次成批刷怪过了几秒（原 time2）
wavenumber = 0        # 已经放出去几波（0 = 一波都还没放过）
selected = None       # 选中的塔位【下标】；None = 没点中任何一个点
build_type = None     # 建造类型："jinzhan"=近战塔  "yancheng"=远程塔  None=没在建造
paused = False        # 暂停开关：False=在玩  True=暂停中（main 每帧读它）

# ---------------- 二、每帧结算类函数 ----------------

def clean_up(enemies, bullets, money, player_life):
    # 清理结算：每帧调一次，一件事都不能少——
    #   ① 血空的怪：发赏金、移出名单
    #   ② 走到终点的怪：扣玩家命、移出名单
    #   ③ 打中或超时的子弹：移出名单
    #
    # ⚠ money / player_life 是数字，传进来的是副本，改不到 main 那边，
    #   所以必须靠 return 把新值还回去，main 用 money, player_life = 接住。
    for e in enemies[:]:            # [:] 复制名单再遍历，边遍历边删原名单会跳怪
        if e.hp <= 0:               # 被打死了：
            money += kill_money     #   发赏金
            enemies.remove(e)       #   从名单划掉
        elif e.finish:              # 走完全程了（敌人自己把 finish 置成 True）：
            player_life -= e.damage #   扣它身上带的伤害值
            if player_life < 0:     #   生命最低扣到 0，别出现负数
                player_life = 0     #   main 用 player_life <= 0 判断 Game Over
            enemies.remove(e)       #   必须划掉，否则它每帧都在终点反复扣命

    for b in bullets[:]:            # 子弹用同样的方式清理
        if b.dead:                  # dead=True = 命中或超时
            bullets.remove(b)

    return money, player_life       # 钱在前、命在后（main 照这个顺序解包）


def lvup(t, money):
    # 升级一座塔：只管"钱够不够、扣多少"，塔的等级变化由塔自己的 levelup 做。
    #
    # 参数：
    #   t     = 要升级的那一座塔（单座对象，不是列表！main 传选中/点击的那座）
    #   money = 玩家现在的总金币
    # 返回：
    #   扣完钱之后剩下的金币（必须 return，main 用 money = logic.lvup(...) 接住）
    #
    # 【为什么要 isinstance 分开写两段】
    #   近战塔和远程塔是 entities 里两个不同的类，各有自己的价格表和属性名，
    #   得先问一句"这座塔是哪一类"，才知道该查哪张价格表。
    #   isinstance(x, 某个类) = "x 是这一类（或它的子类）的实例吗"，答 True/False。
    #   ⚠ 第二个参数必须是【类】（entities.tower_jinzhan），不能是列表、不能是实例。
    #
    # 【为什么先查 price，再让塔升级】
    #   价格表是按"当前等级"排的：jinzhanmoney[0]=升到1级的价格，[1]=升到2级的价格。
    #   塔一旦 levelup，level 就 +1 了，这时候再查价格表就会拿成【下一档】的价，多扣钱。
    #   所以必须：先用旧等级把 price 抄下来 → 再升级 → 扣刚才抄下的 price。
    #
    # 【为什么写 if t.levelup(money) == True 而不是 if t.levelup(money)】
    #   levelup 有三种返回：True（升成功）、False（钱不够）、None（理论上不该出现）。
    #   写成 == True 是三态里只认"明确成功"这一种，比直接 if 更保险。
    if isinstance(t,entities.tower_jinzhan):
        if t.level >= 2:            # 满级了：近战塔最高 2 级，再升会查表越界
            return money            # 原样退钱，什么都不做
        price = jinzhanmoney[t.level]   # 按【旧等级】查价，必须在 levelup 之前
        if t.levelup(money) == True:    # 塔自己判钱、自己 +1 级、自己重查属性表
            money -= price              # 真的升成功了，才扣钱
        return money                    # 没升成功也会走到这，钱一分不动
    elif isinstance(t,entities.tower_yuancheng):
        if t.level >= 2:            # 远程塔同样 0、1、2 三级封顶（3 级是进化后的形态）
            return money
        price = yuanchengmoney[t.level]
        if t.levelup(money) == True:
            money -= price
        return money
    return  money                   # 传进来的既不是近战也不是远程：不认识，退钱走人


def jinhua(t,money,way):
    # 远程塔进化：把一座【2级远程塔】变成【3级炮塔】或【4级冰塔】。
    #   炮塔：子弹命中后炸一片（范围伤害）
    #   冰塔：子弹命中后范围内的怪减速 3 秒
    #
    # 参数：
    #   t     = 要进化的那一座塔（单座对象。main 只传"当前选中/点中的那一座"，
    #           所以不会出现"按一下全部进化"——这个函数从头到尾只碰 t 这一个对象）
    #   money = 玩家现在的总金币
    #   way   = 进化方向，用字符串区分：
    #           "paota"  进化成炮塔（花 300，2级 → 3级）
    #           "bingta" 进化成冰塔（花 500，2级 → 4级）
    #           （way 就是"走哪条分支"的意思，改了它就走 if / elif 的另一个口子）
    #           拼错成别的字符串不会报错，只是什么都不发生（钱原样退回）。
    # 返回：
    #   扣完钱之后剩下的金币
    #
    # 【三道门槛，任何一道不过就原样退钱，塔一点不动】
    #   ① 不是远程塔        → 近战塔没有进化形态，直接走人
    #   ② 不是 2 级         → 1 级太早、3/4 级已经进化过了，都不该再进
    #   ③ 钱不够 paota/bingta → 扣不起就不进化
    #
    # 【isinstance 在这里的作用】
    #   近战塔和远程塔是两个不同的类。t 传进来时不知道是哪一类，
    #   用 isinstance 问一句"你是远程塔吗"，不是就 return。
    #   ⚠ 第二参数必须写【类】：entities.tower_yuancheng。
    #     写成 yctowers（那是 main 里的列表）会 TypeError：isinstance() arg 2 must be a type。
    #
    # 【为什么每道门槛都 return money 而不是 break】
    #   这是普通函数，不是循环，没有 break 可跳。想"前面结束、不走后面"，
    #   唯一的办法就是 return——提前把结果交出去，函数立刻收工。
    #   （之前误用 break 会报 SyntaxError，或者写在别的地方一下把全场的塔都进化了）
    # 【v3.14 重构】支持 5 条进化路线：
    #   近战塔(2级) → leita雷塔(3) / fengta风塔(4)
    #   远程塔(2级) → paota炮塔(3) / bingta冰塔(4)
    #   炮塔(3级)   → huota火塔(5)         ← 唯一"二层进化"
    # 用一张表描述所有路线，避免写 5 段几乎一样的 if（复制粘贴最容易漏改）。

    # way → (目标等级, 花费, 塔类型, 射程表, 攻速表, 伤害表)
    ROUTES = {
        "leita":  (3, leita,  entities.tower_jinzhan,   attack_r_jz, attack_rate_jinzhan,   damage_jinzhan),
        "fengta": (4, fengta, entities.tower_jinzhan,   attack_r_jz, attack_rate_jinzhan,   damage_jinzhan),
        "paota":  (3, paota,  entities.tower_yuancheng, attack_r,    attack_rate_yuancheng, damage_yuancheng),
        "bingta": (4, bingta, entities.tower_yuancheng, attack_r,    attack_rate_yuancheng, damage_yuancheng),
        "huota":  (5, huota,  entities.tower_yuancheng, attack_r,    attack_rate_yuancheng, damage_yuancheng),
    }
    if way not in ROUTES:
        return money                    # way 拼错：什么都不做
    tgt_lv, cost, tower_cls, rs, rates, dmg = ROUTES[way]

    if not isinstance(t, tower_cls):
        return money                    # ① 塔的类型不对（近战线走远程进化）：不进
    # ② 前置等级校验：
    #    huota 必须从 3 级炮塔进化；其余四条必须从 2 级进化。
    need_lv = 3 if way == "huota" else 2
    if t.level != need_lv:
        return money
    if money < cost:
        return money                    # ③ 钱不够：不进

    t.level = tgt_lv                    # 直接设成目标等级（冰塔/风塔是跳号，+=1 会错）
    t.attack_r = rs[tgt_lv]             # 按新等级重查三张数值表
    t.attack_rate = rates[tgt_lv]
    t.damage = dmg[tgt_lv]
    money -= cost
    return money






# ---------------- 三、波次类函数 ----------------

def wave_start():
    # 开一波：按 settings.waves 里的配方，把这一波摊平成"刷怪队列"。
    # 返回队列 ls，同时把 wavenumber +1（表示这一波已经发过了）。
    #
    # 用法（main 里）：
    #     if not ls:                    # 队列空了 = 上一波刷完了
    #         ls = logic.wave_start()   # 开下一波
    #
    # 所有波都放完了会返回 []，main 的 if not ls 会一直成立，
    # 但不会再有任何新怪——这就是"关卡打完了"。
    global wavenumber
    if wavenumber >= len(waves):     # 波次用光了：没得发
        return []

    ls = []
    for speed, hp, damage, shuliang in waves[wavenumber]:
        # 配方 (速度, 血量, 漏怪伤害, 数量) → 数量只展开成这么多个条目
        # 列表乘数字 = 复制 N 份，比循环 append 短
        ls += [(speed, hp, damage)] * shuliang
    wavenumber += 1                  # 这一波已经进了队列，下次要下一波
    return ls


def wave(dt, ls):
    # 刷怪节拍：每帧调一次，攒够 chongsheng 秒就从队列里取一批，返回这批的参数。
    # 返回的是 list：里面每个元素是 (速度, 血量, 伤害)，一次可能有 1 只也可能 5 只。
    # 没到点、或者队列空了 → 返回 []（空列表当布尔值就是 False，main 写 if group: 判断）。
    #
    # ⚠ 这里只负责"什么时候刷、刷哪几只"，不负责造对象，也不负责推进波次——
    #   推进波次由 wave_start() 负责，两件事分开才不会打架。
    global spawn_timer
    if not ls:                       # 队列空着就不计时，避免空转
        spawn_timer = 0
        return []

    spawn_timer += dt
    if spawn_timer < chongsheng:     # 还没到刷怪间隔
        return []

    spawn_timer -= chongsheng        # 扣掉一个周期（不是归零：多出来的零头留给下一批）
    n = min(once_number, len(ls))    # 一次刷几只；队尾不足就有几只刷几只
    group = ls[:n]                   # 取前 n 个 → 这是"送货单"（副本）
    del ls[:n]                       # 从真队列里删掉这 n 个，不然会被反复刷
    return group


def shuaguai(group, enemies):
    # 把一批怪真正造出来，塞进 main 的 enemies 列表。
    # group 里每个元素是 (速度, 血量, 伤害)：
    #   伤害 = 这只怪漏到终点时扣玩家几条命（clean_up 里用到）。
    # 第四个参数 0 是出生路径点下标（0 = 起点，屏幕外左侧）。
    for speed, hp, damage in group:
        enemies.append(enemy(speed, hp, damage, 0))

def gameover(player_life):
    # 输的判定：生命扣到 0 就是输了。
    # 每帧在 clean_up 之后调一次（命是 clean_up 扣的），返回 True 就跳出主循环。
    #
    # 为什么直接 return 比较表达式，而不写成 if + 赋值？
    #   player_life <= 0 这个表达式【本身就是】True 或 False，
    #   绕一圈写 if 反而容易漏掉"命还够"的那条出口（漏了就是 UnboundLocalError）。
    #   能一句话表达的判断，就别分两步。
    return player_life <= 0


def win(ls, enemies):
    # 通关判定：刷怪队列空了 且 场上没怪了 = 四波全放完并且清场了。
    #   ls      = main 里那个没刷完的怪队列（要当参数传进来，logic 拿不到 main 的局部变量）
    #   enemies = 场上活着的怪
    #
    # ⚠ main 里必须放在【开下一波之后】再判：
    #      if not ls: ls = logic.wave_start()   ← 先补队列
    #      ...
    #      if logic.win(ls, enemies): ...        ← 再判
    #   放前面的话，开局第一帧 ls 空、enemies 也空，会直接判定"通关"。
    #
    # ⚠ 另外要跟 gameover 排先后：gameover 在前面用 if、win 用 elif（输优先）。
    #   不然同一帧生命归零+场上清空时，会出现"命都没了却算通关"。
    return not ls and not enemies



# ---------------- 三、塔位与建造（固定点选点建塔） ----------------
#
# 【为什么用"固定点位"而不是随便建】
#   地图上只有 settings.build_slots 里这 8 个点能建塔，坐标写死在配置里。
#   好处：平衡好调（改一行坐标就行）、不会建到路中间挡怪、省掉"能不能放这里"的碰撞检测。
#   代价：玩家没有随便放的自由，只能在这几个点上做取舍。
#
# 【状态怎么流转】
#   按 1 / 2   → xuanze("jinzhan" / "yancheng")   → build_type 记住塔种
#   点鼠标     → select_slot(逻辑坐标)            → selected 记住塔位下标
#   按建塔键   → jianta(money, jztowers, yctowers, selected)
#                                                  → 塔进列表、钱扣掉、两个状态清空
#   按 U 升级  → t = locate(selected, ...)         → 再交给 lvup(t, money)
#
# 【坐标必踩的坑】
#   select_slot 收的是【逻辑坐标】（地图原始 2042×972 那一套）。
#   main 里必须先把鼠标坐标 ÷ SCALE 再传进来；忘了除就是拿 1280 的屏幕坐标
#   去对 2042 的地图坐标，表现是"点哪儿都没反应"，而且不报错。


def select_slot(mx, my):
    """判断鼠标点在哪一格。返回塔位【下标】，没点中任何一个就返回 None。

    参数 mx, my 必须已经是【逻辑坐标】（main 里 = 鼠标屏幕坐标 / SCALE）。

    【为什么一进来先清成 None】
      上一次点了 3 号位，这一次点空地——不清的话 selected 还留着 3，
      接着按建塔就会建到 3 号位上去。凡是"这一下说了算"的函数，都该先归零。

    【为什么存下标，不存坐标】
      (101, 227) 这种元组拿去调 lvup / jinhua，会被里面的 isinstance 全部挡掉
      （那两个函数要的是塔【对象】），而且不报错、只是静默退钱，特别难查。
      整数下标一个顶三个：查坐标 build_slots[i]、查塔 locate(i, ...)、判空 is None。

    【为什么用 hypot <= r_s】
      hypot(dx, dy) = 斜边 = 两点直线距离；距离 <= 半径 就是这个点在圈里。
      也可以写 (mx-sx)**2 + (my-sy)**2 <= r_s**2，两边都不开根号，效果完全一样。
    """
    global selected              # 函数里要改模块级的 selected，必须声明
    selected = None              # 先归零：这一次点击说了算

    for i in range(len(build_slots)):
        sx, sy = build_slots[i]
        if math.hypot(mx - sx, my - sy) <= r_s:
            selected = i         # 记【第几个】，不是坐标
            break                # 点位最小间距 266，远大于 r_s，不可能同时点中两个

    return selected


def locate(i, jztowers, yctowers):
    """第 i 号塔位上的那座塔；空着、或 i 是 None，就返回 None。

    【为什么不需要另存一张"占用表"】
      塔建出来时坐标就写死成塔位的坐标，所以"位子有没有塔"是可以【算】出来的：
      看有没有哪座塔的坐标等于这个位子的坐标。跟叉车位一样——不用登记本，
      看那个车位上有没有车就行。另存 occupied = [False]*8 反而危险：
      卖塔时忘了把对应格改回来，那个位子就永久锁死，白白少一个可建点。

    【谁在用它】
      ① shifou_zhanyong 拿它判断"能不能在这建"（只关心有没有）
      ② main 里按升级键，拿它从下标反查出塔对象（关心是谁）

    【为什么是 < 1 而不是 == 0】
      塔坐标就是从 build_slots[i] 取的同一个值，理论上差 0。
      但浮点数别用 == 硬比：以后塔坐标只要经过一次运算（呼吸动画、拖动预览），
      相等就再也不成立，位子会"永远空着"，能无限叠塔。留 1 像素余量最稳。
    """
    if i == None:                        # main 可能直接把 selected 传进来，可能是 None
        return None
    sx, sy = build_slots[i]
    for t in jztowers + yctowers:        # 两个列表拼成一个临时表，一次遍历完
        if math.hypot(t.x - sx, t.y - sy) < 1:
            return t                     # 找到了，就是这座塔
    return None                          # 遍历完都没找到 = 这个位子空着


def shifou_zhanyong(i, jztowers, yctowers):
    """第 i 号塔位被占了没有：有塔 True，空着 False。

    【为什么只有一行】
      判定逻辑只写一份（在 locate 里），这里只是换个回报方式：
      "找到塔了" → True，"没找到" → False。两处各写一遍循环，
      以后条件一改就得改两个地方，迟早不一致——那种 bug 查起来最费劲。
    """
    return locate(i, jztowers, yctowers) != None


def zanting():
    """暂停 / 继续 来回切换，返回【切换之后】的状态（True = 暂停中）。

    这是分工表里"暂停状态切换"那一项的实现。注意边界：
      逻辑层只负责这个开关和翻转动作，【不读键盘、不画遮罩】——那两件归 main。

    main 里的分工：
        按 P      → logic.zanting()                 一行搞定，不用自己判断当前是暂停还是继续
        每帧更新  → if not logic.paused: ...         整段 update 包在里面，时间才不推进
        画遮罩    → if logic.paused: 画半透明层

    【为什么暂停不需要 logic 里做别的改动】
      怪、塔、子弹的时间都只靠 main 喂进去的 dt 推进；不喂，它们自然就不动。
      所以"暂停"在逻辑层的全部代价就是这一个布尔值。
    """
    global paused
    paused = not paused
    return paused


def jianta(money, jztowers, yctowers, i):
    """在选中的塔位上建一座塔。返回 (ok, money)。

    参数：
        money       玩家当前金币
        jztowers    近战塔列表（main 的局部变量，logic 拿不到，必须传进来）
        yctowers    远程塔列表
        i           建在第几号塔位（一般就是 selected）

    返回：
        (True,  扣完钱剩下的金币)   真的建了
        (False, 原封不动的金币)     四道门槛任意一道没过

    ⚠ 【每个出口都必须返回两个值】顺序都是 (布尔, 数字)。
      少写一个 return，函数就会掉到末尾返回 None，
      调用方 ok, money = ... 立刻报 TypeError: cannot unpack non-iterable NoneType。
      这是这套代码最容易踩的坑：失败的分支太多，忘了哪个就静默崩。

    ⚠ 【钱必须在 append 之前判】
      否则"钱不够也把塔造出来"，玩家 10 块钱能刷满 8 座塔，金币还能扣成负数。

    【四道门槛，顺序有讲究】
      ① 没选塔种 / 没选塔位   → 退
      ② 这个位子已经有塔      → 退
      ③ 钱不够                → 退
      ④ 塔种字符串不认识      → 退
      四道全过，才扣钱、造塔。
    """
    global build_type, selected       # 两个都要写：函数里都要重新赋值

    # ---- 门槛①：状态不全（没选塔种，或者没选塔位） ----
    if selected == None or build_type == None:
        return False, money

    # ---- 门槛②：位子上已经有塔 ----
    if shifou_zhanyong(i, jztowers, yctowers) == True:
        return False, money

    sx, sy = build_slots[i]

    # ---- 门槛③④ + 建造：两条支路各用各的价格 ----
    if build_type == "jinzhan":
        if money >= jzsc:                 # 近战价 jzsc
            money -= jzsc
            selected = None               # 建完松开位子，防连点叠塔
        else:
            return False, money           # 钱不够：一分不扣，塔也不造
        jztowers.append(entities.tower_jinzhan(0, sx, sy))

    elif build_type == "yancheng":
        if money >= ycsc:                 # 远程价 ycsc —— 这里千万别抄成 jzsc
            money -= ycsc
            selected = None
        else:
            return False, money
        yctowers.append(entities.tower_yuancheng(0, sx, sy))

    else:
        # build_type 是第三种字符串（比如把 "yancheng" 打成 "yuancheng"）
        return False, money

    build_type = None                     # 建完取消建造模式：一次只能建一座
    return True, money                    # 唯一走得到的成功出口


def xuanze(way):
    """切换建造类型；再按同一个键 = 取消建造模式。返回切换后的类型。

    way 只认两个字符串，和 jianta 里的分支一一对应：
        "jinzhan"   近战塔（花 jzsc）
        "yancheng"  远程塔（花 ycsc）

    ⚠ 拼成第三个字符串不会报错，只会让 jianta 走进"类型不认识"那一支，
      表现是"点了没反应、钱也没扣"。所以 main 里的按键映射必须和这里逐字一致。

    【为什么建造类型是"状态"而不是每次建塔传个参数】
      它是玩家选出来、要跨帧记住的东西：这一帧选塔种，下一帧才去点位置。
      只在那一瞬间用一下的才叫参数（鼠标坐标、按键值）；要活好几帧的叫状态。
      状态放 logic、只留一个入口能改它，非法值就无处可藏。
    """
    global build_type
    if build_type == way:
        build_type = None                 # 再按一次同一个键 = 取消
    else:
        build_type = way
    return build_type                     # 返回切换结果，main 可以拿它高亮当前按钮
