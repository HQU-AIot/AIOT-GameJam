@echo off
chcp 65001 >nul
title 塔防 v3.24
cd /d "%~dp0"

rem ============================================================
rem run.bat —— 双击就能玩
rem
rem 【为什么要写死 Python 路径】
rem   你机器上装 pygame 的是 Python 3.14（pygame-ce 2.5.8）。
rem   直接写 "python main.py" 会去 PATH 里找，PATH 里可能是别的版本，
rem   那个版本没装 pygame，双击只会闪一下英文报错。
rem ============================================================

echo ================================================
echo  塔防 v3.24
rem 只认这一行版本号：窗口标题、右下角、日志三处会一起对齐，
rem 方便你一眼确认玩的是不是这个目录里的文件。
echo  目录：%~dp0
echo ================================================
echo.

rem ① 优先用本机装了 pygame 的那个 Python 3.14
set "PY=C:\Users\sss\AppData\Local\Programs\Python\Python314\python.exe"
if exist "%PY%" (
    "%PY%" main.py
    goto :end
)

rem ② 退路：PATH 里的 python，但要先确认它真的装得上 pygame
python -c "import pygame" >nul 2>&1
if %errorlevel%==0 (
    python main.py
    goto :end
)

echo [ERROR] 没找到装了 pygame 的 Python。
echo         装一个：python -m pip install pygame-ce

:end
echo.
echo 游戏已退出。按任意键关闭这个窗口。
pause >nul
