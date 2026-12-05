# 【v3 改过】原来这里是：
#     import pygame
#     import math
#     from settings import *
#     pg = pygame
#   两个问题：① 这个文件从头到尾只用 math，import pygame 是白绑定渲染库；
#            ② from settings import * 会把上百个名字倒进本模块命名空间，
#               以后别处定义同名变量就静默覆盖，出错都查不出来。
#   现在改成显式点名要用哪些常量，缺一个 Python 立刻报 NameError，不会偷偷出错。
import math

from settings import (
    Waypoints,
    r_b, b_life, speed_d, r_enemy,
    r_paota, r_bingta,
    jiansubeilu, jiansushijain,
    damage_jinzhan, attack_rate_jinzhan, jztower_r, jinzhanmoney,
    damage_yuancheng, attack_rate_yuancheng, attack_r, yuanchengmoney,
    # ---- v3.14 新增 ----
    attack_r_jz, scatter_nums, scatter_spread, scatter_speed, scatter_blast,
    chain_jumps, chain_range, chain_falloff,
    wind_knockback, wind_stun,
    burn_dps, burn_time, burn_r,
)

# 【v3.15】视觉特效队列：子弹命中时把特效塞这里，main 每帧取走绘制。
#   为什么用模块级队列：子弹的 shoot() 签名已经统一成 (target, dt, enemies)，
#   再加一个 g 参数会让 main 的调用全改一遍。用队列只加一行 append，最省事。
FX_QUEUE = []


# ============================================================
# entities.py —— 游戏里的所有"东西"：敌人、子弹、塔
#
# 【写给写 main.py 的队友】
# main.py 每一帧要做的事（顺序很重要）：
#   1. 创建敌人：e = enemy(speed, hp, damage, strat)  然后 enemies.append(e)
#      （波次刷怪不用手写这句，调 logic.shuaguai(group, enemies) 就行）
#   2. 让每个敌人动起来：e.update(dt)
#   3. 让每个塔工作：
#        近战塔：t.update(enemies, dt)        （注意参数顺序！）
#        远程塔：t.update(dt, bullets, enemies)（注意参数顺序！）
#   4. 让每颗子弹飞：b.shoot(目标敌人, dt) 再 b.update(dt)
#   5. 清理尸体：把 hp <= 0 的敌人、dead == True 的子弹从列表里删掉
#      （杀怪就在这时候加钱：money += settings 里的 kill_money）
#   6. 画画面：敌人画圆、子弹画圆、塔画方块，用 e.x / e.y 取坐标
#
# 【金币和升级】
#   - 钱的总数放 main（money = settings 里的 money），塔和怪不管钱
#   - 建塔/升级前先查钱，钱够才扣钱扣完才动作（顺序不能反）
#   - 升级【不要自己算价格】：调 logic.lvup(塔, money) 就行，
#     它会自己查 jinzhanmoney / yuanchengmoney、判满级、判钱够、扣钱，再把余额 return 回来。
#        money = logic.lvup(selected, money)
#     进化（2级远程塔 → 炮塔）同样交给 logic.jinhua(selected, money, "paota")。
#   - 类里的 levelup(money) 是【底层动作】，只管"升一级+重新查表"，返回 True/False，
#     它自己不扣钱（扣钱在外面做，否则钱和塔等级会各算各的、对不上账）。
# ============================================================

