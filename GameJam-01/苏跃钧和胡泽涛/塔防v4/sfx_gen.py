# -*- coding: utf-8 -*-
"""sfx_gen.py —— 生成四种塔的攻击音效（纯标准库，不需要 numpy）

【这一版为什么整个重写】
  上一版是"正弦扫频 + 指数衰减"，听起来像电子游戏机里的"哔""嘀"，
  原因很明确：真实世界的撞击声，能量主要在【噪声】上，正弦只占很小一部分。
  纯正弦 = 合成器音色 = 假。所以这一版全部改成：
      噪声（或非谐波正弦）→ 谐振器/滤波器 → 包络
  这才是做打击音的常规路子。

四种材质，靠"激励 + 共振峰"区分，而不是靠音高：
    jinzhan   木头/闷：宽带噪声 + 380/950Hz 两个共振峰
    yuancheng 气流/弹射：噪声 + 2800→1400Hz 滑动共振（音高下坠 = "嗖"）
    paota     爆炸：噪声低通 + 150Hz 低频体，拖尾最长
    bingta    金属/玻璃：钟的模态比 1 : 2.76 : 5.40，不是整数倍

每个音效生成 3 个变体（频率、时值各差 ±4%），游戏里随机挑一个播。
【为什么非要变体】同一个波形一秒重复三次，几分钟就会让人烦——
  真人敲同一个物体也不会每下完全一样。这是"听久了不难听"的关键。

用法：  python sfx_gen.py
"""

import math
import os
import random
import struct
import wave

RATE = 22050
PEAK = 0.55          # 峰值留余量：多个音可能同帧叠在一起


# ---------------- 基础工具 ----------------

def _resonator(x, f0, q, sweep_to=None):
    """二阶带通谐振器（RBJ cookbook 公式）。给什么频率就只让什么频率过。

    这是做出"材质感"的核心：噪声本身是一片"沙"，过了谐振器才有音高和形状。
    f0 / sweep_to 不同 -> 音高滑动的"嗖"。
    """
    n = len(x)
    y = [0.0] * n
    x1 = x2 = y1 = y2 = 0.0
    for i in range(n):
        f = f0 if sweep_to is None else f0 + (sweep_to - f0) * (i / max(1, n - 1))
        w0 = 2 * math.pi * f / RATE
        alpha = math.sin(w0) / (2 * q)
        a0 = 1 + alpha
        b0, b2 = alpha / a0, -alpha / a0
        a1 = -2 * math.cos(w0) / a0
        a2 = (1 - alpha) / a0
        xn = x[i]
        yn = b0 * xn + b2 * x2 - a1 * y1 - a2 * y2      # b1 恒为 0
        y[i] = yn
        x2, x1 = x1, xn
        y2, y1 = y1, yn
    return y


def _lowpass(x, fc, order=2):
    """一阶 RC 低通串联 order 次。砍掉高频，声音变"闷"。"""
    a = 1 - math.exp(-2 * math.pi * fc / RATE)
    y = list(x)
    for _ in range(order):
        prev = 0.0
        for i in range(len(y)):
            prev += a * (y[i] - prev)
            y[i] = prev
    return y


def _noise(n, seed):
    rnd = random.Random(seed)
    return [rnd.uniform(-1, 1) for _ in range(n)]


def _env(n, tau, attack=0.0015):
    """起音极快（1.5ms）+ 指数衰减。打击乐的包络就长这样。"""
    out = []
    for i in range(int(attack * RATE)):
        out.append(i / (attack * RATE) if i < n else 0.0)
    for i in range(len(out), n):
        t = i / RATE
        out.append(math.exp(-(t - attack) / tau))
    return out[:n]


def _mix(*parts):
    """把几段等长信号按权重叠起来。"""
    n = len(parts[0][0])
    out = [0.0] * n
    for sig, w in parts:
        for i in range(n):
            out[i] += sig[i] * w
    return out


def _write(name, samples):
    n = len(samples)
    tail = min(int(0.005 * RATE), n)
    for k in range(tail):                      # 尾部强制淡出，防爆音
        samples[n - tail + k] *= (tail - k) / tail
    top = max(abs(s) for s in samples) or 1.0
    gain = PEAK / top

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sfx")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        buf = bytearray()
        for s in samples:
            buf += struct.pack("<h", int(max(-1.0, min(1.0, s * gain)) * 32767))
        w.writeframes(bytes(buf))
    return path


