#!/usr/bin/env python3
"""
build_site.py — turn your reports, tracker and run data into a small private website (static files).

    python scripts/build_site.py --out /var/www/jobs
    python scripts/build_site.py                      # default: ./site

Pages:  index.html (today's report) · week.html (last 7 days, not applied yet) · tracker.html (dashboard) · companies.html · history.html · status.html
Needs nothing but Python. Everything from job posts is HTML-escaped. Pages are marked noindex.
Put a password in front of it (deploy/nginx-jobs.conf does this) — it shows your job search.
"""
import argparse
import collections
import datetime as dt
import glob
import html
import json
import os
import re
import sys
import tempfile
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import tracker as T  # noqa: E402
from ui_theme import THEME  # noqa: E402

NAV = [("index.html", "Dashboard"), ("today.html", "Today"), ("all.html", "All Jobs"), ("tracker.html", "Tracker"),
       ("history.html", "History"), ("status.html", "Status")]
CSS = THEME + """
.strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px;margin:12px 0 18px}
.stat{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:12px 16px;box-shadow:var(--shadow)}
.stat span{display:block;color:var(--muted);font-size:.72rem;text-transform:uppercase;letter-spacing:.06em;font-weight:600}
.stat b{font-size:1.35rem;line-height:1.2}.stat .arrow{color:var(--muted);font-weight:400}
.pagehead{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:14px}
.pagehead h1{margin:0}.pagehead p{margin:2px 0 0}
.syncbar{display:inline-flex;align-items:center;gap:8px;padding:6px 12px;border-radius:var(--radius-s);border:1px solid var(--border);
background:var(--surface);font-size:.84rem;text-decoration:none;color:var(--text);font-weight:600;transition:border-color .15s,background .15s}
.syncbar:hover{background:var(--surface2);border-color:var(--accent)}
.dot{width:8px;height:8px;border-radius:50%;flex:none;background:var(--maybe)}.dot.on{background:var(--apply)}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:0 0 16px}
.kpi{display:flex;flex-direction:column;gap:4px;padding:14px 16px;border-radius:var(--radius);background:var(--surface);
border:1px solid var(--border);text-decoration:none;color:var(--text);transition:border-color .15s,background .15s}
.kpi:hover{background:var(--surface2);border-color:var(--accent)}
.kpi .kl{font-size:.74rem;text-transform:uppercase;letter-spacing:.06em;font-weight:700;color:var(--muted);display:flex;align-items:center;justify-content:space-between}
.kpi .kv{font-size:1.7rem;font-weight:800;line-height:1.15;letter-spacing:-.02em}
.kpi .ks{font-size:.8rem;color:var(--muted)}
.kpi.pos{border-color:color-mix(in srgb,var(--apply) 45%,var(--border));background:color-mix(in srgb,var(--apply-bg) 42%,var(--surface))}
.kpi.pos .kv,.kpi.pos .kl{color:var(--apply)}
.kpi.rev{border-color:color-mix(in srgb,var(--blue) 40%,var(--border))}.kpi.rev .kv{color:var(--blue)}
.kpi.neg{border-color:color-mix(in srgb,var(--bad) 35%,var(--border))}.kpi.neg .kv{color:var(--bad)}
.spotlight{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;margin:0 0 18px}
.pop{border-radius:var(--radius);padding:14px 16px;border:1px solid var(--border);background:var(--surface)}
.pop.pos{border-color:color-mix(in srgb,var(--apply) 55%,var(--border));background:color-mix(in srgb,var(--apply-bg) 30%,var(--surface))}
.pop h2{margin:0 0 8px;font-size:.96rem;display:flex;align-items:center;justify-content:space-between}
.poplist{list-style:none;padding:0;margin:0;display:grid;gap:8px}
.poplist li{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 10px;border-radius:var(--radius-s);
background:var(--surface);border:1px solid var(--border);font-size:.88rem}
.poplist li a{font-weight:600;text-decoration:none}.poplist li a:hover{text-decoration:underline}
.weeklink{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:46px;margin:0 0 16px;padding:10px 16px;
border-radius:var(--radius);background:var(--surface);border:1px solid var(--border);text-decoration:none;font-weight:600;color:var(--text);
transition:border-color .15s,background .15s}
.weeklink:hover{background:var(--surface2);border-color:var(--accent)}.weeklink span{color:var(--accent)}
.toolbar{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin:10px 0 6px}
.seg{display:flex;flex-wrap:wrap;gap:6px}
.seg button{font:inherit;font-size:.84rem;font-weight:600;min-height:36px;padding:0 12px;border-radius:var(--radius-s);
border:1px solid var(--border);background:var(--surface);color:var(--muted);cursor:pointer;transition:background .15s,color .15s,border-color .15s}
.seg button:hover{background:var(--surface2);color:var(--text)}
.seg button.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent)}
.searchbox{min-width:220px;flex:1;max-width:320px}.searchbox input{width:100%;min-height:38px;font-size:.9rem}
.section-h{display:flex;align-items:center;gap:10px;margin:22px 0 10px}.section-h h2{margin:0}
.count{background:var(--surface2);color:var(--muted);border-radius:999px;padding:1px 10px;font-size:.82rem;font-weight:700}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:14px}
.job{display:flex;flex-direction:column;gap:10px;border-left:4px solid var(--maybe);transition:border-color .15s}
.job.apply{border-left-color:var(--apply)}.job.low{border-left-color:var(--low)}
.job-top{display:flex;gap:12px;align-items:flex-start}
.badge{flex:none;min-width:58px;text-align:center;border-radius:var(--radius-s);padding:6px 8px;color:var(--maybe);background:var(--maybe-bg)}
.badge b{display:block;font-size:1.28rem;line-height:1.15;font-variant-numeric:tabular-nums}.badge .lbl{display:block;font-size:.64rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase}
.apply .badge{color:var(--apply);background:var(--apply-bg)}.low .badge{color:var(--low);background:var(--low-bg)}
.job h3{margin:0;font-size:1.04rem;overflow-wrap:anywhere}.co{margin:2px 0 0;font-weight:600;font-size:.92rem;overflow-wrap:anywhere}
.sub{color:var(--muted);font-size:.84rem;margin-top:2px;overflow-wrap:anywhere}
.tags{display:flex;flex-wrap:wrap;gap:6px}.tags .pill{white-space:normal;overflow-wrap:anywhere}
.why{display:flex;flex-direction:column;gap:6px;font-size:.88rem;margin:0;padding:10px 12px;border-radius:var(--radius-s);
background:var(--surface2);border:1px solid color-mix(in srgb,var(--border) 60%,transparent)}.why p{margin:0;overflow-wrap:anywhere}
.why strong{color:var(--muted);font-size:.7rem;text-transform:uppercase;letter-spacing:.06em;display:block}
.btns{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:auto;padding-top:2px}.btns .wide{grid-column:1/-1}
.actbtn{display:none}.js .actbtn{display:inline-flex}.js .btns .actbtn{grid-column:auto}
.job.saving{opacity:.7}.btn[aria-busy=true]::after{content:"";width:14px;height:14px;border:2px solid currentColor;border-top-color:transparent;
border-radius:50%;animation:spin .8s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}
.alerts{list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:8px}
.alerts li{background:var(--bad-bg);color:var(--text);border:1px solid var(--bad);border-radius:var(--radius-s);padding:10px 14px;font-size:.9rem;overflow-wrap:anywhere}
.alerts.soft li{background:var(--surface);border-color:var(--border)}
.toast{position:fixed;left:50%;bottom:max(16px,env(safe-area-inset-bottom));transform:translateX(-50%);background:var(--toast);color:var(--toast-ink);
padding:6px 8px 6px 16px;border-radius:10px;box-shadow:0 6px 24px rgba(0,0,0,.3);z-index:50;font-size:.92rem;max-width:calc(100vw - 24px);
display:flex;align-items:center;gap:8px;min-height:48px}
.toast button{font:inherit;font-weight:700;background:none;border:0;color:var(--toast-link);cursor:pointer;min-height:44px;padding:0 12px;border-radius:8px}
.toast.err{background:var(--bad-bg);color:var(--bad);border:1px solid var(--bad)}
.tablewrap{overflow-x:auto;margin:14px 0;border:1px solid var(--border);border-radius:var(--radius);background:var(--surface);box-shadow:var(--shadow)}
table{border-collapse:collapse;width:100%}
th,td{padding:10px 14px;text-align:left;vertical-align:top;font-size:.88rem;border-bottom:1px solid var(--border)}
th{background:var(--surface2);color:var(--muted);font-size:.73rem;text-transform:uppercase;letter-spacing:.05em;white-space:nowrap}
tr:last-child td{border-bottom:0}tbody tr:nth-child(even) td{background:color-mix(in srgb,var(--surface2) 45%,transparent)}
details{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:0 16px;margin:10px 0}
summary{cursor:pointer;font-weight:600;min-height:46px;display:flex;align-items:center}details[open] summary{border-bottom:1px solid var(--border);margin-bottom:8px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin:14px 0}.grid h3{margin-top:0}
.bar{display:flex;align-items:center;gap:8px;margin:8px 0}.bar span{width:100px;font-size:.86rem}.bar i{display:block;height:12px;background:var(--accent);border-radius:4px}
.v-BLOCKED,.l-SUSPICIOUS{color:var(--bad);font-weight:600}.v-POSITIVE,.l-OK{color:var(--apply);font-weight:600}.l-CAUTION{color:var(--maybe);font-weight:600}
.filters{display:flex;flex-wrap:wrap;gap:12px;margin:8px 0}.filters label{font-size:.82rem;font-weight:600;color:var(--muted);display:flex;flex-direction:column;gap:4px;flex:1;min-width:180px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}
.chipbtn{font:inherit;font-size:.82rem;font-weight:700;border-radius:999px;padding:4px 12px;border:1px solid var(--border);
background:var(--surface);color:var(--muted);cursor:pointer;transition:background .15s,border-color .15s,color .15s}
.chipbtn:hover{background:var(--surface2);color:var(--text)}.chipbtn.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent)}
.flow-rail{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:10px;margin:14px 0 18px}
.flow-step{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:12px 14px;position:relative}
.flow-step b{display:block;font-size:1.45rem;line-height:1.15;margin:2px 0}.flow-step span{font-size:.73rem;text-transform:uppercase;letter-spacing:.06em;font-weight:700;color:var(--muted)}
.flow-step small{display:block;font-size:.8rem;color:var(--muted)}
.flow-step.pos{border-color:color-mix(in srgb,var(--apply) 50%,var(--border));background:color-mix(in srgb,var(--apply-bg) 35%,var(--surface))}.flow-step.pos b{color:var(--apply)}
.app-list{display:grid;gap:12px;margin:12px 0 22px}
.app-card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:14px 16px;display:flex;flex-direction:column;gap:10px}
.app-card.short{border-left:4px solid var(--apply)}.app-card.rej{border-left:4px solid var(--bad)}.app-card.rev{border-left:4px solid var(--blue)}
.app-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap}
.app-head h3{margin:0;font-size:1.03rem}.app-meta{color:var(--muted);font-size:.85rem;margin-top:2px}
.trail{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
.trail-step{padding:6px 8px;border-radius:var(--radius-s);border:1px solid var(--border);background:var(--surface2);font-size:.78rem;font-weight:600;color:var(--muted);text-align:center}
.trail-step.done{background:var(--apply-bg);border-color:color-mix(in srgb,var(--apply) 45%,var(--border));color:var(--apply)}
.trail-step.now{background:var(--blue-bg);border-color:color-mix(in srgb,var(--blue) 45%,var(--border));color:var(--blue)}
.trail-step.bad{background:var(--bad-bg);border-color:color-mix(in srgb,var(--bad) 45%,var(--border));color:var(--bad)}
.gmail-box{padding:8px 12px;border-radius:var(--radius-s);background:var(--surface2);font-size:.86rem;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.app-acts{display:flex;gap:8px;flex-wrap:wrap}
@media (max-width:640px){.trail{grid-template-columns:1fr 1fr}}
.linklist{list-style:none;padding:0;display:grid;gap:8px}.linklist a{display:flex;align-items:center;min-height:46px;padding:0 16px;background:var(--surface);
border:1px solid var(--border);border-radius:var(--radius-s);text-decoration:none;font-weight:600}.linklist a:hover{background:var(--surface2)}
.foot span+span::before{content:" \\00b7 "}
@media (max-width:640px){.cards{grid-template-columns:1fr}.strip,.kpi-grid{grid-template-columns:1fr 1fr}
.toast{left:12px;right:12px;transform:none;max-width:none;justify-content:space-between}
table.stack,table.stack tbody{display:block}table.stack thead,table.stack tr:first-child:has(th){display:none}
table.stack tr[data-s]{display:grid;grid-template-columns:1fr 1fr;gap:2px 12px;padding:12px 14px;border-bottom:1px solid var(--border)}
table.stack td{display:block;border:0;padding:2px 0;background:none!important}table.stack td:empty{display:none}
table.stack td::before{content:attr(data-l);display:block;font-size:.68rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);font-weight:600}
table.stack td.full{grid-column:1/-1}table.stack td.first::before{display:none}
.bar span{width:76px}}
"""

