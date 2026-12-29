#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""确认意见文案闸（2026-12-29 {{船长}}船长点定口径）：
   selfcheck（开航前自查 tx_czqryj）固定「同意开航。」
   meeting（航次会议 chj_yj_2）固定「已确认」
用法： confirm_text_gate.py selfcheck "同意开航。"
      confirm_text_gate.py meeting   "已确认"
      不符/多了字/少了句号 → 红、退出码 2，禁止填表提交。
"""
import sys

FIXED = {"selfcheck": "同意开航。", "meeting": "已确认"}


def main(argv):
    if len(argv) < 2 or argv[0] not in FIXED:
        print("用法: confirm_text_gate.py {selfcheck|meeting} <准备填入的确认意见>")
        return 2
    kind, txt = argv[0], argv[1]
    want = FIXED[kind]
    if txt.strip() != want:
        print("🔴 确认意见不合口径：%s 栏只许写「%s」，你准备写「%s」——禁自撰评价句" % (kind, want, txt.strip()[:60]))
        return 2
    print("✅ 确认意见合口径（%s＝「%s」）" % (kind, want))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
