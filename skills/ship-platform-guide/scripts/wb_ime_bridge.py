#!/usr/bin/env python3
"""noVNC 按钮输入法切换桥：监听 X11 剪贴板中的专用指令，执行 fcitx5 切换并清空剪贴板。"""
import os, subprocess, time

ENV = dict(os.environ,
           DISPLAY=':0',
           DBUS_SESSION_BUS_ADDRESS='unix:path=/tmp/runtime-root/bus',
           HOME='/root')

def read_clip():
    try:
        r = subprocess.run(['timeout', '1', 'xclip', '-selection', 'clipboard', '-o'],
                           env=ENV, capture_output=True, timeout=2)
        if r.returncode == 0:
            return r.stdout.decode('utf-8', 'ignore')
    except Exception:
        pass
    return ''

def clear_clip():
    try:
        proc = subprocess.Popen(['xclip', '-selection', 'clipboard', '-i'],
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ENV)
        proc.stdin.write(b'')
        proc.stdin.close()
    except Exception:
        pass

def sh(cmd):
    subprocess.run(['bash', '-lc', cmd], env=ENV, timeout=3)

last_token = None
while True:
    txt = read_clip().strip()
    if txt in ('WB_IME_ZH', 'WB_IME_EN'):
        clear_clip()
        if txt == 'WB_IME_ZH':
            sh('fcitx5-remote -s pinyin; fcitx5-remote -o')
        else:
            sh('fcitx5-remote -c')
    time.sleep(0.25)
