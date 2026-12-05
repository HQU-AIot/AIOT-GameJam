# 深空扫雷终端版

该版本用于辅助运行、规则验证和学习，复用与鼠标版相同的 `Game` 规则。
活动的图形交互主要版本是 `mouse_version`。

## 启动

双击 `DeepSpaceMinesweeperConsole.exe`，或在 PowerShell 中运行：

```powershell
.\run.ps1
```

## 命令

```text
r 行 列    翻开格子
f 行 列    插旗或取消插旗
s 行 列    执行 3×3 脉冲扫描
n          重开当前难度
1          切换到 9×9
2          切换到 16×16
h          查看帮助
q          退出
```

坐标从 1 开始。

## 源码

- `src/game.h`：共享棋盘数据和游戏接口。
- `src/game.cpp`：共享游戏规则与算法。
- `src/console_main.cpp`：终端字符棋盘、命令解析和结果输出。

## 重新编译

```powershell
.\build.ps1
```
