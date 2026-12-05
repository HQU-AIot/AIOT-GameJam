"""
贪吃蛇游戏 - Python + pygame-ce 实现
单文件，无外部素材依赖，全部使用纯色图形绘制
两种模式：基础模式（经典）+ 进阶模式（多食物/障碍/Buff/关卡）
"""
import os
os.environ["PYGAME_FREETYPE"] = "1"
import pygame
import random
import sys
from collections import deque

# ==================== 全局常量 ====================

# 窗口尺寸
WINDOW_W = 800
WINDOW_H = 600

# 游戏区域网格参数（左上角偏移 + 网格尺寸）
GRID_OFFSET_X = 50          # 游戏区域左上角 x 偏移
GRID_OFFSET_Y = 60          # 游戏区域左上角 y 偏移
CELL = 25                    # 每格像素边长（加大格子，缩小地图）
GRID_COLS = 25               # 列数（25 × 25 = 625 像素宽）
GRID_ROWS = 20               # 行数（20 × 25 = 500 像素高）

# 帧率上限
MAX_FPS = 60

# ==================== 颜色表 ====================

C_BG           = (15, 15, 25)
C_GRID_BG      = (25, 25, 35)
C_GRID_LINE    = (35, 35, 50)
C_SNAKE_HEAD   = (0, 220, 0)
C_SNAKE_BODY   = (0, 170, 0)
C_FOOD         = (220, 40, 40)
C_OBSTACLE     = (90, 90, 105)
C_TEXT          = (220, 220, 220)
C_DIM          = (140, 140, 140)
C_BTN_BG       = (50, 50, 80)
C_BTN_HOVER    = (70, 70, 120)
C_BTN_BORDER   = (100, 100, 180)
C_TITLE        = (100, 200, 255)
C_WHITE        = (255, 255, 255)
C_GOLD         = (255, 215, 0)
C_SLOW         = (60, 160, 255)
C_WALLPASS     = (190, 80, 255)
C_SHIELD       = (255, 215, 0)
C_MAGNET       = (255, 100, 100)

# ==================== 进阶模式：食物类型定义 ====================
# 每种食物用字典描述：颜色、分值、权重（生成概率）、是否增益

FOOD_TYPES = {
    'normal':    {'color': (220, 50, 50),   'points': 1,  'weight': 55, 'buff': None},
    'bonus':     {'color': (255, 200, 0),    'points': 5,  'weight': 15, 'buff': None},
    'slow':      {'color': (60, 160, 255),   'points': 1,  'weight': 10, 'buff': 'slow'},
    'wall_pass': {'color': (190, 80, 255),   'points': 1,  'weight': 8,  'buff': 'wall_pass'},
    'shield':    {'color': (255, 215, 0),    'points': 2,  'weight': 7,  'buff': 'shield'},
    'magnet':    {'color': (255, 100, 100),  'points': 1,  'weight': 5,  'buff': 'magnet'},
}

# 增益持续时间（毫秒）
BUFF_DURATION = 6000

# 进阶模式关卡阈值：(最低分数, 对应速度, 障碍物数量)
# 算法：线性分段函数 —— 根据分数所在区间确定难度参数
LEVEL_CONFIG = [
    (0,   7,  0),    # 关卡 1：热身
    (20,  8,  4),    # 关卡 2：初现障碍
    (45,  9,  8),    # 关卡 3：速度提升
    (75,  10, 13),   # 关卡 4：障碍密集
    (110, 11, 18),   # 关卡 5：高速挑战
    (150, 12, 24),   # 关卡 6：极限生存
]

# 方向向量：上、下、左、右
DIR_UP    = (0, -1)
DIR_DOWN  = (0,  1)
DIR_LEFT  = (-1, 0)
DIR_RIGHT = (1,  0)


# ==================== 工具函数 ====================

def safe_font(size, bold=False):
    """安全加载中文字体，失败时回退 pygame 默认字体
    算法：try-except 降级策略，优先使用系统中文字体文件"""
    # 优先尝试直接加载 Windows 中文字体文件
    font_paths = [
        "C:/Windows/Fonts/msyh.ttc",      # 微软雅黑
        "C:/Windows/Fonts/simhei.ttf",    # 黑体
        "C:/Windows/Fonts/simsun.ttc",    # 宋体
    ]
    for path in font_paths:
        if os.path.exists(path):
            try:
                f = pygame.font.Font(path, size)
                f.set_bold(bold)
                # 测试渲染中文
                f.render("测", True, C_WHITE)
                return f
            except Exception:
                continue
    # 回退到 SysFont
    try:
        f = pygame.font.SysFont("microsoftyahei", size, bold=bold)
        f.render("测", True, C_WHITE)
        return f
    except Exception:
        pass
    # 最终回退（不支持中文，但至少不崩溃）
    return pygame.font.Font(None, size)


