#!/usr/bin/env python3
"""气象一键真读 —— 舟山气象短期预报「舟山沿海海面风力预报—中西部海域」原文。

为什么需要这个脚本（2026-12-18 226 实测教训，用户"为什么气象读不到？不可能"纠正）：
  zs121 是 SPA 单页应用。网页抓取工具（curl/WebFetch）直读 /h5/tqyb、/forecast、
  /forecast/publicWeather 只能拿到没正文的空壳，曾据此误报"读不到"并违规沿用
  旧航次旧日期的口径数据 —— 属执行走样。正确路径（规则早有，未执行）：
  浏览器连上 → goto 首页 → 点「短期预报」链接走 SPA 路由 → 等异步渲染 → 读正文。
  本脚本把该已验证路径固化，直接跑即输出原文，杜绝"读不到"借口。

用法：
  python3 read_weather.py
输出：JSON，zhongxibuhaiyu=中西部海域原文段、pub=发布时间；ok=false 即真没读到，
      此时按规则停下来让用户念数，禁止用旧数据顶替。
"""
import json
import re
import subprocess
import sys

CT = "/root/.codebuddy/skills/computer-use/scripts/computer_tool.py"


def act(payload):
    r = subprocess.run(
        [sys.executable, CT, json.dumps(payload, ensure_ascii=False)],
        capture_output=True, text=True, timeout=90,
    )
    out = (r.stdout or "").strip()
    try:
        return json.loads(out)
    except Exception:
        return {"raw": out, "stderr": (r.stderr or "").strip()}


def main():
    steps = []
    steps.append(("connect", act({"action": "browser_connect"})))
    steps.append(("home", act({"action": "browser_goto", "url": "https://www.zs121.com.cn/"})))
    # 必须从首页点链接走 SPA 路由；直接 goto /forecast/publicWeather 只能读到页脚空壳。
    click = act({"action": "browser_click",
                 "selector": 'a[href="/forecast/publicWeather"]'})
    steps.append(("click", click))
    if "error" in click:
        print(json.dumps({"ok": False, "stage": "click", "steps": steps}, ensure_ascii=False))
        sys.exit(1)
    act({"action": "browser_wait_network_idle", "timeout": 12})
    txt = act({"action": "browser_eval",
               "expression": "document.body.innerText"}).get("result", "") or ""
    m = re.search(r"中西部海域[：:]\s*([^\n]+)", txt)
    seg = m.group(1).strip() if m else ""
    pub = re.search(r"(\d{4}年\d{1,2}月\d{1,2}日\d{1,2}时\d{1,2}分发布)", txt)
    result = {
        "ok": bool(seg),
        "url": "https://www.zs121.com.cn/forecast/publicWeather",
        "pub": pub.group(1) if pub else "",
        "zhongxibuhaiyu": seg,
        "fulltext_len": len(txt),
    }
    print(json.dumps(result, ensure_ascii=False))
    if not seg:
        # 按路由重进仍读不到 → 停下让用户念数，禁止沿用旧数据。
        sys.exit(2)


if __name__ == "__main__":
    main()
