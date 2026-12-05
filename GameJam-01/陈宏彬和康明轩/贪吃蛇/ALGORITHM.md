# 贪吃蛇游戏 — 算法说明

本文档详细解析游戏中使用的核心数据结构与算法设计思路。

> 本文档对应 `src/` 下的模块化版本。各章节标注了实现所在文件：
> `config.py`（常量）、`utils.py`（工具）、`ui.py`（按钮）、
> `menu.py` / `basic_game.py` / `advanced_game.py` / `game_over.py`（四个场景）、
> `game.py`（状态机与主循环）。
> 与旧版单文件实现的差异见 README 第十节。

---

## 一、整体架构：有限状态机（FSM）

### 算法描述
游戏主控制器 `Game` 采用**有限状态机**（Finite State Machine）驱动场景切换。

### 状态定义
```
menu ──→ basic / advanced ──→ gameover ──→ menu
  ↑                                              │
  └──────────────────────────────────────────────┘
```

| 状态名       | 对应类             | 职责                 |
|--------------|--------------------|----------------------|
| `menu`       | `Menu`             | 显示主菜单，处理按钮点击 |
| `basic`      | `BasicGame`        | 基础模式游戏逻辑       |
| `advanced`   | `AdvancedGame`     | 进阶模式游戏逻辑       |
| `gameover`   | `GameOverScreen`   | 游戏结束画面与按钮交互  |

### 算法优势
- 各场景相互隔离，职责单一
- 事件分发逻辑清晰：主循环根据 `self.state` 将事件路由到对应处理器
- 易于扩展新状态（如设置页面、排行榜等）

---

## 二、蛇身移动：双端队列（deque）

### 数据结构
```python
self.snake = deque([(cx, cy), (cx-1, cy), (cx-2, cy)])
#  头部 ← appendleft              pop → 尾部
```

### 算法描述
- **蛇头移动**：在 deque 头部插入新坐标 → `appendleft((nx, ny))`，O(1)
- **蛇尾移除**：不吃食物时从 deque 尾部弹出 → `pop()`，O(1)
- **蛇身增长**：不吃食物时本应 pop 尾部，改为不 pop，蛇自然变长

### 时间复杂度
- 移动一格：O(1)（头插 + 尾删）
- 遍历蛇身：O(n)（n 为蛇长）

### 为何不用 list？
- list 头部插入 `insert(0, x)` 为 O(n)，蛇越长越慢
- deque 两端操作均为 O(1)，性能稳定

---

## 三、碰撞检测：哈希集合（set）

### 数据结构
```python
self.occupied = set(self.snake)   # 蛇身坐标集合
self.obstacle_set = set()         # 障碍物坐标集合（进阶模式）
```

### 算法描述
**基础模式**：撞到边界或自身都会死亡
```python
# 边界碰撞
if nx < 0 or nx >= GRID_COLS or ny < 0 or ny >= GRID_ROWS:
    self.game_over = True

# 自身碰撞
if (nx, ny) in self.occupied:     # O(1) 查找
    self.game_over = True
```

**进阶模式**：撞到自身、障碍物或边界（无穿墙增益时）死亡
```python
if (nx, ny) in self.occupied:     # 自身碰撞
    self.game_over = True
if (nx, ny) in self.obstacle_set: # 障碍碰撞
    self.game_over = True
```

### 时间复杂度
- 查找：O(1) 平均情况（哈希表直接寻址）
- 插入/删除：O(1)

### 追尾问题处理

旧版做法是"先把蛇尾 pop 掉，再检查新蛇头是否撞到蛇身"，追尾因此自然合法，
但一旦需要"护盾挡下碰撞后取消移动"，尾巴已经被删掉，蛇会莫名缩短一格。
现在改为**先判定、后移动**：

```python
# 1. 先算新蛇头坐标
nx, ny = hx + dx, hy + dy
eating = (nx, ny) in self.foods

# 2. 判定自身碰撞，但显式放行"追尾"
self_collision = (nx, ny) in self.occupied
if self_collision and not eating and (nx, ny) == self.snake[-1]:
    self_collision = False        # 尾巴本帧会移开，允许进入

# 3. 碰撞成立时：有护盾则碎盾并取消本次移动，否则死亡
if self_collision or (nx, ny) in self.obstacle_set:
    if self.buffs['shield'] > 0:
        self.buffs['shield'] = 0
        return                    # 蛇停在原地，不移动、不缩短
    self.game_over = True
    return

# 4. 确认安全后才真正移动
if not eating:
    self.occupied.discard(self.snake.pop())
self.snake.appendleft((nx, ny))
self.occupied.add((nx, ny))
```

