# -*- coding: utf-8 -*-
"""sfx.py —— 攻击音效的加载与播放

【为什么单独一个文件】音频跟游戏流程无关，只接受一个名字（"paota"）然后响一声。
  拆出来以后 main.py 只管"什么时候该响"，这里只管"怎么响"。

【这个文件解决的三个问题】
  1. 没声卡也不能崩。mixer 初始化失败是常事，全部 try 住，失败就是静音版游戏。
  2. 不能一帧几十声。8 座塔同帧开火会把音量叠 8 倍，实际是"滋"一声噪音。
     两道闸：同名至少隔 3 帧、每帧最多 2 种不同的音。
  3. 不能每次都一模一样。每种塔有 3 个变体，随机挑一个播 ——
     同一个波形一秒重复三次，几分钟就烦；真人敲同一物体也不会每下相同。
"""

import os
import random

import pygame

SAMPLE_RATE = 22050       # 与 sfx_gen.py 一致，避免混音器重采样

# 播放音量（0~1）。整体偏小：攻击音是"背景节奏"，不该盖住玩家思考。
VOLUME = {
    "jinzhan":   0.20,    # 近战：打得最勤
    "yuancheng": 0.17,    # 远程：数量最多
    "paota":     0.30,    # 炮塔：开炮慢，可以让它"实"一点
    "bingta":    0.22,    # 冰塔：清脆，中等
}

MIN_GAP_FRAMES = 3        # 同种音效至少隔 3 帧（60fps 约 50ms），防机关枪式叠音
MAX_PER_FRAME = 2         # 一帧最多响 2 种不同的音效，防齐射时糊成噪音

_sounds = {}              # 名字 -> [Sound, Sound, Sound]（变体列表）
_ready = False
_frame_names = set()
_frame_seq = 0
_last_frame = {}

# 静音开关放模块级而不是 Game 里：按 R 重开会 new 一个 Game()，
# 存在 Game 里的静音状态会被一起重置 —— 刚静音、重开又响，很恼人。
_muted = False


def toggle_mute():
    """切换静音，返回切换后的状态（True = 现在静音）。"""
    global _muted
    _muted = not _muted
    if _muted:
        try:
            pygame.mixer.stop()   # 立刻掐掉正在响的，否则按 M 之后还有半声拖尾
        except Exception:
            pass
    return _muted


def is_muted():
    return _muted


def init():
    """初始化混音器并加载全部音效。返回 True 表示有声，False 表示静音降级。"""
    global _ready
    try:
        # pygame.init() 可能已用默认参数（44100/立体声）拉起 mixer，与我们的
        # 22050 wav 不一致，白让 SDL 重采样一遍。先关掉重开。
        try:
            pygame.mixer.quit()
        except Exception:
            pass
        pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=1, buffer=512)
        pygame.mixer.set_num_channels(16)

        folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sfx")
        for name, vol in VOLUME.items():
            found = []
            for v in (1, 2, 3):
                path = os.path.join(folder, f"{name}_{v}.wav")
                if os.path.exists(path):
                    s = pygame.mixer.Sound(path)
                    s.set_volume(vol)
                    found.append(s)
            if not found:
                single = os.path.join(folder, name + ".wav")   # 兼容单文件的老版本
                if os.path.exists(single):
                    s = pygame.mixer.Sound(single)
                    s.set_volume(vol)
                    found.append(s)
            if found:
                _sounds[name] = found
        _ready = bool(_sounds)
    except Exception:
        _ready = False
    return _ready


def available():
    return _ready


def begin_frame():
    """每帧开头调一次：帧号 +1，清空本帧配额。"""
    global _frame_seq
    _frame_seq += 1
    _frame_names.clear()


def play(name):
    """响一声。名字不存在 / 静音中 / 触发太密 / 本帧配额用完 —— 都安静跳过。

    【节流为什么按帧不按毫秒】按真实时间算的话，2 倍速时开火频率翻倍而真实
    时间没变，新增的那些开火全被吃掉；按帧算没有这个偏差，自动化测试（无头
    跑几百帧只用几毫秒）也能验证出真实行为。
    """
    if not _ready or _muted:
        return False
    variants = _sounds.get(name)
    if not variants:
        return False

    if _frame_seq - _last_frame.get(name, -9999) < MIN_GAP_FRAMES:
        return False                            # 闸①：同名太密
    if name not in _frame_names and len(_frame_names) >= MAX_PER_FRAME:
        return False                            # 闸②：本帧不同音效太多

    _last_frame[name] = _frame_seq
    _frame_names.add(name)
    random.choice(variants).play()
    return True


def sfx_of_tower(t):
    """这座塔开火该用哪个音效。

    level：0/1/2 = 远程塔三档 → yuancheng；3 = 炮塔；4 = 冰塔。
    近战塔走另一个列表，由 main 直接指定 "jinzhan"。
    """
    lv = getattr(t, "level", 0)
    if lv == 3 or lv == 5:   # v3.14：3=炮塔 5=火塔，都是爆炸系，共用 paota 音效
        return "paota"
    if lv == 4:
        return "bingta"
    return "yuancheng"