# Small script for pages with job cards. Buttons stay hidden without JS (and when an admin views another user's site).
JS = """
(function(){
if(location.pathname.indexOf('/as/')===0)return;
document.documentElement.classList.add('js');
var live=document.createElement('div');live.className='toast-host';live.setAttribute('role','status');live.setAttribute('aria-live','polite');
document.body.appendChild(live);
var timer=null;
function sweep(){
 var total=0,shown=0;
 document.querySelectorAll('.cards').forEach(function(g){
  var n=0;[].forEach.call(g.children,function(c){
   if(!c.dataset.acted){total++}
   var vis=!c.dataset.acted&&!c.dataset.filtered;c.hidden=!vis;if(vis){n++;shown++}
  });
  g.hidden=!n;var h=g.previousElementSibling;
  if(h&&h.classList.contains('section-h')){h.hidden=!n;var c=h.querySelector('.count');if(c)c.textContent=n}
 });
 var d=document.getElementById('alldone');if(d)d.hidden=!(total&&!shown);
}
var fBucket='all',fText='';
function applyFilter(){
 document.querySelectorAll('.job[data-bucket]').forEach(function(c){
  var bOk=fBucket==='all'||c.dataset.bucket===fBucket;
  var tOk=!fText||c.textContent.toLowerCase().indexOf(fText)>-1;
  c.dataset.filtered=(bOk&&tOk)?'':'1';
 });
 sweep();
}
document.addEventListener('click',function(ev){
 var pb=ev.target.closest&&ev.target.closest('.seg button[data-b]');if(!pb)return;
 fBucket=pb.dataset.b||'all';
 pb.parentElement.querySelectorAll('button').forEach(function(x){x.classList.toggle('on',x===pb)});
 applyFilter();
});
var jfq=document.getElementById('jfq');
if(jfq){jfq.addEventListener('input',function(){fText=jfq.value.trim().toLowerCase();applyFilter()});}
function say(msg,undo,err){
 clearTimeout(timer);live.textContent='';
 var t=document.createElement('div');t.className='toast'+(err?' err':'');
 var s=document.createElement('span');s.textContent=msg;t.appendChild(s);
 if(undo){var a=document.createElement('button');a.type='button';a.textContent='Undo';a.onclick=function(){t.remove();undo()};t.appendChild(a)}
 live.appendChild(t);timer=setTimeout(function(){t.remove()},err?8000:10000);
}
function send(card,status,restore){
 var d=card.dataset;
 return fetch('/api/track',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({url:d.url,status:status,title:d.title,company:d.company,country:d.country,score:d.score,page:location.pathname,restore:restore||undefined})})
 .then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.error||'Could not save');return j})});
}
function busy(card,btn,on){
 card.classList.toggle('saving',on);
 [].forEach.call(card.querySelectorAll('.actbtn'),function(b){b.disabled=on});
 if(btn){if(on){btn.dataset.t=btn.textContent;btn.textContent='Saving';btn.setAttribute('aria-busy','true')}
  else{if(btn.dataset.t)btn.textContent=btn.dataset.t;btn.removeAttribute('aria-busy')}}
}
function next(card){
 var n=card.nextElementSibling;while(n&&n.hidden)n=n.nextElementSibling;
 var a=n&&n.querySelector('a.primary,a.btn');if(a){a.focus();return}
 var m=document.getElementById('main');if(m)m.focus();
}
function act(card,btn,status){
 busy(card,btn,true);
 send(card,status).then(function(res){
  busy(card,btn,false);card.dataset.acted='1';sweep();next(card);
  say(status==='applied'?'Marked as applied.':'Hidden (not interested).',function(){
   var back=res.created?'untrack':(['new','shortlisted','evaluated','ready'].indexOf(res.previous)>=0?res.previous:'new');
   send(card,back,res.created?res.previous:null).then(function(){delete card.dataset.acted;sweep();say('Undone.')}).catch(function(e){say(e.message,null,true)});
  });
 }).catch(function(e){busy(card,btn,false);say(e.message||'Could not save',null,true)});
}
document.addEventListener('click',function(ev){
 var b=ev.target.closest&&ev.target.closest('.actbtn');if(!b)return;
 var card=b.closest('.job');if(card)act(card,b,b.dataset.status);
});
fetch('applied.json',{credentials:'same-origin',cache:'no-store'}).then(function(r){return r.ok?r.json():null}).then(function(j){
 if(!j||!j.hidden)return;
 document.querySelectorAll('.job[data-key]').forEach(function(c){if(j.hidden[c.dataset.key])c.dataset.acted='1'});sweep();
}).catch(function(){});
})();
"""

