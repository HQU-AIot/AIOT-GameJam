"""基础模式：经典贪吃蛇。

规则：
    - 吃到食物得 1 分，蛇身 +1
    - 撞墙会死，撞到自己也会死
    - 每吃 5 个食物速度 +1（上限 18 格/秒）

数据结构：
    deque 存储蛇身坐标（头部在左），set 存储占用格用于 O(1) 碰撞查询。
"""
import random
from collections import deque

import pygame

from .config import (CELL, C_BG, C_FOOD, C_SNAKE_BODY, C_SNAKE_HEAD, C_TEXT,
                     C_WHITE, DIR_DOWN, DIR_LEFT, DIR_RIGHT, DIR_UP,
                     GRID_COLS, GRID_OFFSET_X, GRID_OFFSET_Y, GRID_ROWS)
from .utils import (draw_dim_overlay, draw_grid, draw_text, grid_rect,
                    opposite, safe_font)

# 键盘 → 方向 的映射（方向键 + WASD 双套）
KEY_MAP = {
    pygame.K_UP: DIR_UP, pygame.K_w: DIR_UP,
    pygame.K_DOWN: DIR_DOWN, pygame.K_s: DIR_DOWN,
    pygame.K_LEFT: DIR_LEFT, pygame.K_a: DIR_LEFT,
    pygame.K_RIGHT: DIR_RIGHT, pygame.K_d: DIR_RIGHT,
}


class BasicGame:
    """经典贪吃蛇（基础模式）。"""

    def __init__(self):
        self.reset()
        self.font_sm = safe_font(20)
        self.font_lg = safe_font(48, True)
        self.font_md = safe_font(28, True)

    # ---------------- 初始化 / 重置 ----------------

    def reset(self):
        """把游戏状态恢复到开局：蛇在正中、长 3、朝右，分数归零。"""
        cx, cy = GRID_COLS // 2, GRID_ROWS // 2
        # 蛇身：deque 头部为蛇头，初始长度 3
        self.snake = deque([(cx, cy), (cx - 1, cy), (cx - 2, cy)])
        self.occupied = set(self.snake)      # 蛇身坐标集合（加速碰撞检测）
        self.direction = DIR_RIGHT           # 当前移动方向
        self.next_dir = DIR_RIGHT            # 下一帧方向（防同帧反向输入）
        self.food = None                     # 食物坐标
        self.score = 0
        self.speed = 8                       # 每秒移动格数
        self.game_over = False
        self.paused = False                  # 暂停标志
        self.move_timer = 0.0                # 移动计时器（秒）
        self.spawn_food()

    def spawn_food(self):
        """在空闲格子上随机生成食物。

        算法：全集 - 蛇身集合 = 可用格子，random.choice 选一个。
        """
        available = [(x, y) for x in range(GRID_COLS) for y in range(GRID_ROWS)
                     if (x, y) not in self.occupied]
        self.food = random.choice(available) if available else None

    # ---------------- 输入 ----------------

    def handle_input(self, event):
        """处理键盘输入。

        - P / 空格：暂停 / 继续
        - 方向键 / WASD：改变方向（与 next_dir 相反的输入会被忽略）
        """
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_p, pygame.K_SPACE):
            if not self.game_over:
                self.paused = not self.paused
            return
        if not self.paused and event.key in KEY_MAP:
            new_dir = KEY_MAP[event.key]
            # 用 next_dir 校验，避免同一帧内连续转向导致掉头
            if not opposite(new_dir, self.next_dir):
                self.next_dir = new_dir

    # ---------------- 逻辑更新 ----------------

    def update(self, dt):
        """按固定步长推进游戏。

        dt（秒）先累加到 move_timer，每攒够 1/speed 秒才真正移动一格，
        因此帧率与蛇的移动速度解耦。
        """
        if self.game_over or self.paused:
            return

        self.move_timer += dt
        interval = 1.0 / self.speed
        if self.move_timer < interval:
            return
        self.move_timer -= interval

        self.direction = self.next_dir
        hx, hy = self.snake[0]
        dx, dy = self.direction
        nx, ny = hx + dx, hy + dy

        # 1) 边界碰撞 → 游戏结束
        if nx < 0 or nx >= GRID_COLS or ny < 0 or ny >= GRID_ROWS:
            self.game_over = True
            return

        # 2) 是否吃到食物
        eating = (nx, ny) == self.food

        # 3) 不吃食物时先移除蛇尾，让"追尾"成为合法操作
        if not eating:
            tail = self.snake.pop()
            self.occupied.discard(tail)

        # 4) 自身碰撞（此时 occupied 已移除尾部）
        if (nx, ny) in self.occupied:
            self.game_over = True
            return

        # 5) 移动蛇头
        self.snake.appendleft((nx, ny))
        self.occupied.add((nx, ny))

        # 6) 吃到食物：加分、补充食物、每 5 个加速一次
        if eating:
            self.score += 1
            self.spawn_food()
            if self.score % 5 == 0:
                self.speed = min(18, self.speed + 1)

    # ---------------- 渲染 ----------------

    def draw(self, surface, show_overlay=True):
        """绘制基础模式画面。

        show_overlay=False 时跳过"游戏结束"遮罩，
        由结算画面 GameOverScreen 统一绘制，避免出现双层遮罩。
        """
        surface.fill(C_BG)
        gx, gy = GRID_OFFSET_X, GRID_OFFSET_Y
        _, _, gw, gh = grid_rect()

        draw_grid(surface)

        # 食物（红色圆形）
        if self.food:
            fx, fy = self.food
            center = (gx + fx * CELL + CELL // 2, gy + fy * CELL + CELL // 2)
            pygame.draw.circle(surface, C_FOOD, center, CELL // 2 - 2)

        # 蛇身（绿色方块，蛇头更亮）
        for i, (sx, sy) in enumerate(self.snake):
            color = C_SNAKE_HEAD if i == 0 else C_SNAKE_BODY
            rect = pygame.Rect(gx + sx * CELL + 1, gy + sy * CELL + 1,
                               CELL - 2, CELL - 2)
            pygame.draw.rect(surface, color, rect, border_radius=4)

        # 顶部信息栏
        draw_text(surface, f"基础模式    分数: {self.score}    速度: {self.speed}",
                  gx, 20, self.font_sm, C_TEXT)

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
            draw_text(surface, f"得分: {self.score}", gx + gw // 2,
                      gy + gh // 2 + 10, self.font_md, C_WHITE, center=True)
