"""主菜单场景：选择"基础模式"或"进阶模式"。

状态机：menu → basic / advanced → menu
"""
import pygame

from .config import C_BG, C_DIM, C_TITLE, WINDOW_W
from .ui import Button
from .utils import draw_text, safe_font


class Menu:
    """首页选择菜单。"""

    def __init__(self):
        self.title_font = safe_font(56, True)
        self.sub_font = safe_font(18)
        self.btn_font = safe_font(28, True)

        # 两个模式按钮垂直居中排列
        bw, bh = 220, 60
        cx = WINDOW_W // 2
        self.btn_basic = Button(cx - bw // 2, 300, bw, bh, "基  础", self.btn_font)
        self.btn_adv = Button(cx - bw // 2, 400, bw, bh, "进  阶", self.btn_font)

    def draw(self, surface):
        surface.fill(C_BG)
        cx = WINDOW_W // 2

        # 标题（先画一层深色阴影，再画正文，形成立体感）
        shadow = self.title_font.render("贪 吃 蛇", True, (30, 60, 80))
        title = self.title_font.render("贪 吃 蛇", True, C_TITLE)
        surface.blit(shadow, shadow.get_rect(center=(cx + 3, 153)))
        surface.blit(title, title.get_rect(center=(cx, 150)))

        draw_text(surface, "选择游戏模式", cx, 230, self.sub_font, C_DIM, center=True)

        self.btn_basic.draw(surface)
        self.btn_adv.draw(surface)

        draw_text(surface, "游戏中按 ESC 可随时返回主页", cx, 530,
                  self.sub_font, C_DIM, center=True)

    def handle_events(self, event):
        """处理菜单事件。

        返回值：'basic' / 'advanced' / 'quit' / None（停留在菜单）
        """
        if event.type == pygame.QUIT:
            return 'quit'
        if self.btn_basic.clicked(event):
            return 'basic'
        if self.btn_adv.clicked(event):
            return 'advanced'
        return None