JOB_URL_RE = re.compile(r"^https?://", re.I)
REPORT_JSON_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z-]+\.json$")


# ── tiny, safe Markdown → HTML (escape first, then format) ───────────────
def _inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
               lambda m: f'<a href="{html.escape(html.unescape(m.group(2)), quote=True)}" target="_blank" '
                         f'rel="noopener noreferrer">{m.group(1)}</a>', t)
    t = re.sub(r"(?<![\"'>=(])(https?://[^\s<)|]+)",
               lambda m: f'<a href="{m.group(1)}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>', t)
    return t


def md_to_html(md):
    out, lines, i = [], (md or "").splitlines(), 0
    para, in_list = [], None

    def flush():
        nonlocal para
        if para:
            out.append("<p>" + "<br>".join(_inline(x) for x in para) + "</p>")
            para = []

    def close_list():
        nonlocal in_list
        if in_list:
            out.append(f"</{in_list}>")
            in_list = None

    while i < len(lines):
        ln = lines[i]
        if ln.strip().startswith("```"):
            flush(); close_list()
            buf, i = [], i + 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i]); i += 1
            out.append("<pre>" + html.escape("\n".join(buf)) + "</pre>")
        elif re.match(r"^\s*\|.*\|\s*$", ln) and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            flush(); close_list()
            head = [c.strip() for c in ln.strip().strip("|").split("|")]
            rows, i = [], i + 2
            while i < len(lines) and re.match(r"^\s*\|.*\|\s*$", lines[i]):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")]); i += 1
            out.append('<div class="tablewrap"><table><tr>' + "".join(f"<th>{_inline(h)}</th>" for h in head) + "</tr>" +
                       "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table></div>")
            continue
        elif (m := re.match(r"^(#{1,4})\s+(.*)$", ln)):
            flush(); close_list()
            n = len(m.group(1))
            out.append(f"<h{n}>{_inline(m.group(2))}</h{n}>")
        elif re.match(r"^\s*([-*•])\s+", ln) or re.match(r"^\s*\d+[.)]\s+", ln):
            flush()
            kind = "ol" if re.match(r"^\s*\d+[.)]", ln) else "ul"
            if in_list != kind:
                close_list(); out.append(f"<{kind}>"); in_list = kind
            out.append("<li>" + _inline(re.sub(r"^\s*([-*•]|\d+[.)])\s+", "", ln)) + "</li>")
        elif re.match(r"^\s*---+\s*$", ln):
            flush(); close_list(); out.append("<hr>")
        elif not ln.strip():
            flush(); close_list()
        else:
            close_list(); para.append(ln.strip())
        i += 1
    flush(); close_list()
    return "\n".join(out)


def last_run_text():
    """Time of the last recorded step in data/last-run.jsonl, or ''."""
    f = C.path("data", "last-run.jsonl")
    at = ""
    try:
        for line in read(f).splitlines():
            try:
                at = str(json.loads(line).get("at") or at)
            except (ValueError, AttributeError):
                pass
    except OSError:
        return ""
    m = re.match(r"(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})", at)
    return f"{m.group(1)} {m.group(2)} UTC" if m else at


NAV_JS = ("(function(){var a=document.querySelector('.tabs a.on');"
          "if(a&&a.scrollIntoView)a.scrollIntoView({inline:'center',block:'nearest'});})();")


LOGO_SVG = ('<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            '<rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/>'
            '<path d="M2 12h20"/></svg>')


def page(title, body, current, js=False, base=""):
    """base = relative prefix to the site root ("../" for pages in a subfolder)."""
    nav = "".join(f'<a href="{base}{h}"' + (' aria-current="page" class=on' if h == current else "") + f">{t}</a>" for h, t in NAV)
    lr = last_run_text()
    last = f"<span>Last run: {html.escape(lr)}</span>" if lr else "<span>No run yet</span>"
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="robots" content="noindex,nofollow">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="color-scheme" content="light dark"><title>{html.escape(title)} · Job Finder</title>'
            f'<style>{CSS}</style><a class="skip" href="#main">Skip to content</a>'
            f'<header class="top"><div class="top-in"><a class="brand" href="{base}index.html">{LOGO_SVG}<span>Job <b>Finder</b></span></a>'
            f'<div class="who"><a href="/logout">Logout</a></div>'
            f'<nav class="tabs" aria-label="Pages">{nav}</nav></div></header>'
            f'<main id="main" tabindex="-1">{body}</main><footer class="foot">{last}</footer>'
            f"<script>{NAV_JS}</script>" + (f"<script>{JS}</script>" if js else "") + "</html>")


# ── data readers ─────────────────────────────────────────────────────────
def daily_reports():
    files = sorted(glob.glob(C.path("reports", "daily", "*.md")), reverse=True)
    return [(os.path.basename(f)[:-3], f) for f in files]


def read(f):
    with open(f, encoding="utf-8") as fh:
        return fh.read()