这样既保留了"追尾合法"的正确行为，也保证护盾生效时棋盘状态完全不变。

---

## 四、食物生成：集合差集 + 随机选取

### 算法描述
```
可用格子 = 全集 - 蛇身集合 - 障碍物集合 - 已有食物集合
```

代码实现：
```python
used = self.occupied | self.obstacle_set | set(self.foods.keys())
available = [(x, y) for x in range(COLS) for y in range(ROWS)
             if (x, y) not in used]
food_pos = random.choice(available)
```

### 时间复杂度
- 集合合并：O(A + B + C)
- 遍历筛选：O(ROWS × COLS)
- 随机选取：O(1)

### 设计要点
- 保证食物不会生成在蛇身或障碍物上
- 进阶模式支持多食物共存（dict 存储 `{坐标: 食物类型}`）

---

## 五、食物种类生成：加权随机选择（轮盘赌算法）

### 算法描述
`random.choices` 使用**轮盘赌选择**（Roulette Wheel Selection）：

```
食物权重：
  normal: 55  ████████████████████████████████████████████████
  bonus:  15  ███████████████
  slow:   10  ██████████
  wall_pass: 8  ████████
  shield:  7  ███████
  magnet:  5  █████
  总权重 = 100
```

每次生成食物时：
1. 先按权重随机抽取食物种类
2. 再在空闲格子中随机选取位置

### 代码
```python
food_type = random.choices(
    self.food_names,
    weights=self.food_weights,
    k=1
)[0]
```

### 算法特点
- 权重越大，被选中概率越高
- 保证食物种类的多样性与平衡性
- 可动态调整权重控制稀有度

---

## 六、方向控制：双缓冲方向（next_dir）

### 问题场景
若只用一个 `direction` 变量，在同一帧内连续按两次键（如先上再左），会导致：
```
direction = UP → direction = LEFT（与 UP 不相反，合法）
但实际效果是蛇头向左转，而非先向上再向左
```

更严重的是，若连续按 上→下，第二次校验 `opposite(DOWN, UP)` 为 True，会被拒绝。
但如果按 上→左→下（同一帧），`direction` 先变 UP，再变 LEFT（与 UP 不反，合法），再变 DOWN（与 LEFT 不反，合法），最终 `direction = DOWN`，而蛇原来向右，相当于直接掉头！

### 算法描述
引入 `next_dir` 作为缓冲：
```python
# 按键事件中：只校验新方向与 next_dir 是否相反
if not opposite(new_dir, self.next_dir):
    self.next_dir = new_dir

# 移动时：才将 next_dir 提交给 direction
self.direction = self.next_dir
```

### 效果
- 同一帧内多次按键，只有第一次生效（后续按键基于已缓冲的 next_dir 校验）
- 彻底杜绝同帧掉头 bug

---

## 七、磁铁效果：贪心策略

### 算法描述
对场上每种食物，计算其到蛇头的曼哈顿距离，优先缩小较大维度的差距：

```python
diff_x = head_x - food_x
diff_y = head_y - food_y

if abs(diff_x) >= abs(diff_y):
    dx = sign(diff_x)   # 沿 x 轴靠拢
else:
    dy = sign(diff_y)   # 沿 y 轴靠拢
```

### 时间复杂度
- O(F)，F 为当前场上食物数量
- 每帧对所有食物执行一次

### 合法性校验
食物移动后需检查：
1. 新坐标在网格范围内
2. 不与蛇身重叠
3. 不与障碍物重叠
4. 不与其他食物重叠

任一条件不满足 → 食物保持原位

---

## 八、关卡递进：分段线性函数

### 算法描述
关卡配置表为一系列 `(分数阈值, 速度, 障碍物数)` 元组：
```python
LEVEL_CONFIG = [
    (0,   7,  0),    # 0 分起
    (20,  8,  4),    # 20 分起
    (45,  9,  8),    # 45 分起
    ...
]
```

计算当前关卡时，从高到低匹配分数阈值，命中即取该档位；一档都没命中就是第 1 关：
```python
def get_current_level(self):
    level = 1
    for idx, (threshold, _, _) in enumerate(LEVEL_CONFIG):
        if self.score >= threshold:
            level = idx + 1
    return level

# score=0 → 1 关；score=20 → 2 关；score=150 → 6 关
```

> **为什么不用"lvl 从 1 开始、每命中一档 +1"？**
> 那样 0 分时第一档 `(0, 7, 0)` 也会命中，`lvl` 变成 2，
> 于是开局直接第 2 关、4 个障碍、速度 8，和设计表对不上。
> 现在用"档位下标 + 1"作为关卡号，第一档就是第 1 关，语义和表格一致。

