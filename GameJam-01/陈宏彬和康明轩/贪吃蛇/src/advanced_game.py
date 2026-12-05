"""进阶模式：多食物 / 障碍物 / 增益 / 关卡。

相对基础模式新增：
    - 6 种食物，按权重随机生成（轮盘赌算法），部分食物附带增益
    - 障碍物，随关卡递增，碰到即死
    - 6 挡关卡，分数达标自动升级（速度提升 + 补充障碍物）
    - 4 种增益：减速 / 穿墙 / 护盾 / 磁铁，均有 6 秒倒计时

数据结构：
    deque   蛇身坐标（头部在左）
    set     蛇身占用格、障碍物坐标（O(1) 碰撞查询）
    dict    foods = {(x, y): 食物类型名}，支持场上多个食物共存
    dict    buffs = {增益名: 剩余毫秒}
"""
import random
from collections import deque

import pygame

from .config import (BUFF_DURATION, BUFF_LABELS, CELL, C_BG, C_DIM, C_FOOD,
                     C_OBSTACLE, C_SHIELD, C_SNAKE_BODY, C_SNAKE_HEAD, C_TEXT,
                     C_WALLPASS, C_WHITE, DIR_DOWN, DIR_LEFT, DIR_RIGHT,
                     DIR_UP, FOOD_LABELS, FOOD_TYPES, GRID_COLS, GRID_ROWS,
                     GRID_OFFSET_X, GRID_OFFSET_Y, LEVEL_CONFIG)
from .utils import (draw_dim_overlay, draw_grid, draw_text, grid_rect,
                    opposite, safe_font)

KEY_MAP = {
    pygame.K_UP: DIR_UP, pygame.K_w: DIR_UP,
    pygame.K_DOWN: DIR_DOWN, pygame.K_s: DIR_DOWN,
    pygame.K_LEFT: DIR_LEFT, pygame.K_a: DIR_LEFT,
    pygame.K_RIGHT: DIR_RIGHT, pygame.K_d: DIR_RIGHT,
}