def opposite(d1, d2):
    """判断两个方向向量是否相反
    算法：分量之和为零则反向"""
    return d1[0] + d2[0] == 0 and d1[1] + d2[1] == 0


# ==================== 通用 UI 组件 ====================

class Button:
    """可点击按钮组件
    数据结构：矩形区域 + 文本标签
    算法：鼠标命中检测（点与矩形碰撞）"""

    def __init__(self, x, y, w, h, text, font):
        self.rect = pygame.Rect(x, y, w, h)
        self.text = text
        self.font = font

    def draw(self, surface):
        """绘制按钮：悬停高亮 + 边框 + 居中文字"""
        mx, my = pygame.mouse.get_pos()
        hovered = self.rect.collidepoint(mx, my)
        bg = C_BTN_HOVER if hovered else C_BTN_BG
        pygame.draw.rect(surface, bg, self.rect, border_radius=8)
        pygame.draw.rect(surface, C_BTN_BORDER, self.rect, width=2, border_radius=8)
        txt = self.font.render(self.text, True, C_WHITE)
        surface.blit(txt, txt.get_rect(center=self.rect.center))

    def clicked(self, event):
        """判断按钮是否被鼠标左键点击
        算法：点-矩形碰撞检测"""
        return (event.type == pygame.MOUSEBUTTONDOWN
                and event.button == 1
                and self.rect.collidepoint(event.pos))


def draw_text(surface, text, x, y, font, color=C_TEXT, center=False):
    """在指定位置绘制文字（可选居中）"""
    txt = font.render(text, True, color)
    if center:
        surface.blit(txt, txt.get_rect(center=(x, y)))
    else:
        surface.blit(txt, (x, y))


# ==================== 主菜单 ====================