def latest_runs(limit=6):
    out = []
    for f in sorted(glob.glob(C.path("data", "runs", "*.json")), reverse=True)[:limit]:
        try:
            out.append((os.path.basename(f), json.load(open(f, encoding="utf-8"))))
        except ValueError:
            pass
    return out


def latest_report_json():
    """Newest reports/daily/<date>-<country>.json as a dict, or None if absent/malformed."""
    files = [f for f in glob.glob(C.path("reports", "daily", "*.json")) if REPORT_JSON_RE.match(os.path.basename(f))]
    if not files:
        return None
    f = max(files, key=lambda x: (os.path.basename(x), os.path.getmtime(x)))
    try:
        data = json.loads(read(f))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("jobs", []), list):
        return None
    return data


def cv_link(url):
    return "/cv?url=" + urllib.parse.quote(str(url), safe="")


def _txt(v):
    if isinstance(v, (list, tuple)):
        v = "; ".join(str(x) for x in v if x not in (None, ""))
    return "" if v is None else str(v).strip()


def _score(v):
    try:
        return f"{float(v):.1f}"
    except (TypeError, ValueError):
        return _txt(v)


def tracker_status():
    """normalised job URL -> tracker status, for every tracked job."""
    return {T.norm_url(r["url"]): r["status"] for r in T.load() if r["url"]}


def hidden_keys(status_by_key):
    """Jobs the user no longer needs to see in a 'to apply' list: applied or later, or skipped."""
    return {k for k, s in status_by_key.items() if s in T.HIDE_FROM_TO_APPLY}


def write_applied_json(out, status_by_key):
    """site/applied.json — the page script hides these cards on load, so it is right before the next rebuild."""
    hid = {k: s for k, s in status_by_key.items() if s in T.HIDE_FROM_TO_APPLY}
    fd, tmp = tempfile.mkstemp(dir=out, prefix="applied.json.", suffix=".tmp")   # unique per writer
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "hidden": hid}, f)
        os.replace(tmp, os.path.join(out, "applied.json"))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _flag_list(v):
    items = v if isinstance(v, (list, tuple)) else [v]
    return [x for x in (_txt(i) for i in items) if x]


def job_card(job, country="", show_bucket=False):
    job = job if isinstance(job, dict) else {}
    e = lambda k: html.escape(_txt(job.get(k)))  # noqa: E731
    b = _txt(job.get("bucket")).lower()
    bucket = b if b in ("apply", "low") else "maybe"
    label = {"apply": "Apply", "low": "Low"}.get(bucket, "Maybe")
    url = _txt(job.get("url"))
    meta = " · ".join(e(k) for k in ("location", "job_type", "salary") if _txt(job.get(k)))
    tags = []
    if _txt(job.get("visa")):
        tags.append(f'<span class="pill info">Visa: {e("visa")}</span>')
    tags += [f'<span class="pill warn">{html.escape(f)}</span>' for f in _flag_list(job.get("flags"))]
    why = ""
    if _txt(job.get("match")):
        why += f'<p><strong>Match</strong>{e("match")}</p>'
    if _txt(job.get("gaps")):
        why += f'<p><strong>Gap</strong>{e("gaps")}</p>'
    btns, attrs = "", f' data-bucket="{bucket}"'
    if JOB_URL_RE.match(url):
        q = lambda v: html.escape(_txt(v), quote=True)  # noqa: E731
        attrs += (f' data-key="{q(T.norm_url(url))}" data-url="{q(url)}" data-title="{q(job.get("title"))}" '
                  f'data-company="{q(job.get("company"))}" data-country="{q(job.get("country") or country)}" '
                  f'data-score="{q(_score(job.get("score")))}"')
        btns = (f'<div class="btns"><a class="btn primary wide" href="{html.escape(url, quote=True)}" target="_blank" '
                f'rel="noopener noreferrer">Apply on site ↗</a>'
                f'<button type="button" class="btn good actbtn" data-status="applied">Applied ✓</button>'
                f'<button type="button" class="btn quiet actbtn" data-status="skipped">Not interested</button>'
                f'<a class="btn wide" href="{html.escape(cv_link(url), quote=True)}">Make my CV</a></div>')
    score = _score(job.get("score"))
    return (f'<article class="card job {bucket}"{attrs}><div class="job-top">'
            f'<div class="badge" role="img" aria-label="Score {html.escape(score)}, {label}"><b>{html.escape(score) or "–"}</b>'
            f'<span class="lbl">{label}</span></div>'
            f'<div><h3>{e("title") or "Untitled role"}</h3>' + (f'<p class="co">{e("company")}</p>' if _txt(job.get("company")) else "")
            + (f'<div class="sub">{meta}</div>' if meta else "") + "</div></div>"
            + (f'<div class="tags">{"".join(tags)}</div>' if tags else "") + (f'<div class="why">{why}</div>' if why else "")
            + btns + "</article>")


def _stat(label, value):
    return f'<div class="stat"><span>{label}</span><b>{value}</b></div>'


def _section(title, items_html, count):
    return (f'<div class="section-h"><h2>{title}</h2><span class="count">{count}</span></div>' + items_html)


def _is_hidden(job, hidden):
    return bool(hidden) and T.norm_url(_txt(job.get("url"))) in hidden


def _gmail_state():
    gdir = C.path("data", "google")
    connected = os.path.exists(os.path.join(gdir, "imap.json")) or os.path.exists(os.path.join(gdir, "token.json"))
    scan = {}
    try:
        with open(os.path.join(gdir, "last-scan.json"), encoding="utf-8") as f:
            scan = json.load(f) or {}
    except (OSError, ValueError):
        scan = {}
    return connected, scan


def _filter_toolbar():
    return ('<div class="toolbar">'
            '<div class="seg" role="group" aria-label="Filter by match tier">'
            '<button type="button" class="on" data-b="all">All</button>'
            '<button type="button" data-b="apply">Apply 4.0+</button>'
            '<button type="button" data-b="maybe">Maybe</button>'
            '<button type="button" data-b="low">Low</button></div>'
            '<div class="searchbox"><input id="jfq" type="search" aria-label="Filter jobs" placeholder="Filter by role, company, skill…"></div>'
            '</div>')


def _bucket_of(j):
    b = _txt(j.get("bucket")).lower()
    if b in ("apply", "maybe", "low"):
        return b
    try:
        sc = float(j.get("score"))
    except (TypeError, ValueError):
        return "maybe"
    return "apply" if sc >= 4.0 else ("maybe" if sc >= 3.0 else "low")


def all_unapplied_jobs(hidden=None):
    """Every unapplied job across all daily reports + unapplied tracker rows, sorted by rating (highest first)."""
    files = []
    for f in glob.glob(C.path("reports", "daily", "*.json")):
        m = re.match(r"^(\d{4}-\d{2}-\d{2})-([a-z-]+)\.json$", os.path.basename(f))
        if m:
            files.append((m.group(1), m.group(2), f))
    seen, items = set(), []
    for day, country, f in sorted(files, reverse=True):
        try:
            data = json.loads(read(f))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            continue
        for j in data["jobs"]:
            if not isinstance(j, dict) or not JOB_URL_RE.match(_txt(j.get("url"))):
                continue
            key = T.norm_url(_txt(j["url"]))
            if key in seen:
                continue
            seen.add(key)
            if _is_hidden(j, hidden):
                continue
            items.append(dict(j, country=_txt(j.get("country")) or _txt(data.get("country")) or country, day=day))

    for r in T.load():
        url = _txt(r.get("url"))
        if not JOB_URL_RE.match(url):
            continue
        key = T.norm_url(url)
        if key in seen or (hidden and key in hidden) or r.get("status") in T.HIDE_FROM_TO_APPLY:
            continue
        seen.add(key)
        sc = _txt(r.get("score"))
        items.append({
            "url": url,
            "title": _txt(r.get("title")),
            "company": _txt(r.get("company")),
            "country": _txt(r.get("country")),
            "score": sc,
            "bucket": _bucket_of({"score": sc}),
            "visa": _txt(r.get("visa")),
            "match": _txt(r.get("notes")),
            "day": _txt(r.get("date")),
        })

    def rank(j):
        b = _bucket_of(j)
        try:
            sc = -float(j.get("score"))
        except (TypeError, ValueError):
            sc = 0.0
        return ({"apply": 0, "maybe": 1, "low": 2}.get(b, 1), sc, _txt(j.get("day")))

    return sorted(items, key=rank)


