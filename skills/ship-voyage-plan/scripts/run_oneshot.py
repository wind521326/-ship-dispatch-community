#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 oneshot_fill.js + CFG 组装成可一次 eval 进表单 window 的 JS。

用法（命令行）：
  python3 scripts/run_oneshot.py --cfg /tmp/cfg_210.json --out /tmp/inject_210.js [--save] [--submit]

在 computer_use_tool 的 python 里：
  import sys; sys.path.insert(0, '<本技能>/scripts')
  from run_oneshot import build_js, call_js
  src = build_js('/tmp/cfg_210.json')
  bu.js(src)                    # 注入 + 启动整表填写，返回 started
  # 之后轮询 __oneshotResult
"""
import argparse, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
ONESHOT = os.path.join(HERE, "oneshot_fill.js")


def build_js(cfg_path: str, save: bool | None = None, marker: str = "tx_zhc", submit: bool | None = None) -> str:
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    if save is not None:
        cfg.setdefault("opts", {})["save"] = bool(save)
    if submit is not None:
        cfg.setdefault("opts", {})["submit"] = bool(submit)
    cfg_json = json.dumps(cfg, ensure_ascii=False)
    src = open(ONESHOT, encoding="utf-8").read()
    # 1) 递归找到含 marker 字段的表单 window；2) eval 脚本；3) 启动 fill；4) 返回 started
    return """
(function(){
  var SRC=%s, CFG=%s, MARK=%s;
  function findDoc(d,dep){ if(dep>8) return null;
    if(d.getElementById && d.getElementById(MARK)) return d;
    var fs=d.querySelectorAll? d.querySelectorAll('iframe'):[];
    for(var i=0;i<fs.length;i++){ var x=null; try{x=fs[i].contentDocument;}catch(e){continue;} if(!x) continue;
      var hit=findDoc(x,dep+1); if(hit) return hit; }
    return null; }
  var doc=findDoc(document,0);
  if(!doc) return 'form not found (marker '+MARK+')';
  var w=doc.defaultView;
  if(!w.__oneshot){ w.eval(SRC); }
  if(!w.__oneshot) return 'inject failed';
  w.__oneshot.fill(JSON.parse(CFG));
  return 'started';
})()
""" % (json.dumps(src), json.dumps(cfg_json), json.dumps(marker))


def read_js(marker: str = "tx_zhc") -> str:
    return """
(function(){
  var MARK=%s;
  function findDoc(d,dep){ if(dep>8) return null;
    if(d.getElementById && d.getElementById(MARK)) return d;
    var fs=d.querySelectorAll? d.querySelectorAll('iframe'):[];
    for(var i=0;i<fs.length;i++){ var x=null; try{x=fs[i].contentDocument;}catch(e){continue;} if(!x) continue;
      var hit=findDoc(x,dep+1); if(hit) return hit; }
    return null; }
  var doc=findDoc(document,0); if(!doc) return {err:'form not found'};
  var w=doc.defaultView;
  if(!w.__oneshot) return {err:'not injected'};
  return w.__oneshotResult ? w.__oneshotResult : {pending:true};
})()
""" % json.dumps(marker)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", required=True)
    ap.add_argument("--out", default="/tmp/inject.js")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--submit", action="store_true", help="填表时逐字段写入即读回，fail 空(保存前核对通过)即自动点发起+补审核层确定，不再要求先保存/重开核对（发起非红线；fail 非空拒绝发起）")
    a = ap.parse_args()
    js = build_js(a.cfg, save=True if a.save else None, submit=True if a.submit else None)
    open(a.out, "w", encoding="utf-8").write(js)
    print(f"注入脚本已写出：{a.out}（{len(js)} 字节）")