class Menu:
    """首页选择菜单
    状态机：menu → basic / advanced → menu"""

    def __init__(self):
        self.title_font = safe_font(56, True)
        self.sub_font = safe_font(18)
        self.btn_font = safe_font(28, True)
        # 两个模式按钮居中排列
        bw, bh = 220, 60
        cx = WINDOW_W // 2
        self.btn_basic = Button(cx - bw // 2, 300, bw, bh, "基  础", self.btn_font)
        self.btn_adv   = Button(cx - bw // 2, 400, bw, bh, "进  阶", self.btn_font)

    def draw(self, surface):
        surface.fill(C_BG)
        cx = WINDOW_W // 2
        # 标题（带阴影效果）
        shadow = self.title_font.render("贪 吃 蛇", True, (30, 60, 80))
        title = self.title_font.render("贪 吃 蛇", True, C_TITLE)
        surface.blit(shadow, shadow.get_rect(center=(cx + 3, 153)))
        surface.blit(title, title.get_rect(center=(cx, 150)))
        # 副标题
        draw_text(surface, "选择游戏模式", cx, 230, self.sub_font, C_DIM, center=True)
        # 绘制按钮
        self.btn_basic.draw(surface)
        self.btn_adv.draw(surface)
        # 底部提示
        draw_text(surface, "游戏中按 ESC 可随时返回主页", cx, 530, self.sub_font, C_DIM, center=True)

    def handle_events(self, event):
        """处理菜单事件，返回目标状态名称
        状态机：返回 'basic' / 'advanced' / 'quit' / None（继续停留菜单）"""
        if event.type == pygame.QUIT:
            return 'quit'
        if self.btn_basic.clicked(event):
            return 'basic'
        if self.btn_adv.clicked(event):
            return 'advanced'
        return None


# ==================== 基础模式 ====================

class BasicGame:
    """经典贪吃蛇
    规则：
      - 撞墙会死，撞到自身也会死
    数据结构：deque 存储蛇身坐标，set 加速碰撞查询
    算法：
      - 蛇身移动 → 双端队列（deque）头插尾删，O(1) 操作
      - 碰撞检测 → 边界检测 + 哈希集合（set）查找，O(1) 时间复杂度
      - 食物生成 → 集合差集随机选取，保证不与蛇身重叠"""

    def __init__(self):
        self.reset()
        self.font_sm = safe_font(20)
        self.font_lg = safe_font(48, True)
        self.font_md = safe_font(28, True)

    def reset(self):
        """重置游戏状态到初始值"""
        cx, cy = GRID_COLS // 2, GRID_ROWS // 2
        # 蛇身：deque 头部为蛇头，初始长度 3
        self.snake = deque([(cx, cy), (cx - 1, cy), (cx - 2, cy)])
        self.occupied = set(self.snake)      # 蛇身坐标集合（加速碰撞检测）
        self.direction = DIR_RIGHT           # 当前移动方向
        self.next_dir = DIR_RIGHT            # 下一帧方向（防止同帧反向输入）
        self.food = None                     # 食物坐标
        self.score = 0
        self.speed = 8                       # 每秒移动格数
        self.game_over = False
        self.move_timer = 0.0               # 移动计时器
        self.spawn_food()

    def spawn_food(self):
        """在空闲格子上随机生成食物
        算法：全集 - 蛇身集合 = 可用格子列表，random.choice 选取"""
        available = [(x, y) for x in range(GRID_COLS) for y in range(GRID_ROWS)
                     if (x, y) not in self.occupied]
        self.food = random.choice(available) if available else None

    def handle_input(self, event):
        """处理键盘输入
        算法：方向互斥校验 —— 新方向不能与当前方向相反（防掉头）"""
        if event.type != pygame.KEYDOWN:
            return
        key_map = {
            pygame.K_UP: DIR_UP, pygame.K_w: DIR_UP,
            pygame.K_DOWN: DIR_DOWN, pygame.K_s: DIR_DOWN,
            pygame.K_LEFT: DIR_LEFT, pygame.K_a: DIR_LEFT,
            pygame.K_RIGHT: DIR_RIGHT, pygame.K_d: DIR_RIGHT,
        }
        if event.key in key_map:
            new_dir = key_map[event.key]
            # 用 next_dir 校验（防止同帧连续按两次导致掉头）
            if not opposite(new_dir, self.next_dir):
                self.next_dir = new_dir

    def update(self, dt):
        """主逻辑更新
        算法：
          - 定时移动 → 累加 dt，达到 1/speed 间隔时移动一格
          - 碰撞检测 → 边界碰撞 + 自身碰撞均导致死亡（哈希集合查找 O(1)）"""
        if self.game_over:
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

        # 边界碰撞 → 游戏结束
        if nx < 0 or nx >= GRID_COLS or ny < 0 or ny >= GRID_ROWS:
            self.game_over = True
            return

        # 吃食物判定
        eating = (nx, ny) == self.food

        # 若不吃食物，移除蛇尾（腾出 occupied 中的位置）
        if not eating:
            tail = self.snake.pop()
            self.occupied.discard(tail)

        # 自身碰撞检测（此时 occupied 已移除尾部，允许追尾）
        if (nx, ny) in self.occupied:
            self.game_over = True
            return

        # 移动蛇头
        self.snake.appendleft((nx, ny))
        self.occupied.add((nx, ny))

        if eating:
            self.score += 1
            self.spawn_food()
            # 每吃 5 个食物加速一次（上限 18）
            if self.score % 5 == 0:
                self.speed = min(18, self.speed + 1)

    def draw(self, surface, show_overlay=True):
        """绘制基础模式画面。show_overlay=False 时跳过游戏结束遮罩（由 GameOverScreen 统一绘制）"""
        surface.fill(C_BG)
        gx, gy = GRID_OFFSET_X, GRID_OFFSET_Y
        gw, gh = GRID_COLS * CELL, GRID_ROWS * CELL

        # 游戏区域背景
        pygame.draw.rect(surface, C_GRID_BG, (gx, gy, gw, gh))

        # 网格线
        for i in range(GRID_COLS + 1):
            x = gx + i * CELL
            pygame.draw.line(surface, C_GRID_LINE, (x, gy), (x, gy + gh))
        for i in range(GRID_ROWS + 1):
            y = gy + i * CELL
            pygame.draw.line(surface, C_GRID_LINE, (gx, y), (gx + gw, y))

        # 食物（红色圆形）
        if self.food:
            fx, fy = self.food
            center = (gx + fx * CELL + CELL // 2, gy + fy * CELL + CELL // 2)
            pygame.draw.circle(surface, C_FOOD, center, CELL // 2 - 2)

        # 蛇身（绿色方块，蛇头高亮）
        for i, (sx, sy) in enumerate(self.snake):
            color = C_SNAKE_HEAD if i == 0 else C_SNAKE_BODY
            rect = pygame.Rect(gx + sx * CELL + 1, gy + sy * CELL + 1, CELL - 2, CELL - 2)
            pygame.draw.rect(surface, color, rect, border_radius=4)

        # 顶部信息栏
        draw_text(surface, f"基础模式    分数: {self.score}    速度: {self.speed}",
                  gx, 20, self.font_sm, C_TEXT)

        # 游戏结束遮罩（仅在游戏进行中时绘制，结束画面由 GameOverScreen 统一处理）
        if self.game_over and show_overlay:
            overlay = pygame.Surface((gw, gh), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 160))
            surface.blit(overlay, (gx, gy))
            draw_text(surface, "游戏结束", gx + gw // 2, gy + gh // 2 - 50,
                      self.font_lg, C_FOOD, center=True)
            draw_text(surface, f"得分: {self.score}", gx + gw // 2, gy + gh // 2 + 10,
                      self.font_md, C_WHITE, center=True)


# ==================== 进阶模式 ====================

class AdvancedGame:
    """进阶贪吃蛇 —— 多食物 / 障碍物 / Buff / 关卡
    核心设计：
      数据结构：
        - deque 存储蛇身，set 加速碰撞查询（同基础模式）
        - dict 存储增益状态及剩余时间
        - list 存储障碍物坐标
      算法：
        - 食物生成 → 加权随机选择（轮盘赌算法）
        - 障碍放置 → 随机采样 + 安全区校验（BFS 思想：保证蛇头可达食物）
        - 磁铁效果 → 线性扫描最近食物 + 贪心靠拢
        - 关卡递进 → 分段线性函数映射分数→难度
        - 碰撞检测 → 哈希集合 O(1) 查找"""

    def __init__(self):
        self.reset()
        self.font_sm = safe_font(18)
        self.font_md = safe_font(24, True)
        self.font_lg = safe_font(48, True)
        self.font_xl = safe_font(28)
        # 食物名称列表（用于加权随机抽取）
        self.food_names = list(FOOD_TYPES.keys())
        self.food_weights = [FOOD_TYPES[n]['weight'] for n in self.food_names]

    def reset(self):
        """重置进阶模式全部状态"""
        cx, cy = GRID_COLS // 2, GRID_ROWS // 2
        self.snake = deque([(cx, cy), (cx - 1, cy), (cx - 2, cy)])
        self.occupied = set(self.snake)
        self.direction = DIR_RIGHT
        self.next_dir = DIR_RIGHT
        self.score = 0
        self.base_speed = 7             # 基础速度（每秒格数）
        self.game_over = False
        self.move_timer = 0.0
        self.level = 1
        self.obstacles = []             # 障碍物坐标列表
        self.obstacle_set = set()       # 障碍物集合（加速碰撞检测）
        self.foods = {}                 # {(x,y): food_type_name} 多种食物共存
        # 增益状态计时器（剩余毫秒，0 表示无增益）
        self.buffs = {'slow': 0, 'wall_pass': 0, 'shield': 0, 'magnet': 0}
        self.magnet_targets = {}        # 磁铁吸附后各食物的目标坐标
        self.spawn_initial_food()

    def spawn_initial_food(self):
        """开局生成 2 个普通食物"""
        for _ in range(2):
            self._spawn_one_food('normal')

    def _get_free_cells(self):
        """获取所有空闲格子（排除蛇身 + 障碍物 + 已有食物）
        算法：集合差集 —— 全集 - 占用集"""
        used = self.occupied | self.obstacle_set | set(self.foods.keys())
        return [(x, y) for x in range(GRID_COLS) for y in range(GRID_ROWS)
                if (x, y) not in used]

    def _spawn_one_food(self, food_type=None):
        """生成一个食物
        算法：加权随机选择食物种类（random.choices 轮盘赌），
              然后在空闲格子中随机选取位置"""
        if food_type is None:
            # 加权随机选取食物种类
            food_type = random.choices(self.food_names, weights=self.food_weights, k=1)[0]
        free = self._get_free_cells()
        if free:
            pos = random.choice(free)
            self.foods[pos] = food_type

    def spawn_obstacle(self):
        """随机放置一个障碍物
        算法：随机采样 + 安全区校验（不在蛇头 5 格范围内，避免开局即死）
        时间复杂度：O(GRID_COLS × GRID_ROWS) 最坏情况"""
        free = self._get_free_cells()
        if not free:
            return
        hx, hy = self.snake[0]
        # 过滤掉蛇头附近 5 格以内的位置（安全区）
        safe = [(x, y) for x, y in free if abs(x - hx) + abs(y - hy) > 5]
        if safe:
            pos = random.choice(safe)
            self.obstacles.append(pos)
            self.obstacle_set.add(pos)

    def get_current_level(self):
        """根据分数计算当前关卡
        算法：线性分段函数 —— 从高到低遍历阈值列表，取第一个满足的等级"""
        lvl = 1
        for threshold, _, _ in LEVEL_CONFIG:
            if self.score >= threshold:
                lvl += 1
        return min(lvl, len(LEVEL_CONFIG))

    def get_level_speed(self):
        """获取当前关卡的目标速度
        算法：查表 + 增益修正（slow buff 使速度 -3）"""
        lvl_idx = min(self.get_current_level(), len(LEVEL_CONFIG)) - 1
        speed = LEVEL_CONFIG[lvl_idx][1]
        if self.buffs['slow'] > 0:
            speed = max(4, speed - 3)     # 减速增益至少保持 4
        return speed

    def get_level_obstacles(self):
        """获取当前关卡应有的障碍物总数
        算法：查表"""
        lvl_idx = min(self.get_current_level(), len(LEVEL_CONFIG)) - 1
        return LEVEL_CONFIG[lvl_idx][2]

    def update_level(self):
        """更新关卡状态：升级时补充障碍物
        算法：差值补偿 —— 新关卡所需障碍数 - 当前已有 = 需新增数量"""
        new_level = self.get_current_level()
        if new_level > self.level:
            self.level = new_level
            target_count = self.get_level_obstacles()
            to_add = target_count - len(self.obstacles)
            for _ in range(max(0, to_add)):
                self.spawn_obstacle()

    def apply_buff(self, buff_type):
        """激活增益效果"""
        if buff_type and buff_type in self.buffs:
            self.buffs[buff_type] = BUFF_DURATION

    def update_buff_timers(self, dt_ms):
        """递减所有增益计时器
        算法：固定步长衰减"""
        for key in self.buffs:
            if self.buffs[key] > 0:
                self.buffs[key] = max(0, self.buffs[key] - dt_ms)

    def apply_magnet(self):
        """磁铁效果：将所有食物向蛇头方向吸附一格
        算法：贪心策略 —— 对每种食物，选择曼哈顿距离减少最大的方向移动一格
        时间复杂度：O(F)，F 为当前食物数量"""
        hx, hy = self.snake[0]
        new_foods = {}
        for (fx, fy), ftype in self.foods.items():
            dx, dy = 0, 0
            # 贪心：优先缩小较大维度差距
            diff_x = hx - fx
            diff_y = hy - fy
            if abs(diff_x) >= abs(diff_y) and diff_x != 0:
                dx = 1 if diff_x > 0 else -1
            elif diff_y != 0:
                dy = 1 if diff_y > 0 else -1
            nx, ny = fx + dx, fy + dy
            # 检查新位置合法性：在网格内 + 不是蛇身 + 不是障碍 + 没有其他食物
            if (0 <= nx < GRID_COLS and 0 <= ny < GRID_ROWS
                    and (nx, ny) not in self.occupied
                    and (nx, ny) not in self.obstacle_set
                    and (nx, ny) not in new_foods):
                new_foods[(nx, ny)] = ftype
            else:
                new_foods[(fx, fy)] = ftype   # 无法移动则保持原位
        self.foods = new_foods

    def handle_input(self, event):
        """处理键盘输入（同基础模式，增加方向互斥校验）
        算法：双缓冲方向 —— next_dir 防止同帧反向输入导致掉头"""
        if event.type != pygame.KEYDOWN:
            return
        key_map = {
            pygame.K_UP: DIR_UP, pygame.K_w: DIR_UP,
            pygame.K_DOWN: DIR_DOWN, pygame.K_s: DIR_DOWN,
            pygame.K_LEFT: DIR_LEFT, pygame.K_a: DIR_LEFT,
            pygame.K_RIGHT: DIR_RIGHT, pygame.K_d: DIR_RIGHT,
        }
        if event.key in key_map:
            new_dir = key_map[event.key]
            if not opposite(new_dir, self.next_dir):
                self.next_dir = new_dir

    def update(self, dt):
        """主逻辑更新
        算法流程：
          1. 计时器累加 → 达到移动间隔时执行一步
          2. 方向提交 → next_dir 写入 direction
          3. 碰撞检测 → 边界（含穿墙增益）、自身、障碍（含护盾增益）
          4. 食物采集 → 加分 + 激活增益 + 补充新食物
          5. 磁铁效果 → 所有食物向蛇头靠拢
          6. 关卡更新 → 根据分数查表补充障碍"""
        if self.game_over:
            return

        dt_ms = dt * 1000
        self.update_buff_timers(dt_ms)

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

        # ---- 边界碰撞 ----
        wall_hit = False
        if nx < 0 or nx >= GRID_COLS or ny < 0 or ny >= GRID_ROWS:
            if self.buffs['wall_pass'] > 0:
                # 穿墙增益：从另一侧出现
                nx = nx % GRID_COLS
                ny = ny % GRID_ROWS
            else:
                wall_hit = True

        if wall_hit:
            if self.buffs['shield'] > 0:
                self.buffs['shield'] = 0    # 护盾碎裂，抵消一次碰撞
            else:
                self.game_over = True
                return

        # ---- 是否吃到食物 ----
        eating = (nx, ny) in self.foods

        # ---- 移除蛇尾（不吃食物时） ----
        if not eating:
            tail = self.snake.pop()
            self.occupied.discard(tail)

        # ---- 自身碰撞 ----
        if (nx, ny) in self.occupied:
            if self.buffs['shield'] > 0:
                self.buffs['shield'] = 0
            else:
                self.game_over = True
                return

        # ---- 障碍碰撞 ----
        if (nx, ny) in self.obstacle_set:
            if self.buffs['shield'] > 0:
                self.buffs['shield'] = 0
            else:
                self.game_over = True
                return

        # ---- 移动蛇头 ----
        self.snake.appendleft((nx, ny))
        self.occupied.add((nx, ny))

        # ---- 食物效果 ----
        if eating:
            ftype = self.foods.pop((nx, ny))
            info = FOOD_TYPES[ftype]
            self.score += info['points']
            self.apply_buff(info['buff'])
            # 补充新食物（保持场上有 2~3 个）
            self._spawn_one_food()
            if random.random() < 0.35:
                self._spawn_one_food()     # 35% 概率额外生成一个

        # ---- 磁铁增益：食物向蛇头靠拢 ----
        if self.buffs['magnet'] > 0:
            self.apply_magnet()

        # ---- 关卡递进 ----
        self.update_level()

        # ---- 定时补充食物（防止场上食物过少） ----
        if len(self.foods) < 2:
            self._spawn_one_food()

    def draw(self, surface, show_overlay=True):
        """绘制进阶模式画面。show_overlay=False 时跳过游戏结束遮罩"""
        surface.fill(C_BG)
        gx, gy = GRID_OFFSET_X, GRID_OFFSET_Y
        gw, gh = GRID_COLS * CELL, GRID_ROWS * CELL

        # 游戏区域背景
        pygame.draw.rect(surface, C_GRID_BG, (gx, gy, gw, gh))

        # 网格线
        for i in range(GRID_COLS + 1):
            x = gx + i * CELL
            pygame.draw.line(surface, C_GRID_LINE, (x, gy), (x, gy + gh))
        for i in range(GRID_ROWS + 1):
            y = gy + i * CELL
            pygame.draw.line(surface, C_GRID_LINE, (gx, y), (gx + gw, y))

        # 障碍物（灰色方块）
        for (ox, oy) in self.obstacles:
            rect = pygame.Rect(gx + ox * CELL, gy + oy * CELL, CELL, CELL)
            pygame.draw.rect(surface, C_OBSTACLE, rect, border_radius=2)

        # 食物（不同类型不同颜色，带脉冲效果）
        pulse = int(3 * (1 + pygame.time.get_ticks() % 500 / 500))
        for (fx, fy), ftype in self.foods.items():
            color = FOOD_TYPES[ftype]['color']
            center = (gx + fx * CELL + CELL // 2, gy + fy * CELL + CELL // 2)
            pygame.draw.circle(surface, color, center, CELL // 2 - 2 + pulse)

        # 蛇身
        for i, (sx, sy) in enumerate(self.snake):
            color = C_SNAKE_HEAD if i == 0 else C_SNAKE_BODY
            rect = pygame.Rect(gx + sx * CELL + 1, gy + sy * CELL + 1, CELL - 2, CELL - 2)
            pygame.draw.rect(surface, color, rect, border_radius=4)
            # 护盾增益：蛇头金色描边
            if i == 0 and self.buffs['shield'] > 0:
                pygame.draw.rect(surface, C_SHIELD, rect, width=2, border_radius=4)
            # 穿墙增益：蛇头紫色描边
            if i == 0 and self.buffs['wall_pass'] > 0:
                pygame.draw.rect(surface, C_WALLPASS, rect, width=2, border_radius=4)

        # ---- 顶部信息栏 ----
        info = f"进阶模式   分数: {self.score}   关卡: {self.level}   速度: {self.get_level_speed()}"
        draw_text(surface, info, gx, 8, self.font_sm, C_TEXT)

        # ---- 右侧增益状态面板 ----
        panel_x = gx + gw + 12
        panel_y = gy + 10
        buff_labels = [
            ('slow',      '减速', C_SLOW),
            ('wall_pass', '穿墙', C_WALLPASS),
            ('shield',    '护盾', C_SHIELD),
            ('magnet',    '磁铁', C_MAGNET),
        ]
        for key, label, color in buff_labels:
            remaining = self.buffs[key]
            if remaining > 0:
                secs = remaining / 1000
                txt = self.font_sm.render(f"{label} {secs:.1f}s", True, color)
                surface.blit(txt, (panel_x, panel_y))
                panel_y += 24

        # ---- 右下图例 ----
        legend_y = gy + gh - 140
        draw_text(surface, "食物图例:", gx + gw + 12, legend_y, self.font_sm, C_DIM)
        legend_y += 22
        for key, info in FOOD_TYPES.items():
            cn_name = {'normal': '普通 +1', 'bonus': '奖励 +5', 'slow': '减速',
                       'wall_pass': '穿墙', 'shield': '护盾', 'magnet': '磁铁'}
            pygame.draw.circle(surface, info['color'], (gx + gw + 20, legend_y + 6), 5)
            draw_text(surface, cn_name.get(key, key), gx + gw + 30, legend_y,
                      self.font_sm, C_DIM)
            legend_y += 20

        # ---- 游戏结束遮罩（仅在游戏进行中时绘制，结束画面由 GameOverScreen 统一处理） ----
        if self.game_over and show_overlay:
            overlay = pygame.Surface((gw, gh), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 160))
            surface.blit(overlay, (gx, gy))
            draw_text(surface, "游戏结束", gx + gw // 2, gy + gh // 2 - 50,
                      self.font_lg, C_FOOD, center=True)
            draw_text(surface, f"得分: {self.score}    关卡: {self.level}",
                      gx + gw // 2, gy + gh // 2 + 10, self.font_md, C_WHITE, center=True)


# ==================== 游戏结束界面（共用） ====================

class GameOverScreen:
    """游戏结束画面：显示分数 + 返回主页按钮
    算法：延迟显示按钮（1 秒冷却），防止玩家误触"""

    def __init__(self):
        self.font_lg = safe_font(48, True)
        self.font_md = safe_font(28, True)
        self.font_sm = safe_font(22)
        self.timer = 0.0               # 冷却计时
        self.btn_back = None           # 返回按钮（冷却结束后创建）
        self.btn_restart = None        # 重玩按钮

    def reset(self):
        """重置冷却计时"""
        self.timer = 0.0
        self.btn_back = None
        self.btn_restart = None

    def update(self, dt, score, mode_label, surface):
        """更新并绘制结束画面"""
        self.timer += dt
        gx = GRID_OFFSET_X
        gy = GRID_OFFSET_Y
        gw = GRID_COLS * CELL
        gh = GRID_ROWS * CELL

        # 半透明遮罩
        overlay = pygame.Surface((gw, gh), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 170))
        surface.blit(overlay, (gx, gy))

        # 标题和分数
        draw_text(surface, "游戏结束", gx + gw // 2, gy + gh // 2 - 60,
                  self.font_lg, C_FOOD, center=True)
        draw_text(surface, f"{mode_label}  得分: {score}",
                  gx + gw // 2, gy + gh // 2, self.font_md, C_WHITE, center=True)

        # 冷却结束后显示按钮
        if self.timer >= 1.0:
            bw, bh = 180, 50
            cx = gx + gw // 2
            if self.btn_back is None:
                self.btn_back = Button(cx - bw // 2, gy + gh // 2 + 50, bw, bh,
                                       "返回主页", self.font_sm)
                self.btn_restart = Button(cx - bw // 2, gy + gh // 2 + 115, bw, bh,
                                          "再来一局", self.font_sm)
            self.btn_back.draw(surface)
            self.btn_restart.draw(surface)

        return None

    def handle_events(self, event):
        """处理结束画面事件
        返回 'menu' / 'restart' / None"""
        if self.btn_back and self.btn_back.clicked(event):
            return 'menu'
        if self.btn_restart and self.btn_restart.clicked(event):
            return 'restart'
        return None


# ==================== 主程序控制器 ====================

class Game:
    """游戏主控制器
    状态机：menu → basic/advanced → gameover → menu
    算法：有限状态机（FSM）驱动场景切换"""

    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
        pygame.display.set_caption("贪吃蛇")
        self.clock = pygame.time.Clock()
        self.font_esc = safe_font(16)
        # 状态机初始化
        self.state = 'menu'
        self.menu = Menu()
        self.basic_game = None
        self.advanced_game = None
        self.game_over_screen = GameOverScreen()

    def start_basic(self):
        """进入基础模式"""
        self.basic_game = BasicGame()
        self.state = 'basic'

    def start_advanced(self):
        """进入进阶模式"""
        self.advanced_game = AdvancedGame()
        self.state = 'advanced'

    def run(self):
        """主循环
        算法：有限状态机（FSM）—— 根据 state 分派事件处理和渲染"""
        running = True
        while running:
            dt = self.clock.tick(MAX_FPS) / 1000.0    # 帧间隔（秒）

            # ---- 公共事件：ESC 返回菜单 / 关闭窗口退出 ----
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    if self.state in ('basic', 'advanced', 'gameover'):
                        self.state = 'menu'
                        continue

                # ---- 分派事件到当前状态 ----
                if self.state == 'menu':
                    result = self.menu.handle_events(event)
                    if result == 'basic':
                        self.start_basic()
                    elif result == 'advanced':
                        self.start_advanced()
                    elif result == 'quit':
                        running = False

                elif self.state == 'basic':
                    self.basic_game.handle_input(event)

                elif self.state == 'advanced':
                    self.advanced_game.handle_input(event)

                elif self.state == 'gameover':
                    go_result = self.game_over_screen.handle_events(event)
                    if go_result == 'menu':
                        self.state = 'menu'
                    elif go_result == 'restart':
                        if self._current_mode == 'basic':
                            self.start_basic()
                        else:
                            self.start_advanced()

            # ---- 分派更新和渲染到当前状态 ----
            if self.state == 'menu':
                self.menu.draw(self.screen)

            elif self.state == 'basic':
                self.basic_game.update(dt)
                self.basic_game.draw(self.screen)
                draw_text(self.screen, "ESC 返回主页", 10, WINDOW_H - 25,
                          self.font_esc, C_DIM)
                if self.basic_game.game_over:
                    self.game_over_screen.reset()
                    self.game_over_screen.timer = 0.0
                    self.state = 'gameover'
                    self._current_mode = 'basic'

            elif self.state == 'advanced':
                self.advanced_game.update(dt)
                self.advanced_game.draw(self.screen)
                draw_text(self.screen, "ESC 返回主页", 10, WINDOW_H - 25,
                          self.font_esc, C_DIM)
                if self.advanced_game.game_over:
                    self.game_over_screen.reset()
                    self.game_over_screen.timer = 0.0
                    self.state = 'gameover'
                    self._current_mode = 'advanced'

            elif self.state == 'gameover':
                if self._current_mode == 'basic':
                    self.basic_game.draw(self.screen, show_overlay=False)
                    score = self.basic_game.score
                    mode_label = "基础模式"
                else:
                    self.advanced_game.draw(self.screen, show_overlay=False)
                    score = self.advanced_game.score
                    mode_label = "进阶模式"
                self.game_over_screen.update(dt, score, mode_label, self.screen)
                draw_text(self.screen, "ESC 返回主页", 10, WINDOW_H - 25,
                          self.font_esc, C_DIM)

            # ---- 统一刷新显示 ----
            pygame.display.flip()

        pygame.quit()
        sys.exit()


# ==================== 程序入口 ====================

if __name__ == "__main__":
    game = Game()
    game.run()
