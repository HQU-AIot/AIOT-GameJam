"""结算画面：显示本局成绩，并提供"返回主页 / 再来一局"两个按钮。

防误触设计：结束后 1 秒内不显示按钮（冷却计时），避免死亡瞬间误点。
"""
from .config import C_DIM, C_FOOD, C_GOLD, C_WHITE, GRID_OFFSET_X, GRID_OFFSET_Y
from .ui import Button
from .utils import draw_dim_overlay, draw_text, grid_rect, safe_font


class GameOverScreen:
    """结算画面（两种模式共用）。"""

    COOLDOWN = 1.0          # 按钮出现前的冷却秒数

    def __init__(self):
        self.font_lg = safe_font(48, True)
        self.font_md = safe_font(28, True)
        self.font_sm = safe_font(22)
        self.reset()

    def reset(self):
        """重置冷却计时与按钮。"""
        self.timer = 0.0
        self.btn_back = None
        self.btn_restart = None

    def tick(self, dt):
        """推进冷却计时；到点后创建两个按钮。"""
        self.timer += dt
        if self.timer >= self.COOLDOWN and self.btn_back is None:
            _, _, gw, gh = grid_rect()
            cx = GRID_OFFSET_X + gw // 2
            cy = GRID_OFFSET_Y + gh // 2
            bw, bh = 180, 50
            self.btn_back = Button(cx - bw // 2, cy + 65, bw, bh,
                                   "返回主页", self.font_sm)
            self.btn_restart = Button(cx - bw // 2, cy + 125, bw, bh,
                                      "再来一局", self.font_sm)

    def draw(self, surface, score, mode_label, best_score=None):
        """绘制结算画面。"""
        gx, gy = GRID_OFFSET_X, GRID_OFFSET_Y
        _, _, gw, gh = grid_rect()
        cx = gx + gw // 2
        cy = gy + gh // 2

        draw_dim_overlay(surface, 170)

        draw_text(surface, "游戏结束", cx, cy - 90, self.font_lg, C_FOOD,
                  center=True)
        draw_text(surface, f"{mode_label}  得分: {score}", cx, cy - 20,
                  self.font_md, C_WHITE, center=True)
        if best_score is not None:
            draw_text(surface, f"最高分: {best_score}", cx, cy + 20,
                      self.font_sm, C_GOLD, center=True)

        # 冷却结束后才显示按钮
        if self.timer >= self.COOLDOWN and self.btn_back is not None:
            self.btn_back.draw(surface)
            self.btn_restart.draw(surface)
        else:
            draw_text(surface, "请稍候…", cx, cy + 80, self.font_sm, C_DIM,
                      center=True)

    def handle_events(self, event):
        """返回 'menu' / 'restart' / None。"""
        if self.btn_back and self.btn_back.clicked(event):
            return 'menu'
        if self.btn_restart and self.btn_restart.clicked(event):
            return 'restart'
        return None