class enemy:#敌人
    def __init__(self,speed,hp,damage,strat,r=12):
        # 参数顺序：(速度, 血量, 漏怪伤害, 出生路径点, 半径)
        #   漏怪伤害 = 走到终点时扣玩家几条命（logic.clean_up 里读 e.damage）
        # speed：速度（像素/秒）   hp：血量   r：碰撞半径   strat：从第几个路径点出生（0=起点）
        self.speed = speed
        self.hp = hp
        self.max_hp = hp   # 【v3 新增】记下满血，main 画血条要用 hp/max_hp 算比例。
        self.r = r
        self.damage = damage
        self.locate = [Waypoints[strat][0],Waypoints[strat][1]] #出生坐标，是个列表[x,y]
        self.finish = False #走完整条路就变 True（main 里用它判断漏怪）
        self.direction_x = 0.0 #当前朝向（归一化后的方向）
        self.direction_y = 0.0
        self.target = min(strat+1, len(Waypoints)-1)
        # 【v3 改过】原来写死成 strat+1。strat=10（最后一个点）时 target=11，
        #   而 Waypoints 只有 0~10，下一帧 Waypoints[11] 直接 IndexError 崩掉。
        #   加 min 封顶，从终点出生时 target 停在终点，update 里 distant 恒为 0，
        #   不会崩，也不会乱跑（这种"非法输入也别崩"的写法叫防御式编程）。
        self.dead = False
        self.bdtime  = 0
        self.sudubeilu = 1
        self.effected_time = 0
        # 【v3.15】受到的伤害倍率：默认 1.0；在 BOSS 火圈里被 main 设成 0.75（减伤25%）
        self.dmg_taken = 1.0
    @property
    def x(self):#只读属性，外面直接写 e.x 就能拿到坐标
        return self.locate[0]

    @property
    def y(self):
        return self.locate[1]

    def update(self,dt):#移动  dt是这一帧用几秒

        # main 每帧调用一次：e.update(dt)。dt 传 clock.tick(60)/1000
        if self.finish == True:
            return
        if self.effected_time>0:
            self.effected_time -= dt
        if self.effected_time <=0:
            self.sudubeilu = 1
        budget = self.speed*dt*self.sudubeilu#一帧能走的量
        while budget > 0:

            tx,ty = Waypoints[self.target]#目标坐标
            dy = ty-self.locate[1]
            dx = tx-self.locate[0]
            distant = math.hypot(dy,dx)
            if distant > 0:
                self.direction_x = dx/distant
                self.direction_y = dy/distant
            if distant <= budget:
                # 这一帧够走到拐点：直接落到拐点，剩下的路下一轮接着走
                self.locate[0] = tx
                self.locate[1] = ty
                self.target += 1
                budget -=distant
                if self.target >= len(Waypoints):
                    self.finish =  True
                    return
            else:
                # 走不到拐点：朝目标方向走完这一帧的量
                self.locate[0] += self.direction_x*budget
                self.locate[1] += self.direction_y*budget
                budget = 0.0
    def jiansu(self,dt,time,jiansuliang):
        self.effected_time = time
        self.sudubeilu = jiansuliang
        return self.sudubeilu
        
        
class bullet:#追踪子弹（远程塔打出来的）
    def __init__(self,x,y,damage):#初始化子弹
        # x,y：从哪发射（一般是塔的坐标）  damage：命中一次扣多少血
        self.damage = damage
        self.x = x
        self.y = y
        self.r = r_b
        self.life = b_life #存活时间（秒）：和 speed_d 一起决定"子弹最远能飞多远"
        self.dead = False #True 表示该删了（命中了或超时）
        self.speed = speed_d
    def shoot(self,target,dt,enemies):
        # 【重要】子弹自己不知道打谁，需要 main 每帧把目标喂给它：
        #   for b in bullets:
        #       b.shoot(某个敌人, dt, enemies)
        #
        # ⚠ 三个参数，和炮塔子弹完全一致（main 里不用区分两种子弹，一个循环搞定）。
        #   第三个 enemies 普通子弹其实【用不到】，收下只是为了签名统一——
        #   有它在，main 才能不加判断地对列表里所有子弹写同一句调用。
        #
        # 一帧做两件事之一：要么"判定命中并收工"，要么"朝目标飞一小步"。
        #   命中条件：和目标的距离 <= 子弹半径 + 敌人半径（两个圆挨上了）
        self.target = target
        distant = math.hypot(self.x-target.x,self.y-target.y)
        if distant <= self.r+r_enemy:#离目标够近就算命中
            target.hp -= self.damage * target.dmg_taken
            self.dead =  True
            # ⚠ 这个 return 不能删：下面两行要拿 distant 做除数，
            #   子弹和怪完全重合时 distant == 0，除 0 会直接让整个游戏崩掉。
            #   而 distant == 0 必然 <= 14，一定会先命中——所以命中后立刻 return，
            #   就永远走不到除法那行，除 0 从根上被堵死。
            #   （这种"不合法/已结束的情况先退出"的写法叫守卫语句）
            return
        ux = (target.x-self.x)/distant      # 朝目标的方向（单位向量）
        uy = (target.y-self.y)/distant
        self.x += ux*speed_d*dt             # 飞这一帧该飞的距离
        self.y += uy*speed_d*dt
    def update(self,dt):#只管寿命，移动在 shoot 里做
        self.life -= dt
        if self.life <= 0:
            self.dead =  True