### 障碍补充：差值补偿算法
升级时，计算新关卡所需障碍数与当前已有数量的差值，按需补充：
```python
to_add = target_count - len(self.obstacles)
for _ in range(max(0, to_add)):
    self.spawn_obstacle()
```

### 算法特点
- 难度曲线平滑可控
- 关卡切换无感知（自动计算，无需手动触发）
- 障碍物只增不减，保证难度单调递增

---

## 九、障碍物放置：安全区校验

### 算法描述
障碍物随机生成时，必须排除蛇头周围 5 格范围内的位置（曼哈顿距离）：
```python
safe = [(x, y) for x, y in free
        if abs(x - hx) + abs(y - hy) > 5]
```

### 设计意图
- 防止障碍物直接出现在蛇头移动路径上，导致"开局即死"的不公平体验
- 5 格安全距离给玩家足够的反应时间

### 时间复杂度
- O(GRID_COLS × GRID_ROWS) 最坏情况（需遍历全部格子筛选）

---

## 十、增益计时器：固定步长衰减

### 算法描述
每个增益效果有一个剩余时间（毫秒），每帧按 dt 递减：
```python
def update_buff_timers(self, dt_ms):
    for key in self.buffs:
        if self.buffs[key] > 0:
            self.buffs[key] = max(0, self.buffs[key] - dt_ms)
```

### 增益类型与效果

| 增益名     | 触发方式       | 效果                           | 持续时间 |
|------------|----------------|--------------------------------|----------|
| slow       | 吃减速食物     | 当前速度 -3（最低 4）          | 6 秒     |
| wall_pass  | 吃穿墙食物     | 撞边界时从另一侧出现           | 6 秒     |
| shield     | 吃护盾食物     | 抵消一次碰撞（自身/障碍/边界） | 6 秒     |
| magnet     | 吃磁铁食物     | 所有食物每移动一步向蛇头靠拢 1 格 | 6 秒   |

### 碰撞优先级
当多种碰撞同时可能发生时，按以下顺序处理：
1. 边界碰撞（检查 wall_pass，有则取模穿墙）
2. 自身碰撞（检查 shield）
3. 障碍碰撞（检查 shield）

护盾抵消碰撞后立即清零，**并且本次移动整体取消** —— 蛇停在原地，
不会把蛇头写进墙外或障碍物格子里（旧版在这里会让蛇头越界，已修复）。
所以持盾撞墙的正确表现是：护盾碎裂、蛇停在墙前一格，下次再撞就真的死了。

---

## 十一、游戏结束遮罩：双缓冲绘制

### 问题
游戏结束时，若 `BasicGame.draw()` 和 `GameOverScreen.update()` 都绘制半透明遮罩，会导致遮罩叠加变深（双层遮罩 bug）。

### 解决方案
给游戏类的 `draw()` 方法添加 `show_overlay` 参数：
```python
def draw(self, surface, show_overlay=True):
    ...
    if self.game_over and show_overlay:
        # 绘制遮罩
```

当状态为 `gameover` 时，主控制器传 `show_overlay=False`，由 `GameOverScreen` 统一绘制遮罩，避免重复。

---

## 十二、字体安全加载：try-except 降级策略

### 问题
Windows 系统下，`pygame.font.SysFont` 在枚举注册表字体时，可能因某些注册表条目类型为 int 而非 str，导致 `ntpath.splitext` 抛出 `TypeError`。

### 算法描述
```python
# 候选字体文件（Windows / macOS / Linux 各备几个）
FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc",      # 微软雅黑
    "C:/Windows/Fonts/simhei.ttf",    # 黑体
    "C:/Windows/Fonts/simsun.ttc",    # 宋体
    "/System/Library/Fonts/PingFang.ttc",                          # macOS
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",      # Linux
]

# 候选系统字体名
FONT_SYS_NAMES = ["microsoftyahei", "simhei", "pingfangsc",
                  "notosanscjksc", "wenquanyizenhei", ...]


def safe_font(size, bold=False):
    # 1) 逐个尝试字体文件
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                f = pygame.font.Font(path, size)
                f.set_bold(bold)
                f.render("测", True, C_WHITE)      # 试渲染
                return f
            except Exception:
                continue
    # 2) 逐个尝试 SysFont
    for name in FONT_SYS_NAMES:
        try:
            f = pygame.font.SysFont(name, size, bold=bold)
            f.render("测", True, C_WHITE)
            return f
        except Exception:
            continue
    # 3) 最终回退（不支持中文，但至少不崩溃）
    return pygame.font.Font(None, size)
```

