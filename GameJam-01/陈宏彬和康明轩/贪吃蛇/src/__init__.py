"""贪吃蛇游戏 —— 源码包。

模块职责一览：
    config          全局常量与可调参数（窗口、网格、颜色、食物表、关卡表）
    utils           工具函数（中文字体安全加载、方向判断、文字绘制）
    ui              通用界面组件（按钮）
    menu            主菜单场景
    basic_game      基础模式（经典玩法）
    advanced_game   进阶模式（多食物 / 障碍物 / 增益 / 关卡）
    game_over       结算画面
    game            主控制器：有限状态机 + 主循环
"""
import os

# 必须在本包任何模块 import pygame 之前执行：
# 启用 freetype 字体后端，避免部分 .ttc 中文字体在默认后端下渲染异常。
os.environ.setdefault("PYGAME_FREETYPE", "1")

__version__ = "1.1.0"
__all__ = ["game"]