def build_dashboard_page(hidden=None):
    data = latest_report_json() or {}
    today_jobs = [j for j in data.get("jobs", []) if isinstance(j, dict) and not _is_hidden(j, hidden)]
    all_left = all_unapplied_jobs(hidden)
    rows = T.load()
    st = collections.Counter(r["status"] for r in rows)
    applied_total = sum(st[x] for x in ("applied", "followed-up", "interview", "offer", "rejected"))
    reviewing = st["applied"] + st["followed-up"]
    shortlisted = st["interview"] + st["offer"]
    rejected = st["rejected"]
    ready = st["ready"]

    connected, scan = _gmail_state()
    if connected:
        when = _txt(scan.get("time"))[:16].replace("T", " ")
        sync_txt = f"Gmail Auto-Sync · {when + ' UTC' if when else 'Active (8x/day)'}"
        dot_cls = "dot on"
    else:
        sync_txt = "Gmail Sync Off · Connect"
        dot_cls = "dot"
    sync_pill = f'<a class="syncbar" href="/google"><span class="{dot_cls}" aria-hidden="true"></span><span>{html.escape(sync_txt)}</span></a>'

    e = lambda v: html.escape(_txt(v))  # noqa: E731
    found, shown = e(data.get("found")) or "0", e(data.get("shown")) or len(today_jobs)
    sub = " · ".join(x for x in (e(data.get("date")), e(data.get("country")),
                                 f'{found} <span class="arrow">→</span> {shown} today') if x) or "Overview of your applications & open queue"

    kpis = (
        f'<div class="kpi-grid">'
        f'<a class="kpi" href="tracker.html?stage=applied_all"><span class="kl">Applied <span>View →</span></span>'
        f'<b class="kv">{applied_total}</b><span class="ks">{T.applied_since(7)} in last 7 days</span></a>'
        f'<a class="kpi" href="all.html"><span class="kl">Jobs Left to Apply <span>Open →</span></span>'
        f'<b class="kv">{len(all_left)}</b><span class="ks">{len(today_jobs)} today · {ready} ready</span></a>'
        f'<a class="kpi rev" href="tracker.html?stage=review"><span class="kl">Under Review <span>View →</span></span>'
        f'<b class="kv">{reviewing}</b><span class="ks">Waiting on reply</span></a>'
        f'<a class="kpi pos" href="tracker.html?stage=shortlisted"><span class="kl">Positive / Shortlisted <span>View →</span></span>'
        f'<b class="kv">{shortlisted}</b><span class="ks">{st["interview"]} interview · {st["offer"]} offer</span></a>'
        f'<a class="kpi neg" href="tracker.html?stage=rejected"><span class="kl">Negative / Rejected <span>View →</span></span>'
        f'<b class="kv">{rejected}</b><span class="ks">Closed by employer</span></a>'
        f'</div>'
    )

    nav_cards = (
        f'<div class="spotlight">'
        f'<a class="weeklink" style="margin:0" href="today.html"><div><strong>Today\'s Jobs ({len(today_jobs)})</strong>'
        f'<br><small>Unapplied matches from the latest run</small></div><span>Open Today →</span></a>'
        f'<a class="weeklink" style="margin:0" href="all.html"><div><strong>All Unapplied Jobs ({len(all_left)})</strong>'
        f'<br><small>All waiting jobs ranked by rating &amp; match (applied removed)</small></div><span>Open All Jobs →</span></a>'
        f'</div>'
    )

    spot_cards = []
    short_rows = [r for r in rows if r["status"] in ("interview", "offer")]
    if short_rows:
        lis = "".join(
            f'<li><div><b>{html.escape(_txt(r["company"]))}</b> · {html.escape(_txt(r["title"]))}'
            f' <span class="pill s-{html.escape(_txt(r["status"]), quote=True)}">{html.escape(_txt(r["status"]))}</span></div>'
            f'<a href="{html.escape(_txt(r["url"]), quote=True)}" target="_blank" rel="noopener noreferrer">Open</a></li>'
            for r in short_rows[:8]
        )
        spot_cards.append(
            f'<div class="pop pos"><h2><span>Shortlisted &amp; Positive</span>'
            f'<span class="pill s-offer">{len(short_rows)} active</span></h2><ul class="poplist">{lis}</ul></div>'
        )

    g_changes = [c for c in (scan.get("changes") or []) if isinstance(c, dict)]
    g_check = [str(x) for x in (scan.get("tracked_check") or [])]
    if g_changes or g_check:
        glis = "".join(
            f'<li><div><span class="pill {"s-rejected" if c.get("sentiment") == "negative" else "s-offer"}">'
            f'{"Negative" if c.get("sentiment") == "negative" else "Positive"}</span> '
            f'<b>{html.escape(_txt(c.get("company")))}</b> · {html.escape(_txt(c.get("to")))}</div>'
            f'<small>{html.escape(_txt(c.get("date")))}</small></li>'
            for c in g_changes[:6]
        )
        glis += "".join(
            f'<li><div><span class="pill s-interview">Check</span> {html.escape(x[:90])}</div></li>'
            for x in g_check[:4]
        )
        spot_cards.append(
            f'<div class="pop"><h2><span>Latest Gmail Updates</span>'
            f'<a href="/google" style="font-size:.82rem;text-decoration:none">Scan now →</a></h2>'
            f'<ul class="poplist">{glis}</ul></div>'
        )
    spotlight = f'<div class="spotlight">{"".join(spot_cards)}</div>' if spot_cards else ""

    body = [
        f'<div class="pagehead"><div><h1>Dashboard</h1><p class="muted">{sub}</p></div>{sync_pill}</div>',
        kpis,
        nav_cards,
        spotlight,
    ]
    return page("Dashboard", "\n".join(x for x in body if x), "index.html")