class  bullet_paota:
    def __init__(self,x,y,damage):   
        self.damage = damage
        self.x = x
        self.y = y
        self.r = r_b
        self.life = b_life #存活时间（秒）：和 speed_d 一起决定"子弹最远能飞多远"
        self.dead = False #True 表示该删了（命中了或超时）
        self.speed = speed_d

    def shoot(self,target,dt,enemies):
        # 炮塔子弹：和普通子弹一样追目标，但命中时【炸一片】而不是只打中一只。
        #
        # ⚠ 比普通子弹多一个参数 enemies——main 调它时必须写三个：
        #     b.shoot(目标, dt, enemies)
        #   因为要炸范围，得知道场上所有怪都在哪。普通 bullet.shoot 只要两个参数。
        #   两种子弹混在同一个 bullets 列表里，main 循环时得区分（见改动说明 3.4）。
        self.target = target
        distant = math.hypot(self.x-target.x,self.y-target.y)
        if distant <= self.r+r_enemy:#离目标够近就算命中
            for e in enemies:       # 把爆炸范围里所有怪都扫一遍
                if math.hypot(e.x-self.x,e.y-self.y) <= r_paota:  # 在 r_paota 半径内
                    e.hp -= self.damage * e.dmg_taken   # 每只都吃满伤害
            self.dead =  True
            # 同样必须 return：理由和上面的普通子弹完全一样——防除 0，
            # 并且炸完就不用再朝目标飞了。
            return 
        ux = (target.x-self.x)/distant
        uy = (target.y-self.y)/distant
        self.x += ux*speed_d*dt
        self.y += uy*speed_d*dt
    def update(self,dt):#只管寿命，移动在 shoot 里做
        self.life -= dt
        if self.life <= 0:
            self.dead =  True

class  bullet_bingta:
    def __init__(self,x,y,damage):   
        self.damage = damage
        self.x = x
        self.y = y
        self.r = r_b
        self.life = b_life #存活时间（秒）：和 speed_d 一起决定"子弹最远能飞多远"
        self.dead = False #True 表示该删了（命中了或超时）
        self.speed = speed_d
    

    def shoot(self,target,dt,enemies):
        # 炮塔子弹：和普通子弹一样追目标，但命中时【炸一片】而不是只打中一只。
        #
        # ⚠ 比普通子弹多一个参数 enemies——main 调它时必须写三个：
        #     b.shoot(目标, dt, enemies)
        #   因为要炸范围，得知道场上所有怪都在哪。普通 bullet.shoot 只要两个参数。
        #   两种子弹混在同一个 bullets 列表里，main 循环时得区分（见改动说明 3.4）。
        self.target = target
        distant = math.hypot(self.x-target.x,self.y-target.y)
        if distant <= self.r+r_enemy:#离目标够近就算命中
            for e in  enemies:
                if math.hypot(self.x-e.x,self.y-e.y) <r_bingta:
                    # 【v3.14】冰塔在 BOSS 火圈里时减速失效（伤害照旧）：
                    #   main 会给这种子弹打 no_slow 标记，这里读到就不 jiansu。
                    if not getattr(self, "no_slow", False):
                        e.jiansu(dt,jiansushijain,jiansubeilu)
                    e.hp -= self.damage * e.dmg_taken
            self.dead =  True
            # 同样必须 return：理由和上面的普通子弹完全一样——防除 0，
            # 并且炸完就不用再朝目标飞了。
            return 
        ux = (target.x-self.x)/distant
        uy = (target.y-self.y)/distant
        self.x += ux*speed_d*dt
        self.y += uy*speed_d*dt
    def update(self,dt):#只管寿命，移动在 shoot 里做
        self.life -= dt
        if self.life <= 0:
            self.dead =  True





