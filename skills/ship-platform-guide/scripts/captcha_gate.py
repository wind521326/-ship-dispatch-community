#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证码图地址与有效性硬闸（captcha_gate）：治 GP-32 重犯（230改预离0500 三刷空图返工约2分钟）。

根因：凭印象拼 `/webpages/Verify_code.ashx?t=…`，接口回 200 空字节、
`complete=true` 但 `naturalWidth=0`，页面不报错，白刷三次。
GP-32 上次只写了「.../Verify_code.ashx」，没把前缀钉死，所以照踩。

本闸把「以 ulogin.html 里 id=Verify_codeImag 的 src 为唯一真相」做成机器判据：
  probe      <ulogin.html>              # 实读 img#Verify_codeImag 的 src，打印 CAPTCHA_URL
  assert-url <实际src> <ulogin.html>    # 核对刷新地址与 HTML 实读的路径前缀一致（允许 ?t= 变化）
  verify     <验证码截图.png>            # 核非全白像素占比，空图红灯（禁再刷第三次）
  --selftest
退出码：0=放行；1=拦住。
"""
import os
import re
import sys
from urllib.parse import urlsplit

RE_IMG = re.compile(r'<img[^>]*id=["\']Verify_codeImag["\'][^>]*>', re.I)
RE_SRC = re.compile(r'\bsrc=["\']([^"\']+)["\']', re.I)


def fail(msg):
    print("🔴 验证码硬闸拦住：" + msg)
    return 1


def ok(msg):
    print("✅ 验证码硬闸放行：" + msg)
    return 0


def html_src(html_path):
    if not os.path.isfile(html_path):
        raise FileNotFoundError("登录页 HTML 不存在：" + html_path)
    txt = open(html_path, encoding="utf-8", errors="replace").read()
    m = RE_IMG.search(txt)
    if not m:
        raise ValueError("登录页 HTML 找不到 id=Verify_codeImag 的 img 标签")
    s = RE_SRC.search(m.group(0))
    if not s:
        raise ValueError("img#Verify_codeImag 无 src 属性")
    return s.group(1)


def norm(url):
    """只比协议+主机+路径，忽略 ?t= 时间戳参数。"""
    u = urlsplit(url)
    return (u.scheme.lower(), u.netloc.lower(), u.path.rstrip("/"))


def cmd_probe(html_path):
    try:
        src = html_src(html_path)
    except Exception as e:
        return fail(str(e))
    if "/DataOperate/Verify_code.ashx" not in src:
        return fail("HTML 实读验证码地址异常（非 /DataOperate/Verify_code.ashx）：" + src)
    return ok("CAPTCHA_URL=" + src + "（唯一真相，禁凭印象拼路径）")


def cmd_assert_url(actual, html_path):
    try:
        truth = html_src(html_path)
    except Exception as e:
        return fail(str(e))
    if norm(actual) != norm(truth):
        return fail("刷新地址与 HTML 实读不一致：实际=%s，真相=%s；200 空字节/naturalWidth=0 即地址错，禁再刷第三次" %
                    (actual, truth))
    return ok("刷新地址与 HTML 实读一致：" + norm(truth)[2])


def cmd_verify(img_path):
    if not os.path.isfile(img_path):
        return fail("验证码截图不存在：" + img_path)
    try:
        from PIL import Image
        im = Image.open(img_path).convert("RGB")
        w, h = im.size
        if w < 20 or h < 10:
            return fail("验证码图尺寸过小 %dx%d（naturalWidth=0 同类：地址错，不是没刷新）" % (w, h))
        pix = list(im.getdata())
        nonwhite = sum(1 for r, g, b in pix if (r < 245 or g < 245 or b < 245))
        ratio = nonwhite / float(len(pix))
        if ratio < 0.005:
            return fail("验证码图几乎全白（非白像素 %.3f%%），属空图＝地址错，禁再刷第三次" % (ratio * 100))
    except ImportError:
        return fail("PIL 未安装，无法核验证码图有效性")
    return ok("验证码图有效（%dx%d，非白像素 %.1f%%），可原色 5~6 倍放大读码" % (w, h, ratio * 100))


def selftest():
    import tempfile
    t = tempfile.mkdtemp(prefix="captcha_gate_selftest_")
    html = os.path.join(t, "ulogin.html")
    open(html, "w", encoding="utf-8").write(
        '<html><body><img id="Verify_codeImag" src="https://hytx.cjris.com.cn:8085/DataOperate/Verify_code.ashx"></body></html>')
    from PIL import Image
    good = os.path.join(t, "code.png")
    Image.new("RGB", (80, 30), "white").save(good)
    # 画几笔非白像素
    im = Image.open(good)
    for x in range(10, 60):
        im.putpixel((x, 15), (0, 120, 0))
    im.save(good)
    blank = os.path.join(t, "blank.png")
    Image.new("RGB", (80, 30), "white").save(blank)
    cases = [
        ("probe 实读HTML真相", cmd_probe(html) == 0),
        ("assert-url 同路径不同时间戳放行",
         cmd_assert_url("https://hytx.cjris.com.cn:8085/DataOperate/Verify_code.ashx?t=123", html) == 0),
        ("assert-url 反例拼错/webpages/前缀拦住",
         cmd_assert_url("https://hytx.cjris.com.cn:8085/webpages/Verify_code.ashx?t=123", html) == 1),
        ("verify 正例有内容放行", cmd_verify(good) == 0),
        ("verify 反例全白空图拦住", cmd_verify(blank) == 1),
    ]
    for name, good_ in cases:
        print(("  ✅ " if good_ else "  ❌ ") + name)
    bad = [n for n, g in cases if not g]
    print("SELFTEST %s（%d/%d）" % ("PASS" if not bad else "FAIL", len(cases) - len(bad), len(cases)))
    return 1 if bad else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] == "--selftest":
        sys.exit(selftest())
    cmd = a[0]
    if cmd == "probe" and len(a) >= 2:
        sys.exit(cmd_probe(a[1]))
    if cmd == "assert-url" and len(a) >= 3:
        sys.exit(cmd_assert_url(a[1], a[2]))
    if cmd == "verify" and len(a) >= 2:
        sys.exit(cmd_verify(a[1]))
    print("用法: captcha_gate.py probe <ulogin.html> | assert-url <实际src> <ulogin.html> | verify <验证码截图.png> | --selftest")
    sys.exit(2)