def render_cards(data, hidden=None, week_count=None):
    e = lambda v: html.escape(_txt(v))  # noqa: E731
    jobs = [j for j in data.get("jobs", []) if isinstance(j, dict) and not _is_hidden(j, hidden)]
    country = _txt(data.get("country"))
    found, shown = e(data.get("found")) or "?", e(data.get("shown")) or len(jobs)
    sub = " · ".join(x for x in (e(data.get("date")), e(data.get("country")),
                                 f'{found} <span class="arrow">→</span> {shown} shown') if x)
    body = [
        '<div class="pagehead"><div><h1>Today</h1>' + (f'<p class="muted">{sub}</p>' if sub else "") + '</div></div>',
    ]
    if week_count is not None:
        body.append(f'<a class="weeklink" href="all.html"><div>{week_count} job{"" if week_count == 1 else "s"} '
                    f'waiting in All Jobs</div><span aria-hidden="true">See them →</span></a>')
    body.append(_filter_toolbar())
    for bucket, label in (("apply", "Apply"), ("maybe", "Maybe"), ("low", "Low match")):
        grp = [j for j in jobs if _bucket_of(j) == bucket]
        if grp:
            body.append(_section(label, '<div class="cards">' + "".join(job_card(j, country) for j in grp) + "</div>", len(grp)))
    if not jobs:
        body.append('<div class="empty"><strong>Nothing left for today</strong>Check <a href="all.html">All Jobs</a> for more unapplied roles.</div>')
    body.append('<div class="empty" id="alldone" hidden><strong>No matching jobs</strong>All shown jobs are acted on or filtered out. '
                'Check <a href="all.html">All Jobs</a> or clear your filter.</div>')
    sus = [x for x in data.get("suspicious") or [] if isinstance(x, dict)]
    if sus:
        body.append(_section("Suspicious", '<ul class="alerts">' + "".join(
            f'<li><strong>{e(x.get("company"))}</strong> — {e(x.get("reason"))}</li>' for x in sus) + "</ul>", len(sus)))
    probs = [p for p in data.get("problems") or [] if _txt(p)]
    if probs:
        body.append(_section("Problems", '<ul class="alerts soft">' + "".join(f"<li>{e(p)}</li>" for p in probs) + "</ul>", len(probs)))
    return "\n".join(body)


def build_all_jobs(hidden=None):
    jobs = all_unapplied_jobs(hidden)
    body = [
        f'<div class="pagehead"><div><h1>All Jobs</h1><p class="muted">{len(jobs)} unapplied job{"" if len(jobs) == 1 else "s"} waiting · ranked by rating (applied &amp; skipped removed)</p></div></div>',
        _filter_toolbar(),
    ]
    for bucket, label in (("apply", "Top Rated (4.0+)"), ("maybe", "Good / Maybe (3.0–3.9)"), ("low", "Other Matches (<3.0)")):
        grp = [j for j in jobs if _bucket_of(j) == bucket]
        if grp:
            body.append(_section(label, '<div class="cards">' + "".join(
                job_card(j, _txt(j.get("country")), show_bucket=True) for j in grp) + "</div>", len(grp)))
    if not jobs:
        body.append('<div class="empty"><strong>All caught up</strong>No unapplied jobs waiting right now.</div>')
    body.append('<div class="empty" id="alldone" hidden><strong>All caught up</strong>Every job here has been applied to or skipped.</div>')
    return page("All Jobs", "\n".join(body), "all.html", js=True)


def week_jobs(hidden=None, today=None, days=7):
    """Jobs from the daily reports of the last N days, newest day first, one entry per job (normalised URL),
    minus applied/skipped ones. Returns [(date, [job, ...]), ...]; every job gets "country" and "day"."""
    today = today or dt.date.today()
    files = []
    for f in glob.glob(C.path("reports", "daily", "*.json")):
        m = re.match(r"^(\d{4}-\d{2}-\d{2})-([a-z-]+)\.json$", os.path.basename(f))
        if not m:
            continue
        try:
            day = dt.date.fromisoformat(m.group(1))
        except ValueError:
            continue
        if 0 <= (today - day).days < days:
            files.append((m.group(1), m.group(2), f))
    seen, groups = set(), {}
    for day, country, f in sorted(files, reverse=True):
        try:
            data = json.loads(read(f))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or not isinstance(data.get("jobs", []), list):
            continue
        for j in data.get("jobs", []):
            if not isinstance(j, dict) or not JOB_URL_RE.match(_txt(j.get("url"))):
                continue
            key = T.norm_url(_txt(j["url"]))
            if key in seen:
                continue
            seen.add(key)
            if _is_hidden(j, hidden):
                continue
            groups.setdefault(day, []).append(dict(j, country=_txt(j.get("country")) or _txt(data.get("country")) or country))

    def rank(j):
        b = _txt(j.get("bucket")).lower()
        try:
            sc = -float(j.get("score"))
        except (TypeError, ValueError):
            sc = 0.0
        return ({"apply": 0, "low": 2}.get(b, 1), sc)
    return [(d, sorted(groups[d], key=rank)) for d in sorted(groups, reverse=True)]


def build_week(hidden=None, today=None):
    groups = week_jobs(hidden, today)
    total = sum(len(g) for _, g in groups)
    body = ['<div class="pagehead"><div><h1>Last 7 days</h1><p class="muted">Not applied yet</p></div></div>',
            f'<p class="muted">{total} job{"" if total == 1 else "s"} from the daily reports of the last 7 days. '
            f'Jobs you mark as applied or not interested disappear from here.</p>',
            _filter_toolbar()]
    for day, jobs in groups:
        body.append(_section(html.escape(day), '<div class="cards">' + "".join(
            job_card(j, j["country"], show_bucket=True) for j in jobs) + "</div>", len(jobs)))
    if not groups:
        body.append('<div class="empty"><strong>Nothing waiting</strong>Every job from the last 7 days is applied or skipped.</div>')
    body.append('<div class="empty" id="alldone" hidden><strong>All done</strong>Nothing left in the last 7 days.</div>')
    return page("Last 7 days", "\n".join(body), "week.html", js=True)


def build_today(hidden=None):
    data = latest_report_json()
    if data is not None:
        n = len(all_unapplied_jobs(hidden))
        return page("Today", render_cards(data, hidden, n), "today.html", js=True)
    reps = daily_reports()
    if reps:
        name, f = reps[0]
        body = f'<p class="muted">Latest report: {html.escape(name)}</p>' + md_to_html(read(f))
        return page("Today", body, "today.html")
    runs = latest_runs(3)
    body = ["<h1>Today</h1><p class='muted'>No written report yet — showing raw scanner results.</p>"]
    for name, data in runs:
        jobs = data.get("jobs", [])[:25]
        body.append(f"<h3>{html.escape(name)} <span class='muted'>({len(data.get('jobs', []))} jobs)</span></h3>")
        if jobs:
            body.append('<div class="tablewrap"><table><tr><th>Role</th><th>Company</th><th>Location</th><th>Posted</th></tr>' + "".join(
                f"<tr><td>{_inline(' [' + j.get('title', '') + '](' + j.get('url', '') + ')') if j.get('url', '').startswith('http') else html.escape(j.get('title', ''))}"
                f"</td><td>{html.escape(j.get('company', ''))}</td><td>{html.escape(j.get('location', ''))}</td>"
                f"<td>{html.escape(str(j.get('posted_at', '')))}</td></tr>" for j in jobs) + "</table></div>")
    if not runs:
        body.append("<div class='empty'><strong>Nothing yet</strong>The first daily run will fill this page.</div>")
    return page("Today", "\n".join(body), "today.html")


TRACKER_JS = """
(function(){var q=document.getElementById('q'),s=document.getElementById('s'),n=document.getElementById('none'),
rows=[].slice.call(document.querySelectorAll('#t tr[data-s]')),cards=[].slice.call(document.querySelectorAll('.app-card[data-s]')),
chips=[].slice.call(document.querySelectorAll('.chipbtn[data-st]'));
if(!q)return;
var GROUPS={applied_all:['applied','followed-up','interview','offer','rejected'],review:['applied','followed-up'],shortlisted:['interview','offer']};
function matchStage(st,val){if(!val)return true;if(GROUPS[val])return GROUPS[val].indexOf(st)>-1;return st===val}
function f(){var t=q.value.toLowerCase(),val=s.value,c=0,cc=0;
rows.forEach(function(r){var ok=r.textContent.toLowerCase().indexOf(t)>-1&&matchStage(r.dataset.s,val);r.hidden=!ok;if(ok)c++});
cards.forEach(function(card){var ok=card.textContent.toLowerCase().indexOf(t)>-1&&matchStage(card.dataset.s,val);card.hidden=!ok;if(ok)cc++});
chips.forEach(function(b){b.classList.toggle('on',b.dataset.st===val)});
var emptyFlow=document.getElementById('flow-empty');if(emptyFlow)emptyFlow.hidden=cc>0||!cards.length;
if(n)n.hidden=c>0}
chips.forEach(function(b){b.addEventListener('click',function(){s.value=b.dataset.st;f()})});
q.addEventListener('input',f);s.addEventListener('change',f);
var m=location.search.match(/[?&]stage=([^&]+)/);if(m){s.value=decodeURIComponent(m[1]);f()}else{f()}})();
"""