class AdvancedGame:
    """进阶贪吃蛇。"""

    def __init__(self):
        self.reset()
        self.font_sm = safe_font(18)
        self.font_md = safe_font(24, True)
        self.font_lg = safe_font(48, True)
        self.font_xl = safe_font(28)

        # 食物类型名与权重（供加权随机抽取，构造一次反复使用）
        self.food_names = list(FOOD_TYPES.keys())
        self.food_weights = [FOOD_TYPES[n]['weight'] for n in self.food_names]

    # ---------------- 初始化 / 重置 ----------------

    def reset(self):
        """重置进阶模式的全部状态。"""
        cx, cy = GRID_COLS // 2, GRID_ROWS // 2
        self.snake = deque([(cx, cy), (cx - 1, cy), (cx - 2, cy)])
        self.occupied = set(self.snake)
        self.direction = DIR_RIGHT
        self.next_dir = DIR_RIGHT
        self.score = 0
        self.game_over = False
        self.paused = False
        self.move_timer = 0.0
        self.level = 1
        self.obstacles = []              # 障碍物坐标列表（绘制用）
        self.obstacle_set = set()        # 障碍物集合（碰撞检测用）
        self.foods = {}                  # {(x, y): 食物类型名}
        # 增益剩余时间（毫秒），0 表示未激活
        self.buffs = {'slow': 0, 'wall_pass': 0, 'shield': 0, 'magnet': 0}
        self.spawn_initial_food()

    def spawn_initial_food(self):
        """开局在场上放 2 个普通食物。"""
        for _ in range(2):
            self._spawn_one_food('normal')

    # ---------------- 食物 / 障碍物生成 ----------------

    def _get_free_cells(self):
        """返回所有空闲格子：全集 - 蛇身 - 障碍物 - 已有食物。"""
        used = self.occupied | self.obstacle_set | set(self.foods.keys())
        return [(x, y) for x in range(GRID_COLS) for y in range(GRID_ROWS)
                if (x, y) not in used]

    def _spawn_one_food(self, food_type=None):
        """生成一个食物。

        算法：先按权重随机选食物种类（轮盘赌），再在空闲格子里随机选位置。
        """
        if food_type is None:
            food_type = random.choices(self.food_names,
                                       weights=self.food_weights, k=1)[0]
        free = self._get_free_cells()
        if free:
            self.foods[random.choice(free)] = food_type

    def spawn_obstacle(self):
        """随机放置一个障碍物。

        算法：随机采样 + 安全区校验 —— 距离蛇头曼哈顿距离 ≤ 5 的格子不放置，
        避免障碍物直接出现在蛇头面前造成"开局即死"。
        """
        free = self._get_free_cells()
        if not free:
            return
        hx, hy = self.snake[0]
        safe = [(x, y) for x, y in free
                if abs(x - hx) + abs(y - hy) > 5]
        if safe:
            pos = random.choice(safe)
            self.obstacles.append(pos)
            self.obstacle_set.add(pos)

    # ---------------- 关卡 ----------------

    def get_current_level(self):
        """根据分数查表得到当前关卡号（1 ~ 6）。

        算法：从高到低匹配分数阈值，命中即返回该档次；一档都没命中则为第 1 关。
        例：score=0 → 1 关；score=20 → 2 关；score=150 → 6 关。
        """
        level = 1
        for idx, (threshold, _, _) in enumerate(LEVEL_CONFIG):
            if self.score >= threshold:
                level = idx + 1
        return level

    def get_level_speed(self):
        """当前关卡的目标速度；处于减速增益时再 -3（最低 4）。"""
        lvl_idx = self.get_current_level() - 1
        speed = LEVEL_CONFIG[lvl_idx][1]
        if self.buffs['slow'] > 0:
            speed = max(4, speed - 3)
        return speed

    def get_level_obstacles(self):
        """当前关卡应有的障碍物总数。"""
        lvl_idx = self.get_current_level() - 1
        return LEVEL_CONFIG[lvl_idx][2]

    def update_level(self):
        """关卡递进：升级时按差值补齐障碍物（差值补偿算法）。"""
        new_level = self.get_current_level()
        if new_level > self.level:
            self.level = new_level
            target_count = self.get_level_obstacles()
            to_add = target_count - len(self.obstacles)
            for _ in range(max(0, to_add)):
                self.spawn_obstacle()

    # ---------------- 增益 ----------------

    def apply_buff(self, buff_type):
        """激活一个增益，刷新其 6 秒倒计时。"""
        if buff_type and buff_type in self.buffs:
            self.buffs[buff_type] = BUFF_DURATION

    def update_buff_timers(self, dt_ms):
        """每帧按固定步长递减所有增益的剩余时间。"""
        for key in self.buffs:
            if self.buffs[key] > 0:
                self.buffs[key] = max(0, self.buffs[key] - dt_ms)

    def apply_magnet(self):
        """磁铁：所有食物向蛇头靠拢一格。

        算法：贪心 —— 比较与蛇头的 x、y 方向差值，优先缩小较大的那一维。
        新位置必须合法（在界内、不压蛇身、不压障碍、不与其他食物重叠），
        否则食物原地不动。时间复杂度 O(F)，F 为食物数量。
        """
        hx, hy = self.snake[0]
        new_foods = {}
        for (fx, fy), ftype in self.foods.items():
            dx, dy = 0, 0
            diff_x = hx - fx
            diff_y = hy - fy
            if abs(diff_x) >= abs(diff_y) and diff_x != 0:
                dx = 1 if diff_x > 0 else -1
            elif diff_y != 0:
                dy = 1 if diff_y > 0 else -1
            nx, ny = fx + dx, fy + dy
            if (0 <= nx < GRID_COLS and 0 <= ny < GRID_ROWS
                    and (nx, ny) not in self.occupied
                    and (nx, ny) not in self.obstacle_set
                    and (nx, ny) not in new_foods):
                new_foods[(nx, ny)] = ftype
            else:
                new_foods[(fx, fy)] = ftype
        self.foods = new_foods

    # ---------------- 输入 ----------------

    def handle_input(self, event):
        """处理键盘输入：P/空格暂停，方向键/WASD 转向。"""
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_p, pygame.K_SPACE):
            if not self.game_over:
                self.paused = not self.paused
            return
        if not self.paused and event.key in KEY_MAP:
            new_dir = KEY_MAP[event.key]
            if not opposite(new_dir, self.next_dir):
                self.next_dir = new_dir

    # ---------------- 逻辑更新 ----------------

    def update(self, dt):
        """推进一帧游戏逻辑。

        流程：增益倒计时 → 攒够移动间隔 → 边界/自身/障碍碰撞 →
              移动蛇头 → 食物结算 → 磁铁吸附 → 关卡检查 → 补水食物
        """
        if self.game_over or self.paused:
            return

        # 1) 增益倒计时（即使还没到移动时刻也要走，保证 6 秒是真实的秒数）
        self.update_buff_timers(dt * 1000)

        # 2) 到达移动时刻才执行一步
        speed = self.get_level_speed()
        self.move_timer += dt
        interval = 1.0 / speed
        if self.move_timer < interval:
            return
        self.move_timer -= interval

        self.direction = self.next_dir
        hx, hy = self.snake[0]
        dx, dy = self.direction
        nx, ny = hx + dx, hy + dy

        # 3) 边界碰撞：穿墙增益直接从另一侧出现；护盾则原地挡下
        if nx < 0 or nx >= GRID_COLS or ny < 0 or ny >= GRID_ROWS:
            if self.buffs['wall_pass'] > 0:
                nx = nx % GRID_COLS
                ny = ny % GRID_ROWS
            elif self.buffs['shield'] > 0:
                self.buffs['shield'] = 0
                return
            else:
                self.game_over = True
                return

        eating = (nx, ny) in self.foods

        # 4) 自身碰撞判定：若目标格正好是蛇尾，且本帧不吃食物，
        #    尾巴会同时移开，属于合法"追尾"，不算碰撞。
        self_collision = (nx, ny) in self.occupied
        if self_collision and not eating and (nx, ny) == self.snake[-1]:
            self_collision = False

        # 5) 自身 / 障碍碰撞：护盾可抵消一次
        if self_collision or (nx, ny) in self.obstacle_set:
            if self.buffs['shield'] > 0:
                self.buffs['shield'] = 0
                return
            self.game_over = True
            return

        # 6) 移动蛇头（不吃食物时才移除尾巴）
        if not eating:
            tail = self.snake.pop()
            self.occupied.discard(tail)
        self.snake.appendleft((nx, ny))
        self.occupied.add((nx, ny))

        # 7) 食物结算：加分、激活增益、补充食物
        if eating:
            ftype = self.foods.pop((nx, ny))
            info = FOOD_TYPES[ftype]
            self.score += info['points']
            self.apply_buff(info['buff'])
            self._spawn_one_food()
            if random.random() < 0.35:
                self._spawn_one_food()      # 35% 概率额外补一个

        # 8) 磁铁生效：食物向蛇头靠拢
        if self.buffs['magnet'] > 0:
            self.apply_magnet()

        # 9) 关卡递进
        self.update_level()

        # 10) 兜底补水：场上食物少于 2 个时补一个
        if len(self.foods) < 2:
            self._spawn_one_food()

    # ---------------- 渲染 ----------------

    def draw(self, surface, show_overlay=True):
        """绘制进阶模式画面（棋盘、障碍、食物、蛇、信息栏、增益面板、图例）。"""
        surface.fill(C_BG)
        gx, gy = GRID_OFFSET_X, GRID_OFFSET_Y
        _, _, gw, gh = grid_rect()

        draw_grid(surface)

        # 障碍物（灰色方块）
        for (ox, oy) in self.obstacles:
            rect = pygame.Rect(gx + ox * CELL, gy + oy * CELL, CELL, CELL)
            pygame.draw.rect(surface, C_OBSTACLE, rect, border_radius=2)

        # 食物（不同类型不同颜色，带轻微脉冲）
        pulse = int(3 * (1 + pygame.time.get_ticks() % 500 / 500))
        for (fx, fy), ftype in self.foods.items():
            color = FOOD_TYPES[ftype]['color']
            center = (gx + fx * CELL + CELL // 2, gy + fy * CELL + CELL // 2)
            pygame.draw.circle(surface, color, center, CELL // 2 - 2 + pulse)

        # 蛇身 + 增益描边
        for i, (sx, sy) in enumerate(self.snake):
            color = C_SNAKE_HEAD if i == 0 else C_SNAKE_BODY
            rect = pygame.Rect(gx + sx * CELL + 1, gy + sy * CELL + 1,
                               CELL - 2, CELL - 2)
            pygame.draw.rect(surface, color, rect, border_radius=4)
            if i == 0 and self.buffs['shield'] > 0:
                pygame.draw.rect(surface, C_SHIELD, rect, width=2,
                                 border_radius=4)
            if i == 0 and self.buffs['wall_pass'] > 0:
                pygame.draw.rect(surface, C_WALLPASS, rect, width=2,
                                 border_radius=4)

        # 顶部信息栏
        info = (f"进阶模式   分数: {self.score}   关卡: {self.level}   "
                f"速度: {self.get_level_speed()}")
        draw_text(surface, info, gx, 8, self.font_sm, C_TEXT)

        # 右侧增益状态面板（只在有增益生效时显示）
        panel_x = gx + gw + 12
        panel_y = gy + 10
        active_buffs = [(label, color, self.buffs[key])
                        for key, label, color in BUFF_LABELS
                        if self.buffs[key] > 0]
        if active_buffs:
            draw_text(surface, "增益状态:", panel_x, panel_y,
                      self.font_sm, C_DIM)
            panel_y += 24
            for label, color, remaining in active_buffs:
                txt = self.font_sm.render(f"{label} {remaining / 1000:.1f}s",
                                          True, color)
                surface.blit(txt, (panel_x, panel_y))
                panel_y += 24

        # 右下图例
        legend_y = gy + gh - 140
        draw_text(surface, "食物图例:", panel_x, legend_y, self.font_sm, C_DIM)
        legend_y += 22
        for key, info_dict in FOOD_TYPES.items():
            pygame.draw.circle(surface, info_dict['color'],
                               (gx + gw + 20, legend_y + 6), 5)
            draw_text(surface, FOOD_LABELS.get(key, key),
                      gx + gw + 30, legend_y, self.font_sm, C_DIM)
            legend_y += 20

        # 暂停遮罩
        if self.paused and not self.game_over:
            draw_dim_overlay(surface, 150)
            cx, cy = gx + gw // 2, gy + gh // 2
            draw_text(surface, "已 暂 停", cx, cy - 20,
                      self.font_lg, C_WHITE, center=True)
            draw_text(surface, "按 P / 空格 继续", cx, cy + 45,
                      self.font_md, C_TEXT, center=True)

        # 游戏结束遮罩（正常流程下由 GameOverScreen 接手，此分支作兜底）
        if self.game_over and show_overlay:
            draw_dim_overlay(surface, 160)
            draw_text(surface, "游戏结束", gx + gw // 2, gy + gh // 2 - 50,
                      self.font_lg, C_FOOD, center=True)
            draw_text(surface, f"得分: {self.score}    关卡: {self.level}",
                      gx + gw // 2, gy + gh // 2 + 10,
                      self.font_md, C_WHITE, center=True)
