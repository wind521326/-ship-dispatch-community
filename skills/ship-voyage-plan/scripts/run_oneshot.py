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


HARNESS = r"""
const fs=require('fs');
const src=fs.readFileSync(process.argv[2],'utf8');
function mkDoc(href,hasMarker){
  const doc={location:{href}, getElementById(id){return (hasMarker&&id==='tx_zhc')?{}:null;}, querySelectorAll(s){return [];}};
  doc.defaultView={ eval(){} };
  return doc;
}
function run(top){ try{ return new Function('document','return ('+src+String.fromCharCode(10)+')')(top); }catch(e){ return 'threw:'+e.message; } }
const see=mkDoc('https://x/hcdopage.html?zcid=1&do=see',true);
const edit=mkDoc('https://x/hcdopage.html?zcid=1&do=edit',true);
const add=mkDoc('https://x/hcdopage.html?zcid=1&do=add',true);
const f=d=>({contentDocument:d});
console.log(JSON.stringify({
  dual: run({getElementById(){return null},querySelectorAll(s){return s==='iframe'?[f(see),f(edit)]:[]}}),
  onlySee: run({getElementById(){return null},querySelectorAll(s){return s==='iframe'?[f(see)]:[]}}),
  addAsEdit: run(add)
}));
"""


def selftest() -> int:
    """do=see 指纹守卫四场景（2026-12-27 231 计划超时最大类整改）。"""
    import subprocess, tempfile
    cfg = os.path.join(tempfile.gettempdir(), "_oneshot_selftest_cfg.json")
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump({"opts": {}}, f)
    ok = True
    for mode, expect in (("edit", {"dual": "inject failed", "onlySee": "do=see", "addAsEdit": "refused"}),
                         ("add", {"onlySee": "do=see", "addAsEdit": "inject failed"})):
        js = os.path.join(tempfile.gettempdir(), "_oneshot_selftest_%s.js" % mode)
        with open(js, "w", encoding="utf-8") as f:
            f.write(build_js(cfg, mode=mode))
        h = os.path.join(tempfile.gettempdir(), "_oneshot_selftest_harness.js")
        with open(h, "w", encoding="utf-8") as f:
            f.write(HARNESS)
        try:
            out = subprocess.run(["node", h, js], capture_output=True, text=True, timeout=60)
        except FileNotFoundError:
            print("⚠ node 不在 PATH，守卫 selftest 跳过（改用手工核验）")
            return 0
        data = json.loads(out.stdout.strip() or "{}")
        for k, want in expect.items():
            got = str(data.get(k, ""))
            if want not in got:
                print("❌ [%s] %s 期望含「%s」，实际「%s」" % (mode, k, want, got[:80]))
                ok = False
            else:
                print("✅ [%s] %s → %s" % (mode, k, got[:60]))
    print("selftest 全部通过" if ok else "selftest 失败")
    return 0 if ok else 1



HCZL_HARNESS = r"""
const fs=require('fs');
const src=fs.readFileSync(process.argv[2],'utf8');
function mkDoc(href){
  const cache={};
  const doc={location:{href},_submitted:false,
    getElementById(id){
      if(cache[id]) return cache[id];
      if(id==='btn_submit'){ cache[id]={click(){doc._submitted=true}}; return cache[id]; }
      cache[id]={value:'',tagName:'INPUT',dispatchEvent(){}};
      return cache[id];
    },
    querySelectorAll(){return [];}};
  return doc;
}
function boot(doc){
  const win={document:doc,parent:null,top:null,HTMLInputElement:{prototype:{}},HTMLTextAreaElement:{prototype:{}}};
  win.window=win;
  new Function('window','document',src)(win,win.document);
  return win;
}
const out={};
['do=add','do=edit'].forEach(function(k){
  const d=mkDoc('https://x/gscbhczl/dopage.html?'+k);
  const w=boot(d);
  w.__hczl.fill({hc:'231',jhzxsj:'2026-12-28 02:30',cfg:'宁波',tjg:'',mdg:'{{卸货港}}',nzxhwmc:'',zhl:'1450',qtxx:'',yj_1:'',submit:true});
  setTimeout(function(){ const r=w.__hczlResult||{}; out[k]={refused:!!r.refused,submitted:!!d._submitted}; },700);
});
setTimeout(function(){ console.log(JSON.stringify(out)); },1500);
"""