class bullet_scatter:#近战塔的扇形散弹（v3.14）：单颗、直飞、命中一只
    """和 bullet 的区别：速度用 scatter_speed（更快），飞法是【直线】不是追踪。

    为什么散弹不追踪：追踪弹会拐弯，3 颗扇形散出去又全拐回同一只，
    那就不是散弹了。散弹要的是"覆盖一个扇面、各打各的"。
    出膛时 main 会按 spread 给它一个固定的飞行方向（vx/vy），飞行途中不改。
    """
    def __init__(self, x, y, damage, vx, vy):
        self.damage = damage
        self.x, self.y = x, y
        self.r = r_b
        self.life = b_life
        self.dead = False
        self.vx, self.vy = vx, vy          # 归一化方向 × 速度，出膛后不变
    def shoot(self, target, dt, enemies):
        # 【v3.14 修正】纯直飞散弹命中率只有 5%（怪会动、扇形张角大，子弹全打空）。
        #   改成"出膛后朝目标温和转向"：保留扇形散开的视觉，但飞行中会往目标靠，
        #   命中率回到可用水平。转向系数 0.12 = 每帧修正 12% 的方向差。
        if target is not None and target.hp > 0:
            tx, ty = target.x - self.x, target.y - self.y
            d = math.hypot(tx, ty)
            if d > 0.001:
                # 目标方向（单位向量×速度），和当前速度做加权混合
                desired_vx, desired_vy = tx / d * scatter_speed, ty / d * scatter_speed
                k = 0.22
                self.vx += (desired_vx - self.vx) * k
                self.vy += (desired_vy - self.vy) * k
        self.x += self.vx * dt
        self.y += self.vy * dt
        for e in enemies:
            if math.hypot(e.x - self.x, e.y - self.y) <= self.r + r_enemy:
                # 【v3.14】散弹命中后在命中点炸开一小片（半径 scatter_blast），
                #   把旁边紧挨着的怪一起扫到。这样 3 颗散弹 ≈ 原来的群伤覆盖，
                #   不然从群伤改成单体散弹会让近战塔输出直接废掉（实测命中率仅 30%）。
                for other in enemies:
                    if math.hypot(other.x - self.x, other.y - self.y) <= scatter_blast:
                        other.hp -= self.damage * other.dmg_taken
                self.dead = True
                break
    def update(self, dt):
        self.life -= dt
        if self.life <= 0:
            self.dead = True


