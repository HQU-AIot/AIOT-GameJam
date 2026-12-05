"""贪吃蛇游戏 —— 启动入口。

用法（在项目根目录执行）：
    python main.py

游戏窗口 800×600，启动后进入主菜单，用鼠标点击"基础"或"进阶"开始。
"""
import os
import sys

# 把项目根目录加入模块搜索路径，
# 这样无论从哪个工作目录启动（双击 / 命令行）都能正确 import src 包。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.game import Game  # noqa: E402  （必须在 sys.path 设置之后导入）


def main():
    Game().run()


if __name__ == "__main__":
    main()