def _e(v):
    return html.escape(_txt(v), quote=True)


def _human_activity(r):
    """Turn raw tracker notes/dates into clear, human-readable application & Gmail status text."""
    st = _txt(r.get("status"))
    notes = _txt(r.get("notes"))
    upd = _txt(r.get("updated")) or _txt(r.get("date"))
    fu = T.default_follow_up(r)

    m = re.search(r'gmail:\s*"([^"]+)"(?:\s*\(([^)]+)\))?', notes)
    if m:
        subj, dt_str = m.group(1), m.group(2) or upd
        if st == "applied":
            return f'Gmail confirmed application ({dt_str}): "{subj}"'
        if st == "interview":
            return f'Shortlisted via Gmail ({dt_str}): "{subj}"'
        if st == "offer":
            return f'Offer received via Gmail ({dt_str}): "{subj}"'
        if st == "rejected":
            return f'Employer update via Gmail ({dt_str}): "{subj}"'
        return f'Gmail email ({dt_str}): "{subj}"'

    if st == "applied":
        return f'Applied on {upd or "recently"}' + (f' · Waiting for reply (follow up {fu})' if fu else ' · Waiting for company reply')
    if st == "followed-up":
        return f'Followed up on {upd or "recently"} · Awaiting response'
    if st == "interview":
        return f'Shortlisted for interview (updated {upd})'
    if st == "offer":
        return f'Offer stage (updated {upd})'
    if st == "rejected":
        return f'Closed / rejected (updated {upd})'
    if st == "ready":
        return 'CV ready — waiting for you to apply'
    return notes or f'Saved on {_txt(r.get("date")) or upd}'


def _flow_trail(r):
    st = _txt(r.get("status"))
    has_gmail = "gmail:" in _txt(r.get("notes")).lower()
    if st == "offer":
        cls = ("done", "done", "done", "done")
        lbls = ("1. Applied ✓", "2. Reviewed ✓", "3. Shortlisted ✓", "4. Offer ✓")
    elif st == "interview":
        cls = ("done", "done", "done", "now")
        lbls = ("1. Applied ✓", "2. Reviewed ✓", "3. Shortlisted ✓", "4. Final / Offer")
    elif st == "rejected":
        cls = ("done", "done", "bad", "bad")
        lbls = ("1. Applied ✓", "2. Reviewed ✓", "3. Not Selected", "4. Closed")
    elif st == "followed-up":
        cls = ("done", "done", "now", "")
        lbls = ("1. Applied ✓", "2. Followed Up ✓", "3. Shortlist?", "4. Offer")
    elif st == "applied":
        cls = ("done", "done" if has_gmail else "now", "", "")
        lbls = ("1. Applied ✓", "2. Gmail Confirmed ✓" if has_gmail else "2. Under Review", "3. Shortlisted", "4. Offer")
    else:
        cls = ("now", "", "", "")
        lbls = ("1. Ready / New", "2. Review", "3. Shortlisted", "4. Offer")
    return '<div class="trail">' + "".join(
        f'<div class="trail-step {c}">{html.escape(l)}</div>' for c, l in zip(cls, lbls)
    ) + "</div>"


def _app_flow_card(r):
    st = _txt(r.get("status"))
    card_cls = "short" if st in ("interview", "offer") else ("rej" if st == "rejected" else "rev")
    url = _txt(r.get("url"))
    meta = " · ".join(x for x in (_txt(r.get("company")), _txt(r.get("country")),
                                 (f"Score {_txt(r.get('score'))}" if _txt(r.get("score")) else "")) if x)
    act = _human_activity(r)
    fu = T.default_follow_up(r)
    btns = ""
    if JOB_URL_RE.match(url):
        btns = (f'<div class="app-acts"><a class="btn" href="{_e(url)}" target="_blank" rel="noopener noreferrer">Open Job</a>'
                f'<a class="btn" href="{_e(cv_link(url))}">Make my CV</a></div>')
    return (f'<article class="app-card {card_cls}" data-s="{_e(st)}">'
            f'<div class="app-head"><div><h3>{_e(r.get("title")) or "Role"}</h3>'
            f'<div class="app-meta">{html.escape(meta)}</div></div>'
            f'<span class="pill s-{_e(st)}">{_e(st)}</span></div>'
            + _flow_trail(r)
            + f'<div class="gmail-box"><span>{html.escape(act)}</span>'
            + (f'<small>Follow-up: {html.escape(fu)}</small>' if fu and st in ("applied", "followed-up") else "")
            + f'</div>{btns}</article>')