# ---------------- 四种塔 ----------------

def make_jinzhan(v):
    """近战塔：木头被砸的"嗒"。噪声 + 两个中频共振峰，拖尾很短。"""
    dur = 0.070 * (1 + 0.04 * v)
    n = int(dur * RATE)
    src = _noise(n, 100 + v)
    body = _resonator(src, 300 * (1 + 0.03 * v), 6.0)
    snap = _resonator(src, 700 * (1 + 0.04 * v), 9.0)
    sig = _mix((body, 1.0), (snap, 0.45))
    return [s * e for s, e in zip(sig, _env(n, 0.018))]


def make_yuancheng(v):
    """远程塔：弹出去的气流声"嗖"。共振频率一路下滑，就是音高下坠。"""
    dur = 0.050 * (1 + 0.05 * v)
    n = int(dur * RATE)
    src = _noise(n, 200 + v)
    air = _resonator(src, 2800 * (1 + 0.05 * v), 4.5, sweep_to=1400 * (1 + 0.03 * v))
    click = _resonator(src, 1600, 10.0)
    sig = _mix((air, 1.0), (click, 0.30))
    return [s * e for s, e in zip(sig, _env(n, 0.012))]


def make_paota(v):
    """炮塔：爆炸的"砰"。低频体 + 低通噪声，拖尾最长。"""
    dur = 0.155 * (1 + 0.04 * v)
    n = int(dur * RATE)
    src = _noise(n, 300 + v)
    # ① 低频体：正弦，音高快速下坠，给"砰"的重量（150Hz，小喇叭也放得出）
    f0 = 150 * (1 + 0.03 * v)
    phase, low = 0.0, []
    for i in range(n):
        t = i / RATE
        f = f0 * math.exp(-t / 0.045) + 62          # 从 ~150Hz 坠到 62Hz
        phase += 2 * math.pi * f / RATE
        low.append(math.sin(phase))
    # ② 爆炸噪声：低通后像"呼"的一团，不是"嘶"
    blast = [s * e for s, e in zip(_lowpass(src, 520, 2), _env(n, 0.050))]
    # ③ 起音：前 20ms 的高频喷气
    hiss = _resonator(src, 2400, 2.0)
    hiss = [s * math.exp(-(i / RATE) / 0.007) for i, s in enumerate(hiss)]
    sig = _mix((low, 0.55), (blast, 1.0), (hiss, 0.35))
    return [s * e for s, e in zip(sig, _env(n, 0.060, 0.001))]


def make_bingta(v):
    """冰塔：玻璃/钟的"叮"。非谐波模态比是金属味的来源。"""
    dur = 0.170 * (1 + 0.05 * v)
    n = int(dur * RATE)
    f = 900 * (1 + 0.03 * v)
    # 钟的模态比 1 : 2.76 : 5.40 : 8.93，都不是整数倍 → 一听就是金属
    modes = [(1.00, 1.00, 0.070),
             (2.76, 0.42, 0.045),
             (5.40, 0.20, 0.025),
             (8.93, 0.09, 0.014)]
    sig = [0.0] * n
    for ratio, amp, tau in modes:
        phase = 0.0
        inc = 2 * math.pi * f * ratio / RATE
        for i in range(n):
            phase += inc
            sig[i] += amp * math.sin(phase) * math.exp(-(i / RATE) / tau)
    return [s * e for s, e in zip(sig, _env(n, 0.080, 0.0008))]


if __name__ == "__main__":
    print("生成攻击音效（每种 3 个变体）->")
    for maker, name in [(make_jinzhan, "jinzhan"),
                        (make_yuancheng, "yuancheng"),
                        (make_paota, "paota"),
                        (make_bingta, "bingta")]:
        for v in range(3):
            p = _write(f"{name}_{v + 1}.wav", maker(v))
            print(f"  {name}_{v + 1}.wav")
    print("完成。想改音色就调上面四个 make_xxx() 里的频率和 tau，重跑本脚本。")
