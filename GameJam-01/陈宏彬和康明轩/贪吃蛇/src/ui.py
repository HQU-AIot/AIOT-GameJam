"""通用界面组件：可点击按钮。

算法：矩形命中检测（点-矩形碰撞），O(1)。
"""
import pygame

from .config import C_BTN_BG, C_BTN_BORDER, C_BTN_HOVER, C_WHITE


class Button:
    """矩形按钮：悬停高亮 + 描边 + 居中文字。"""

    def __init__(self, x, y, w, h, text, font):
        self.rect = pygame.Rect(x, y, w, h)
        self.text = text
        self.font = font

    def draw(self, surface):
        """绘制按钮：根据鼠标是否悬停切换底色。"""
        mx, my = pygame.mouse.get_pos()
        hovered = self.rect.collidepoint(mx, my)
        bg = C_BTN_HOVER if hovered else C_BTN_BG
        pygame.draw.rect(surface, bg, self.rect, border_radius=8)
        pygame.draw.rect(surface, C_BTN_BORDER, self.rect, width=2, border_radius=8)
        txt = self.font.render(self.text, True, C_WHITE)
        surface.blit(txt, txt.get_rect(center=self.rect.center))

    def clicked(self, event):
        """判断本次事件是否为"在该按钮上的鼠标左键按下"。"""
        return (event.type == pygame.MOUSEBUTTONDOWN
                and event.button == 1
                and self.rect.collidepoint(event.pos))