### 设计要点
- 优先按**已知路径**直接加载字体文件，绕开 `SysFont` 枚举系统字体的坑
- 每次加载后做一次中文试渲染，确保这个字体**真的**能画出汉字
- 多级降级策略：字体文件 → SysFont（多个候选）→ pygame 默认字体
- 默认字体不支持中文，但能保证程序不因字体问题崩溃

---

## 十三、按钮组件：点-矩形碰撞检测

### 算法描述
```python
def clicked(self, event):
    return (event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1                        # 左键
            and self.rect.collidepoint(event.pos))       # 点在矩形内
```

### 数据结构
- `pygame.Rect` 存储按钮的位置与尺寸
- `collidepoint((x, y))` 判断点是否在矩形内，O(1)

### 悬停高亮
每帧获取鼠标位置，判断是否在按钮矩形内，切换背景色：
```python
mx, my = pygame.mouse.get_pos()
hovered = self.rect.collidepoint(mx, my)
bg = C_BTN_HOVER if hovered else C_BTN_BG
```

---

## 十四、冷却机制：延迟显示按钮

### 算法描述
游戏结束后，按钮不立即创建，而是等待 1 秒冷却。计时放在 `tick(dt)` 里，
到点才创建按钮对象，`draw()` 只负责画已有按钮 —— 计时与绘制分离：
```python
def tick(self, dt):
    self.timer += dt
    if self.timer >= self.COOLDOWN and self.btn_back is None:
        self.btn_back = Button(...)      # 冷却结束才创建
        self.btn_restart = Button(...)

def draw(self, surface, score, mode_label, best_score=None):
    if self.timer >= self.COOLDOWN:
        self.btn_back.draw(surface)      # 没到时间就画"请稍候…"
```

### 设计意图
- 防止玩家死亡瞬间因情绪激动误点按钮
- 给玩家 1 秒时间接受结果

---

## 十五、总结：算法与数据结构速查表

| 模块             | 核心算法 / 数据结构                      | 时间复杂度  |
|------------------|------------------------------------------|-------------|
| 场景管理         | 有限状态机（FSM）                        | O(1) 状态切换 |
| 蛇身移动         | 双端队列（deque）头插尾删               | O(1)        |
| 碰撞检测         | 边界检测 + 哈希集合（set）查找         | O(1) 平均   |
| 食物生成         | 集合差集 + random.choice                 | O(ROWS×COLS)|
| 食物种类         | 加权随机（轮盘赌算法）                   | O(K) K=种类数|
| 方向控制         | 双缓冲方向（next_dir）                   | O(1)        |
| 磁铁效果         | 贪心策略（曼哈顿距离）                   | O(F) F=食物数|
| 关卡递进         | 分段线性函数 + 差值补偿                  | O(L) L=关卡数|
| 障碍放置         | 随机采样 + 安全区过滤（曼哈顿距离）      | O(ROWS×COLS)|
| 增益计时         | 固定步长衰减                             | O(B) B=增益种类|
| 遮罩绘制         | 双缓冲（show_overlay 参数）              | O(1)        |
| 字体加载         | 多级降级策略（字体文件→SysFont→默认）  | O(1)        |
| 按钮交互         | 点-矩形碰撞检测（pygame.Rect.collidepoint）| O(1)      |
| 冷却防误触       | 计时器延迟显示                           | O(1)        |
| 显示刷新         | 统一 flip() 避免闪烁                     | O(1)        |
| 暂停             | `paused` 标志短路 update，增益计时同步冻结 | O(1)        |

---

## 十六、模块化拆分（新增）

拆分原则是"**谁的数据谁负责**"：

| 模块 | 拥有什么 | 依赖谁 |
| --- | --- | --- |
| `config.py` | 所有常量（无逻辑） | 无 |
| `utils.py` | 字体、方向、通用绘制 | config |
| `ui.py` | 按钮 | config |
| `menu.py` / `basic_game.py` / `advanced_game.py` / `game_over.py` | 各自场景的状态与绘制 | config、utils、ui |
| `game.py` | 状态机、当前模式、最高分 | 四个场景 |

场景之间**互不 import**，只有 `game.py` 认识全部场景。
这样新增一个场景（例如排行榜）只需要写一个新类 + 在 `game.py` 加一个状态分支。

主循环也拆成了 `handle_event` / `update` / `render` 三个方法：职责清晰，
并且可以脱离主循环单独调用，便于调试和测试。