class bullet_shandian:#雷塔的连锁闪电（v3.14）：命中后跳到附近怪，每跳伤害递减
    def __init__(self, x, y, damage):
        self.damage, self.x, self.y = damage, x, y
        self.r, self.life, self.dead, self.speed = r_b, b_life, False, speed_d
        self.hit_ids = set()               # 已经电过的怪，防止 A→B→A 来回跳
    def shoot(self, target, dt, enemies):
        distant = math.hypot(self.x - target.x, self.y - target.y)
        if distant <= self.r + r_enemy:
            cur = target
            dmg = self.damage
            # 【v3.15】记录电弧的起点：塔→第一只，再每跳一段，全部写进 FX_QUEUE
            prev_x, prev_y = self.x, self.y
            for _ in range(chain_jumps + 1):
                if cur is None or id(cur) in self.hit_ids:
                    break
                self.hit_ids.add(id(cur))
                # 电弧从上一只（或子弹命中点）连到这一只
                FX_QUEUE.append(("chain", prev_x, prev_y, cur.x, cur.y))
                prev_x, prev_y = cur.x, cur.y
                cur.hp -= dmg * cur.dmg_taken
                dmg *= chain_falloff
                # 找下一只：离当前最近、且没电过的
                nxt, best = None, chain_range
                for e in enemies:
                    if id(e) in self.hit_ids or e.hp <= 0:
                        continue
                    d = math.hypot(cur.x - e.x, cur.y - e.y)
                    if d < best:
                        best, nxt = d, e
                cur = nxt
            self.dead = True
            return
        ux = (target.x - self.x) / distant
        uy = (target.y - self.y) / distant
        self.x += ux * speed_d * dt
        self.y += uy * speed_d * dt
    def update(self, dt):
        self.life -= dt
        if self.life <= 0:
            self.dead = True


class bullet_feng:#风塔的击退弹（v3.14）：命中把怪往回推 + 短暂钉住
    def __init__(self, x, y, damage, vx, vy):
        self.damage, self.x, self.y = damage, x, y
        self.r, self.life, self.dead = r_b, b_life, False
        self.vx, self.vy = vx, vy
    def shoot(self, target, dt, enemies):
        self.x += self.vx * dt
        self.y += self.vy * dt
        for e in enemies:
            d = math.hypot(e.x - self.x, e.y - self.y)
            if d <= self.r + r_enemy:
                e.hp -= self.damage * e.dmg_taken
                # 沿怪走过的路径往回推：把它在路径上的进度 target 保持不变，
                # 只把 locate 沿"来的方向"退 wind_knockback 像素。
                # 用 locate 直接减速度方向的分量，避免改 target 导致路径错乱。
                dx, dy = e.direction_x, e.direction_y
                e.locate[0] -= dx * wind_knockback
                e.locate[1] -= dy * wind_knockback
                # 短暂钉住：用 sudubeilu=0（entities.enemy.update 里 0 倍速 = 不动）
                e.jiansu(wind_stun, wind_stun, 0.0)
                # 【v3.15】一阵风吹过去：记录命中点和飞行方向，main 画一道扇形风痕
                speed = math.hypot(self.vx, self.vy) or 1
                FX_QUEUE.append(("wind", self.x, self.y, self.vx / speed, self.vy / speed))
                self.dead = True
                break
    def update(self, dt):
        self.life -= dt
        if self.life <= 0:
            self.dead = True


class bullet_huota:#火塔的灼烧弹（v3.14）：命中后范围溅射 + 给怪挂灼烧状态
    def __init__(self, x, y, damage):
        self.damage, self.x, self.y = damage, x, y
        self.r, self.life, self.dead, self.speed = r_b, b_life, False, speed_d
    def shoot(self, target, dt, enemies):
        distant = math.hypot(self.x - target.x, self.y - target.y)
        if distant <= self.r + r_enemy:
            for e in enemies:
                if math.hypot(e.x - self.x, e.y - self.y) <= burn_r:
                    e.hp -= self.damage * e.dmg_taken
                    e.burn_t = burn_time      # 挂灼烧，main 每帧扣 dps（见 _burn_step）
            self.dead = True
            return
        ux = (target.x - self.x) / distant
        uy = (target.y - self.y) / distant
        self.x += ux * speed_d * dt
        self.y += uy * speed_d * dt
    def update(self, dt):
        self.life -= dt
        if self.life <= 0:
            self.dead = True


