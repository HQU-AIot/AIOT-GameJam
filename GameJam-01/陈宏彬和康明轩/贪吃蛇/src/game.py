"""主控制器：有限状态机（FSM）+ 主循环。

状态流转：
    menu ──→ basic / advanced ──→ gameover ──→ menu
      ↑                                          │
      └──────────────────────────────────────────┘

主循环被拆成四个可单独调用的方法（handle_event / update / render / run），
这样既方便阅读，也方便自动化脚本以固定步长驱动游戏（录制演示、截图）。
"""
import pygame

from .advanced_game import AdvancedGame
from .basic_game import BasicGame
from .config import C_DIM, MAX_FPS, WINDOW_CAPTION, WINDOW_H, WINDOW_W
from .game_over import GameOverScreen
from .menu import Menu
from .utils import draw_text, safe_font

# 状态常量
STATE_MENU = 'menu'
STATE_BASIC = 'basic'
STATE_ADVANCED = 'advanced'
STATE_GAMEOVER = 'gameover'

# 模式 → 结算画面上的中文名
MODE_LABELS = {'basic': '基础模式', 'advanced': '进阶模式'}


class Game:
    """游戏主控制器。"""

    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
        pygame.display.set_caption(WINDOW_CAPTION)
        self.clock = pygame.time.Clock()
        self.font_esc = safe_font(16)

        # 状态机
        self.state = STATE_MENU
        self.menu = Menu()
        self.basic_game = None
        self.advanced_game = None
        self.game_over_screen = GameOverScreen()

        # 本次运行的最高分（按模式分别记录，仅存内存，不写磁盘）
        self.best_scores = {'basic': 0, 'advanced': 0}
        self._current_mode = 'basic'
        self.running = True

    # ---------------- 状态切换 ----------------

    def start_basic(self):
        """开始一局基础模式。"""
        self.basic_game = BasicGame()
        self._current_mode = 'basic'
        self.state = STATE_BASIC

    def start_advanced(self):
        """开始一局进阶模式。"""
        self.advanced_game = AdvancedGame()
        self._current_mode = 'advanced'
        self.state = STATE_ADVANCED

    def back_to_menu(self):
        self.state = STATE_MENU

    def _enter_gameover(self, mode):
        """进入结算画面，并刷新该模式的最高分。"""
        self._current_mode = mode
        game = self.basic_game if mode == 'basic' else self.advanced_game
        best = max(self.best_scores[mode], game.score)
        self.best_scores[mode] = best
        self.game_over_screen.reset()
        self.state = STATE_GAMEOVER

    # ---------------- 事件 ----------------

    def handle_event(self, event):
        """把单个事件分派给当前状态处理。"""
        if event.type == pygame.QUIT:
            self.running = False
            return

        # ESC：任意游戏状态下一律回到主菜单
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.state in (STATE_BASIC, STATE_ADVANCED, STATE_GAMEOVER):
                self.back_to_menu()
                return

        if self.state == STATE_MENU:
            result = self.menu.handle_events(event)
            if result == 'basic':
                self.start_basic()
            elif result == 'advanced':
                self.start_advanced()
            elif result == 'quit':
                self.running = False

        elif self.state == STATE_BASIC:
            self.basic_game.handle_input(event)

        elif self.state == STATE_ADVANCED:
            self.advanced_game.handle_input(event)

        elif self.state == STATE_GAMEOVER:
            result = self.game_over_screen.handle_events(event)
            if result == 'menu':
                self.back_to_menu()
            elif result == 'restart':
                if self._current_mode == 'basic':
                    self.start_basic()
                else:
                    self.start_advanced()

    # ---------------- 更新 ----------------

    def update(self, dt):
        """按当前状态推进一帧逻辑。"""
        if self.state == STATE_BASIC:
            self.basic_game.update(dt)
            if self.basic_game.game_over:
                self._enter_gameover('basic')

        elif self.state == STATE_ADVANCED:
            self.advanced_game.update(dt)
            if self.advanced_game.game_over:
                self._enter_gameover('advanced')

        elif self.state == STATE_GAMEOVER:
            self.game_over_screen.tick(dt)

    # ---------------- 渲染 ----------------

    def render(self):
        """按当前状态绘制一帧，并统一 flip（避免闪烁）。"""
        if self.state == STATE_MENU:
            self.menu.draw(self.screen)

        elif self.state == STATE_BASIC:
            self.basic_game.draw(self.screen)
            draw_text(self.screen, "ESC 返回主页      P 暂停", 10,
                      WINDOW_H - 25, self.font_esc, C_DIM)

        elif self.state == STATE_ADVANCED:
            self.advanced_game.draw(self.screen)
            draw_text(self.screen, "ESC 返回主页      P 暂停", 10,
                      WINDOW_H - 25, self.font_esc, C_DIM)

        elif self.state == STATE_GAMEOVER:
            mode = self._current_mode
            if mode == 'basic':
                self.basic_game.draw(self.screen, show_overlay=False)
                score = self.basic_game.score
            else:
                self.advanced_game.draw(self.screen, show_overlay=False)
                score = self.advanced_game.score
            self.game_over_screen.draw(
                self.screen,
                score=score,
                mode_label=MODE_LABELS[mode],
                best_score=self.best_scores[mode],
            )
            draw_text(self.screen, "ESC 返回主页", 10, WINDOW_H - 25,
                      self.font_esc, C_DIM)

        pygame.display.flip()

    # ---------------- 主循环 ----------------

    def run(self):
        """主循环：事件 → 更新 → 渲染，直到窗口关闭。"""
        while self.running:
            dt = self.clock.tick(MAX_FPS) / 1000.0    # 帧间隔（秒）
            for event in pygame.event.get():
                self.handle_event(event)
            self.update(dt)
            self.render()
        pygame.quit()