def selftest_hczl() -> int:
    """指令单 do=add 禁直接提交（PK 冲突守卫）双场景。"""
    import subprocess, tempfile
    js = os.path.join(HERE, "oneshot_hczl.js")
    h = os.path.join(tempfile.gettempdir(), "_hczl_selftest_harness.js")
    with open(h, "w", encoding="utf-8") as f:
        f.write(HCZL_HARNESS)
    try:
        out = subprocess.run(["node", h, js], capture_output=True, text=True, timeout=90)
    except FileNotFoundError:
        print("⚠ node 不在 PATH，指令单守卫 selftest 跳过")
        return 0
    data = json.loads(out.stdout.strip() or "{}")
    ok = True
    a = data.get("do=add", {})
    b = data.get("do=edit", {})
    if not (a.get("refused") and not a.get("submitted")):
        print("❌ do=add 未拦住直接提交：%s" % a)
        ok = False
    else:
        print("✅ do=add 直接提交被拒（refused=true, submitted=false）")
    if not b.get("submitted"):
        print("❌ do=edit 正常提交被误拦：%s" % b)
        ok = False
    else:
        print("✅ do=edit 正常提交不受影响（submitted=true）")
    return 0 if ok else 1


def build_js(cfg_path: str, save: bool | None = None, marker: str = "tx_zhc", submit: bool | None = None,
             mode: str = "edit") -> str:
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
  var SRC=%s, CFG=%s, MARK=%s, MODE=%s;
  function hrefOf(d){ var h=''; try{h=d.location.href||''}catch(e){} return h; }
  function isSee(d){ return /(\\?|&)do=see/.test(hrefOf(d)); }
  function findDoc(d,dep){ if(dep>8) return null;
    if(d.getElementById && d.getElementById(MARK) && !isSee(d)) return d;
    var fs=d.querySelectorAll? d.querySelectorAll('iframe'):[];
    for(var i=0;i<fs.length;i++){ var x=null; try{x=fs[i].contentDocument;}catch(e){continue;} if(!x) continue;
      var hit=findDoc(x,dep+1); if(hit) return hit; }
    return null; }
  var doc=findDoc(document,0);
  if(!doc) return 'form not found (marker '+MARK+')，或只命中 do=see 只读残留（已被拒，请点行内「编辑」进 do=edit）';
  var HREF=hrefOf(doc);
  if(/(\\?|&)do=see/.test(HREF)) return 'refused: 命中 do=see 只读残留，注入会整表重填（2026-12-27 231 计划超时最大类），请回列表点行内「编辑」进 do=edit';
  if(MODE==='edit' && !/(\\?|&)do=edit/.test(HREF)) return 'refused: 目标表单不是 do=edit（实际 '+HREF.slice(-60)+'），禁在新增/查看页注入';
  var w=doc.defaultView;
  if(!w.__oneshot){ w.eval(SRC); }
  if(!w.__oneshot) return 'inject failed';
  w.__oneshot.fill(JSON.parse(CFG));
  return 'started';
})()
""" % (json.dumps(src), json.dumps(cfg_json), json.dumps(marker), json.dumps(mode))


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
    ap.add_argument("--cfg", default=None, help="配置文件；--selftest 时可省略")
    ap.add_argument("--selftest", action="store_true", help="do=see 指纹守卫四场景自检")
    ap.add_argument("--mode", default="edit", choices=["edit", "add"], help="edit=只认 do=edit 表单；add=新增页")
    ap.add_argument("--out", default="/tmp/inject.js")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--submit", action="store_true", help="填表时逐字段写入即读回，fail 空(保存前核对通过)即自动点发起+补审核层确定，不再要求先保存/重开核对（发起非红线；fail 非空拒绝发起）")
    a = ap.parse_args()
    if a.selftest:
        import sys; rc = selftest(); rc2 = selftest_hczl(); sys.exit(rc or rc2)
    if not a.cfg:
        ap.error("--cfg 必填（或用 --selftest 自检）")
    js = build_js(a.cfg, save=True if a.save else None, submit=True if a.submit else None, mode=a.mode)
    open(a.out, "w", encoding="utf-8").write(js)
    print(f"注入脚本已写出：{a.out}（{len(js)} 字节）")