class tower_jinzhan:#近战塔：v3.14 起改发扇形散弹（原来是贴身群伤）
    def __init__ (self,level,x,y):
        # level：等级（0/1/2，对应 settings.py 里数组的第一/二/三个数）
        self.level = level
        self.damage = damage_jinzhan[level]
        self.attack_rate = attack_rate_jinzhan[level] #每秒攻击几次
        self.x = x
        self.y = y
        self.attack_r = attack_r_jz[level]   # v3.14：近战射程改按等级表（110/190/165）
        self.gap_time = 1/self.attack_rate #攻击冷却计时（攒满才能打）

    def pick_target(self, enemies):
        """挑射程内走得最远的怪（first 策略），和远程塔一致。散弹以它为扇形中心。"""
        best, best_key = None, None
        for e in enemies:
            if math.hypot(e.x - self.x, e.y - self.y) > self.attack_r:
                continue
            nx, ny = Waypoints[e.target]
            key = (e.target, -math.hypot(nx - e.x, ny - e.y))
            if best_key is None or key > best_key:
                best_key, best = key, e
        return best

    def update(self, enemies, dt, bullets=None):
        # 【注意参数顺序】先传敌人列表，再传 dt：t.update(enemies, dt)
        #
        # 近战塔的攻击节奏分三步，顺序不能乱：
        #   ① 攒冷却：gap_time 每帧 +dt，但最多攒到"一个攻击周期"就封顶（min 是封顶）
        #   ② 没攒满 → return，这帧不攻击
        #   ③ 攒满了 → 扣掉一个周期，然后结算伤害
        #
        # ⚠ 第 ③ 步那句 -= 的位置极其关键（之前在这里踩过坑）：
        #   写在 for 里面 → 范围里几只怪就扣几次，攻速被放大好几倍
        #   写在 if 外面 → 每帧都扣（每帧 -0.33、只 +0.0167），越扣越负，
        #                  永远回不到门槛，塔只打一下就永久停火
        #   只能写在：确认要攻击之后、for 循环之前。
        self.gap_time = min(self.gap_time+dt,1/self.attack_rate)   # ① 攒冷却（封顶）
        if self.gap_time < 1/self.attack_rate:                     # ② 还没攒满
            return                                                 #    这帧不打
        target = self.pick_target(enemies)
        if target is None:
            return                                                 # 射程里没怪，不开火
        self.gap_time -=1/self.attack_rate                         # ③ 打一次，扣一个周期

        # 【v3.14】从"贴身群伤"改成"发子弹"：
        #   普通近战(0/1/2)发扇形散弹，雷塔发连锁闪电，风塔发击退弹。
        #   子弹交给 main 的 bullets 列表统一推进（和远程塔一样）。
        if bullets is None:      # 兼容老调用（万一有地方没传 bullets）
            target.hp -= self.damage * target.dmg_taken
            return
        # 朝目标的方向角，散弹在它左右张开
        base = math.atan2(target.y - self.y, target.x - self.x)
        if self.level == 3:      # 雷塔：连锁闪电（追踪弹，不需方向）
            bullets.append(bullet_shandian(self.x, self.y, self.damage))
            return
        if self.level == 4:      # 风塔：击退弹（直飞，3 颗扇形）
            n, spread = 3, scatter_spread
            kind = bullet_feng
        else:                    # 普通近战：散弹
            n = scatter_nums[self.level]
            spread = scatter_spread
            kind = bullet_scatter
        for i in range(n):
            # 均匀分布角度：n=3 时是 base-spread, base, base+spread
            a = base + (i - (n - 1) / 2.0) * (spread * 2 / max(1, n - 1))
            vx, vy = math.cos(a) * scatter_speed, math.sin(a) * scatter_speed
            bullets.append(kind(self.x, self.y, self.damage, vx, vy))

    def levelup(self,money):#升级：把等级+1，然后按新等级重新查表（money参数现在没用，纯占位）
        if self.level >= 2:#满级判断：等级最大是2（数组只有3个数），满了就拒绝
            return False
        if money >= jinzhanmoney[self.level]:   
            self.level += 1
            self.damage = damage_jinzhan[self.level]#重新查伤害表：光改level旧数值不会自己变
            self.attack_rate = attack_rate_jinzhan[self.level]#重新查攻速表
            return True#告诉外面"升成功了"（main只有收到True才扣钱）
        return False