def build_tracker():
    rows = T.load()
    st = collections.Counter(r["status"] for r in rows)
    applied = sum(st[x] for x in ("applied", "followed-up", "interview", "offer", "rejected"))
    reviewing = st["applied"] + st["followed-up"]
    shortlisted = st["interview"] + st["offer"]
    rate = f"{shortlisted / applied:.0%}" if applied else "—"
    summary = ('<div class="strip">' + _stat("Applied this week", T.applied_since(7)) + _stat("Interviews", st["interview"])
               + _stat("Offers", st["offer"]) + _stat("Rejected", st["rejected"]) + _stat("Interview rate", rate) + "</div>")
    if not rows:
        return page("Tracker", "<h1>Tracker</h1>" + summary + '<div class="empty"><strong>No jobs tracked yet</strong>'
                    'Press "Applied ✓" on a job card and it shows up here.</div>', "tracker.html")

    flow_rail = (
        '<div class="flow-rail">'
        f'<div class="flow-step"><span>Step 1 · Applied</span><b>{applied}</b><small>Total submitted</small></div>'
        f'<div class="flow-step"><span>Step 2 · Gmail / Review</span><b>{reviewing}</b><small>Confirmed or waiting</small></div>'
        f'<div class="flow-step pos"><span>Step 3 · Shortlisted</span><b>{shortlisted}</b><small>Interview or assessment</small></div>'
        f'<div class="flow-step"><span>Step 4 · Outcome</span><b>{st["offer"]} / {st["rejected"]}</b><small>Offers / Rejected</small></div>'
        '</div>'
    )

    active_rows = [r for r in rows if r["status"] in ("applied", "followed-up", "interview", "offer", "rejected")]
    order = {x: i for i, x in enumerate(reversed(T.STATUSES))}
    active_sorted = sorted(active_rows, key=lambda r: (-order.get(r["status"], 0), _txt(r.get("updated"))), reverse=False)
    flow_cards_html = "".join(_app_flow_card(r) for r in active_sorted)

    chip_defs = [
        ("applied_all", f"Active Flow {applied}"),
        ("review", f"Reviewing {reviewing}"),
        ("shortlisted", f"Shortlisted {shortlisted}"),
        ("rejected", f"Rejected {st['rejected']}"),
        ("ready", f"Ready {st['ready']}"),
        ("", f"All Tracked {len(rows)}"),
    ]
    chips = "".join(f'<button type="button" class="chipbtn{" on" if k == "applied_all" else ""}" data-st="{k}">{_e(lbl)}</button>'
                    for k, lbl in chip_defs)

    trs = []
    for r in sorted(rows, key=lambda r: (-order.get(r["status"], 0), r["score"] or "0")):
        v, lg = _txt(r.get("visa")), _txt(r.get("legit"))
        trs.append(
            f'<tr data-s="{_e(r["status"])}"><td class="first" data-l="Stage"><span class="pill s-{_e(r["status"])}">{_e(r["status"])}</span></td>'
            f'<td data-l="Score">{_e(r["score"])}</td><td data-l="Company">{_e(r["company"])}</td>'
            f'<td class="full" data-l="Role"><a href="{_e(r["url"])}" target="_blank" rel="noopener noreferrer">{_e(r["title"]) or "open"}</a></td>'
            f'<td data-l="Country">{_e(r["country"])}</td><td class="v-{_e(v)}" data-l="Visa">{_e(v)}</td>'
            f'<td class="l-{_e(lg)}" data-l="Legit">{_e(lg)}</td><td data-l="Next follow-up">{_e(T.default_follow_up(r))}</td>'
            f'<td data-l="Updated">{_e(r["updated"])}</td><td class="full" data-l="Status Update">{html.escape(_human_activity(r))}</td></tr>')
    heads = ("Stage", "Score", "Company", "Role", "Country", "Visa", "Legit", "Next follow-up", "Updated", "Status Update")
    opts = ('<option value="applied_all" selected>Active Flow (Applied → Outcome)</option><option value="review">Under Review</option>'
            '<option value="shortlisted">Shortlisted (Interview/Offer)</option>'
            + "".join(f"<option>{_e(x)}</option>" for x in T.STATUSES))
    body = (f'<h1>Application Tracker &amp; Flow</h1><p class="muted">Track every application from submission → Gmail confirmation → Shortlisted → Outcome</p>'
            + flow_rail + summary
            + f'<div class="chips">{chips}</div>'
            + '<div class="filters"><label for="q">Search<input id="q" type="search" placeholder="Company, role, Gmail update…"></label>'
            + f'<label for="s">Stage<select id="s"><option value="">All stages</option>{opts}</select></label></div>'
            + (f'<h2>Application Journey</h2><div class="app-list">{flow_cards_html}</div>'
               '<div class="empty" id="flow-empty" hidden><strong>No applications in this stage</strong>Switch filter above to see other jobs.</div>'
               if flow_cards_html else '<div class="empty"><strong>No active applications yet</strong>Click "Applied ✓" on a job or sync Gmail to start tracking your flow.</div>')
            + '<h2>All Rows</h2><div class="tablewrap"><table id="t" class="stack"><thead><tr>'
            + "".join(f"<th scope=\"col\">{h}</th>" for h in heads)
            + f'</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'
            + '<div class="empty" id="none" hidden><strong>No match</strong>Try a different search or stage.</div>'
            + f"<script>{TRACKER_JS}</script>")
    return page("Tracker", body, "tracker.html")


def build_companies():
    f = C.path("companies", "README.md")
    body = md_to_html(read(f)) if os.path.exists(f) else '<div class="empty">No company list yet.</div>'
    links = []
    for folder, label in (("companies", "AI/ML companies"), ("companies/all", "All-roles companies")):
        for g in sorted(glob.glob(C.path(*folder.split("/"), "*.md"))):
            n = os.path.basename(g)[:-3]
            if n.lower() != "readme" and not n.startswith("_"):
                links.append((label, n, g))
    parts = []
    for label in ("AI/ML companies", "All-roles companies"):
        parts.append(f"<h2>{label}</h2>")
        for l, n, g in links:
            if l == label:
                parts.append(f"<details><summary>{html.escape(n.title())}</summary>{md_to_html(read(g))}</details>")
    return page("Companies", body + "\n".join(parts), "companies.html"), links


def build_status():
    steps = []
    f = C.path("data", "last-run.jsonl")
    if os.path.exists(f):
        for line in read(f).splitlines():
            try:
                steps.append(json.loads(line))
            except ValueError:
                pass
    body = ["<h1>Status</h1>"]
    if steps:
        body.append('<div class="tablewrap"><table><tr><th>Step</th><th>Result</th><th>Seconds</th><th>When (UTC)</th></tr>')
        for s in steps:
            ok = s.get("rc") == 0
            body.append(f"<tr><td>{html.escape(str(s.get('step')))}</td><td class='{'ok' if ok else 'bad'}'>"
                        f"{'OK' if ok else 'FAILED (code ' + html.escape(str(s.get('rc'))) + ')'}</td>"
                        f"<td>{html.escape(str(s.get('secs', '')))}</td><td>{html.escape(str(s.get('at', '')))}</td></tr>")
        body.append("</table></div>")
    else:
        body.append("<div class='empty'><strong>No run recorded yet</strong>It appears after the first daily run.</div>")
    body.append('<h2>Recent scanner runs</h2><div class="tablewrap"><table><tr><th>File</th><th>Kept</th><th>Fetched</th><th>Cost USD</th>'
                '<th>Source problems</th></tr>')
    for name, data in latest_runs(12):
        m = data.get("meta", {})
        src = m.get("companies") or m.get("boards") or m.get("sources") or {}
        bad = [k for k, v in src.items() if isinstance(v, str) and "failed" in v] if isinstance(src, dict) else []
        body.append(f"<tr><td>{html.escape(name)}</td><td>{html.escape(str(m.get('kept', '')))}</td>"
                    f"<td>{html.escape(str(m.get('fetched', '')))}</td><td>{html.escape(str(m.get('cost_usd', '')))}</td>"
                    f"<td>{html.escape(', '.join(bad[:6]))}{' …' if len(bad) > 6 else ''}</td></tr>")
    body.append("</table></div>")
    body.append(f"<p class='muted'>Site built {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M} UTC</p>")
    return page("Status", "\n".join(body), "status.html")


def build_history(out):
    reps = daily_reports()
    os.makedirs(os.path.join(out, "reports"), exist_ok=True)
    items = []
    for name, f in reps:
        safe = re.sub(r"[^\w.-]", "_", name)
        with open(os.path.join(out, "reports", safe + ".html"), "w", encoding="utf-8") as fh:
            fh.write(page(name, md_to_html(read(f)), "history.html", base="../"))
        items.append(f'<li><a href="reports/{safe}.html">{html.escape(name)}</a></li>')
    body = "<h1>History</h1>" + ('<ul class="linklist">' + "".join(items) + "</ul>" if items
                                 else '<div class="empty"><strong>No reports yet</strong>Daily reports will be listed here.</div>')
    return page("History", body, "history.html")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=C.path("site"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    try:
        os.unlink(os.path.join(a.out, "companies.html"))
    except FileNotFoundError:
        pass
    status = tracker_status()
    hidden = hidden_keys(status)
    files = {
        "index.html": build_dashboard_page(hidden),
        "today.html": build_today(hidden),
        "all.html": build_all_jobs(hidden),
        "week.html": build_week(hidden),
        "tracker.html": build_tracker(),
        "history.html": build_history(a.out),
        "status.html": build_status(),
    }
    for name, content in files.items():
        tmp = os.path.join(a.out, name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, os.path.join(a.out, name))  # atomic: visitors never see half a page
    write_applied_json(a.out, status)
    print(f"Built {len(files)} pages + {len(daily_reports())} report pages → {a.out}")


if __name__ == "__main__":
    main()
