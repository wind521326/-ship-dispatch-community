#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 oneshot_selfcheck.js + SCFG 组装成可一次 eval 进表单 window 的 JS（开航前自查一键注入）。

与航次计划 scripts/run_oneshot.py 同一套路；自查的全局对象是 window.__sc、结果变量 window.__scResult、表单标记用 tx_czqryj/dqgk/btn_submit 任一命中。

用法（命令行）：
  python3 scripts/run_selfcheck.py --cfg /tmp/scfg_216B_cz.json --out /tmp/inject_216B_cz.js
  # 把 inject js 读出来，在表单所在 window eval，返回 'started'
  # 再轮询 read_js() 的输出，done=true 且 fail[] 空即成功

在 python 里调用：
  import sys; sys.path.insert(0, '<本技能>/scripts')
  from run_selfcheck import build_js, read_js
  src = build_js('/tmp/scfg_216B_cz.json')   # 注入并启动
  read = read_js()                            # 轮询结果

红线：本脚本只负责组装/注入/回读，不碰提交按钮是否点的判断——由 cfg.submit 决定（make_scfg.py 需 --confirm-ok 才置 true）。
"""
import argparse, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
ONESHOT = os.path.join(HERE, "oneshot_selfcheck.js")

# 表单定位标记：任一命中即认为是表单所在 document（自查 dopage.html）
MARKS = ["tx_czqryj", "dqgk", "btn_submit"]


def build_js(cfg_path: str, marks=None) -> str:
    """读 SCFG + oneshot_selfcheck.js，拼成一段可直接 eval 的注入脚本。"""
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    cfg_json = json.dumps(cfg, ensure_ascii=False)
    src = open(ONESHOT, encoding="utf-8").read()
    marks = marks or MARKS
    return """
(function(){
  var SRC=%s, CFG=%s, MARKS=%s;
  function findDoc(d,dep){ if(dep>8 || !d) return null;
    if(d.getElementById){ for(var k=0;k<MARKS.length;k++){ if(d.getElementById(MARKS[k])) return d; } }
    var fs=d.querySelectorAll ? d.querySelectorAll('iframe') : [];
    for(var i=0;i<fs.length;i++){ var x=null; try{x=fs[i].contentDocument;}catch(e){continue;} if(!x) continue;
      var hit=findDoc(x,dep+1); if(hit) return hit; }
    return null; }
  var doc=findDoc(document,0);
  var w = doc ? doc.defaultView : window;
  if(!w.__sc) w.eval(SRC);
  if(!w.__sc) return 'inject failed';
  w.__sc.fill(JSON.parse(CFG));
  return 'started';
})()
""" % (json.dumps(src), json.dumps(cfg_json), json.dumps(marks))


def read_js(marks=None) -> str:
    """轮询 __scResult：done=true 且 fail[] 空即整阶段写成功。"""
    marks = marks or MARKS
    return """
(function(){
  var MARKS=%s;
  function findDoc(d,dep){ if(dep>8 || !d) return null;
    if(d.getElementById){ for(var k=0;k<MARKS.length;k++){ if(d.getElementById(MARKS[k])) return d; } }
    var fs=d.querySelectorAll ? d.querySelectorAll('iframe') : [];
    for(var i=0;i<fs.length;i++){ var x=null; try{x=fs[i].contentDocument;}catch(e){continue;} if(!x) continue;
      var hit=findDoc(x,dep+1); if(hit) return hit; }
    return null; }
  var doc=findDoc(document,0);
  var w = doc ? doc.defaultView : window;
  if(!w.__scResult) return {pending:true};
  return w.__scResult;
})()
""" % json.dumps(marks)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", required=True, help="make_scfg.py 生成的 SCFG 路径")
    ap.add_argument("--out", default="/tmp/inject_sc.js", help="注入脚本输出路径")
    ap.add_argument("--read", action="store_true", help="改为输出轮询脚本而非注入脚本")
    a = ap.parse_args()
    js = read_js() if a.read else build_js(a.cfg)
    open(a.out, "w", encoding="utf-8").write(js)
    print(f"{'轮询' if a.read else '注入'}脚本已写出：{a.out}（{len(js)} 字节）")