class tower_yuancheng:#远程塔：发出子弹，由子弹去追敌人
    def __init__(self,level,x,y):
        self.x = x
        self.y = y
        self.level = level
        self.damage = damage_yuancheng[level]
        self.attack_rate = attack_rate_yuancheng[level] #每秒开几炮
        self.attack_r = attack_r[level] #射程
        self.gap_time = 1/self.attack_rate
    
    def pick_target(self,enemies):
        # 【v3 改过】原来的写法是"挑射程内离塔最近的那只"（打擂台，best 一直是冠军）。
        #   实测暴露两个毛病：
        #     ① 怪从塔边上走过去之后，它比后面刚进射程的怪更近，
        #        于是塔会一直朝"已经走过去、马上要出射程"的那只开炮，
        #        子弹追着它飞、它却出了射程，等于把火力浪费在追不上的目标上；
        #     ② 画面上看着像"塔在打自己身后的怪"，很别扭。
        #   现在改成"打射程内走得最远的那只"（离终点最近的），
        #   也就是塔防游戏里的标准 first 策略：先解决最危险的那只。
        #
        #   进度怎么比大小：怪身上有 target（正在走向第几个路径点），
        #   先比 target（越大越靠后），target 相同时再比"离下一个点多远"（越近越靠前）。
        #   两个数字拼成一个元组 key 直接比，元组比较是从左到右逐个比的。
        best = None        # 目前选中的目标
        best_key = None    # 它对应的 (进度, -到下一个点的距离)，None 表示还没挑过
        for e in enemies:
            # 不在射程内的直接跳过，省得后面白算
            if math.hypot(e.x-self.x,e.y-self.y) > self.attack_r:
                continue
            nx, ny = Waypoints[e.target]                    # 它正走向的那个拐点
            key = (e.target, -math.hypot(nx-e.x, ny-e.y))    # 加负号 = 越近越"大"
            if best_key is None or key > best_key:           # 元组比大小，谁大谁当冠军
                best_key = key
                best = e
        return best
    
    def update(self,dt,bullets,enemies):
        # 【注意参数顺序】先 dt，再子弹列表，再敌人列表：t.update(dt, bullets, enemies)
        # bullets 是 main 创建的列表，塔开火会自己 append 进去
        self.gap_time  = min(self.gap_time+dt,1/self.attack_rate)
        if self.gap_time < 1/self.attack_rate:
            return #冷却没好，这帧不开火
        target = self.pick_target(enemies)
        if target == None:
            return #射程里没敌人，不开火
        
        self.gap_time -= 1/self.attack_rate
        if  self.level<=2:
            bullets.append(bullet(self.x,self.y,self.damage))
        if self.level == 3:
            bullets.append(bullet_paota(self.x,self.y,self.damage))
        if self.level == 4:
            bullets.append(bullet_bingta(self.x,self.y,self.damage))
        if self.level == 5:                                        # v3.14 火塔
            bullets.append(bullet_huota(self.x,self.y,self.damage))
    
    def levelup(self,money):#升级：等级+1后重新查表（money参数现在没用，纯占位）
        if self.level >= 2:#满级判断：满了拒绝，返回False
            return False
        if money >= yuanchengmoney[self.level]:
            self.level += 1
            self.attack_r = attack_r[self.level]#重新查射程表（远程塔射程也跟着涨）
            self.damage = damage_yuancheng[self.level]#重新查伤害表
            self.attack_rate = attack_rate_yuancheng[self.level]#重新查攻速表
            return True#升成功才返回True，main收到True才扣钱
        return False
    
