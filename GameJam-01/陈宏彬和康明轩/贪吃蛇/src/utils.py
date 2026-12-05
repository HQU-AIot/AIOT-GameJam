"""工具函数：中文字体安全加载、方向判断、文字绘制。

这些函数与具体游戏逻辑无关，可被任意场景复用。
"""
import os

import pygame

from .config import (C_GRID_BG, C_GRID_LINE, C_TEXT, C_WHITE, CELL,
                     GRID_COLS, GRID_OFFSET_X, GRID_OFFSET_Y, GRID_ROWS)

# 常见中文字体文件（Windows / macOS / Linux），按优先级排列
FONT_CANDIDATES = [
    # Windows
    "C:/Windows/Fonts/msyh.ttc",      # 微软雅黑
    "C:/Windows/Fonts/msyhbd.ttc",    # 微软雅黑 Bold
    "C:/Windows/Fonts/simhei.ttf",    # 黑体
    "C:/Windows/Fonts/simsun.ttc",    # 宋体
    # macOS
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]

# 系统字体名（找不到字体文件时按顺序尝试）
FONT_SYS_NAMES = [
    "microsoftyahei", "simhei", "simsun",
    "pingfangsc", "heiti", "stheiti",
    "notosanscjksc", "notosanscjk", "wenquanyizenhei", "arialunicodems",
]


def safe_font(size, bold=False):
    """安全加载中文字体，失败时逐级回退，保证程序永不因字体崩溃。

    降级顺序（多级 try-except 策略）：
        1. 直接加载已知路径的中文字体文件（.ttc / .ttf）
        2. 用 pygame.font.SysFont 按系统字体名查找
        3. 最终回退 pygame 内置默认字体（不支持中文，但至少不崩溃）

    每加载一个候选都会先渲染一个汉字做"试渲染"，确认真的可用才返回。
    """
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                f = pygame.font.Font(path, size)
                f.set_bold(bold)
                f.render("测", True, C_WHITE)   # 试渲染：失败会抛异常
                return f
            except Exception:
                continue

    for name in FONT_SYS_NAMES:
        try:
            f = pygame.font.SysFont(name, size, bold=bold)
            f.render("测", True, C_WHITE)
            return f
        except Exception:
            continue

    # 最终回退（不支持中文，但至少不崩溃）
    return pygame.font.Font(None, size)


def opposite(d1, d2):
    """判断两个方向向量是否相反（分量之和为零即相反）。"""
    return d1[0] + d2[0] == 0 and d1[1] + d2[1] == 0


def grid_rect():
    """返回游戏棋盘区域 (x, y, w, h) 像素矩形。"""
    return (GRID_OFFSET_X, GRID_OFFSET_Y, GRID_COLS * CELL, GRID_ROWS * CELL)


def draw_grid(surface):
    """绘制棋盘：底色 + 网格线（基础/进阶两种模式共用）。"""
    gx, gy, gw, gh = grid_rect()
    pygame.draw.rect(surface, C_GRID_BG, (gx, gy, gw, gh))
    for i in range(GRID_COLS + 1):
        x = gx + i * CELL
        pygame.draw.line(surface, C_GRID_LINE, (x, gy), (x, gy + gh))
    for i in range(GRID_ROWS + 1):
        y = gy + i * CELL
        pygame.draw.line(surface, C_GRID_LINE, (gx, y), (gx + gw, y))


def draw_dim_overlay(surface, alpha=170):
    """在棋盘区域盖一层半透明黑幕（暂停/结束时用）。"""
    gx, gy, gw, gh = grid_rect()
    overlay = pygame.Surface((gw, gh), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, alpha))
    surface.blit(overlay, (gx, gy))


def draw_text(surface, text, x, y, font, color=C_TEXT, center=False):
    """在 (x, y) 处绘制一行文字；center=True 时以 (x, y) 为中心点。"""
    txt = font.render(text, True, color)
    if center:
        surface.blit(txt, txt.get_rect(center=(x, y)))
    else:
        surface.blit(txt, (x, y))
