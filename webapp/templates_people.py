"""People pages: the shared page script, one person's page, and the card for the hub list.
Fill with html.escape()d values only. Raw strings: backslashes here are JavaScript's own.
The script uses only document.getElementById, addEventListener, createElement, appendChild, fetch and FormData
so it also runs under a tiny fake `document` in tests."""
import html

from webapp.templates_html import BASE_CSS, HEAD, _bar

PEOPLE_CSS = r"""
.people{list-style:none;padding:0;display:grid;gap:10px;margin:12px 0 0}
.people li{margin:0;padding:12px 14px;background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-s);
display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px}
.people .pname{font-weight:700;min-height:44px;display:inline-flex;align-items:center}
.people .meta{flex:1 1 220px;font-size:.88rem}
.people .btn{min-height:44px}
.sect{margin-top:22px;padding-top:6px;border-top:1px solid var(--border)}
textarea{width:100%;min-height:110px;font:inherit;color:var(--text);background:var(--surface);border:1px solid var(--border);
border-radius:var(--radius-s);padding:10px 12px}
.check{display:flex;align-items:flex-start;gap:10px;min-height:44px;margin-top:10px;font-size:.92rem}
.check input{width:22px;min-height:22px;height:22px;margin:2px 0 0;flex:none}
.spin{width:30px;height:30px;border:4px solid var(--border);border-top-color:var(--accent);border-radius:50%;animation:s 1s linear infinite;margin:8px 0}
@keyframes s{to{transform:rotate(360deg)}}
ol.steps{list-style:none;padding:0;margin:8px 0 0}ol.steps li{padding:4px 0}
li.st-done{color:var(--apply)}li.st-doing{font-weight:700}li.st-failed{color:var(--bad);font-weight:700}li.st-skipped,li.st-todo{color:var(--muted)}
.rows{list-style:none;padding:0;margin:8px 0 0;display:grid;gap:8px}
.rows li{margin:0;padding:10px 12px;border:1px solid var(--border);border-radius:var(--radius-s);background:var(--surface);
display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;overflow-wrap:anywhere}
.rows li span{flex:1 1 200px}
.rows .btn{min-height:44px}
details.chg{margin:6px 0}details.chg summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-weight:600}
.add{color:var(--apply)}.rem{color:var(--bad)}
.note{font-size:.88rem}
.chip{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.85rem;font-weight:700;border:1px solid var(--border)}
.chip.run{color:var(--blue);background:var(--blue-bg)}.chip.ok{color:var(--apply);background:var(--apply-bg)}.chip.bad{color:var(--bad);background:var(--bad-bg)}
"""

# Shared by the hub and the person page. Everything is inside the page's own function (see the pages below).
SHARED_JS = r"""
var live=null,afterEnd=null;
function $(i){return document.getElementById(i);}
function setCls(id,on){var e=$(id);if(e){e.className=on?'':'hide';}}
function opt(sel,value,text,off){var o=document.createElement('option');o.value=value;o.textContent=text;o.disabled=!!off;sel.appendChild(o);}
function remember(k,v){try{if(v===undefined){return localStorage.getItem(k)||'';}if(v===null){localStorage.removeItem(k);}else{localStorage.setItem(k,v);}}catch(e){}return '';}
function panel(which){['wait','fail','ok','review'].forEach(function(x){setCls(x,x===which);});}
function stopClock(){if(live){clearInterval(live.clock);}}
function tick(){
  if(!live){return;}
  var s=Math.floor((Date.now()-live.t0)/1000),m=Math.floor(s/60);s=s%60;
  $('t').textContent=(m<10?'0':'')+m+':'+(s<10?'0':'')+s;
}
function addLines(a){
  var el=$('log');
  if(!a||!a.length){return;}
  el.textContent+=(el.textContent?'\n':'')+a.join('\n');
  el.scrollTop=el.scrollHeight;
}
function drawSteps(list){
  var ol=$('steps'),mark={done:'Done: ',doing:'Working: ',failed:'Failed: ',skipped:'Skipped: ',todo:'Waiting: '};
  ol.textContent='';
  (list||[]).forEach(function(s){
    var li=document.createElement('li');li.className='st-'+s.state;
    li.textContent=(mark[s.state]||'')+s.label;ol.appendChild(li);
  });
}
function failBox(m){
  stopClock();$('msg').textContent=m||'Something went wrong. Please try again.';panel('fail');
  if(afterEnd){afterEnd();}
}
function begin(){
  stopClock();live={t0:Date.now(),n:0,clock:setInterval(tick,1000)};
  $('log').textContent='';drawSteps([]);$('t').textContent='00:00';panel('wait');
}
// Poll one job until it is done, failed, discarded, or (if onReview is given) waiting for a decision.
function follow(id,h){
  if(!live){begin();}
  fetch('/api/people/job/'+id+'?since='+live.n,{credentials:'same-origin'}).then(function(r){
    return r.json().then(function(j){return {status:r.status,j:j};});
  }).then(function(x){
    var s=x.j;
    if(x.status===404){remember('peopleJob:'+(h.key||''),null);failBox('That job is no longer available.');return;}
    addLines(s.log);if(typeof s.log_total==='number'){live.n=s.log_total;}
    drawSteps(s.steps);
    if(s.state==='done'){stopClock();remember('peopleJob:'+(h.key||''),null);h.done(s);}
    else if(s.state==='review'){stopClock();if(h.review){h.review(s,id);}else{h.done(s);}}
    else if(s.state==='failed'){remember('peopleJob:'+(h.key||''),null);failBox(s.message);}
    else if(s.state==='discarded'){remember('peopleJob:'+(h.key||''),null);stopClock();h.done(s);}
    else{setTimeout(function(){follow(id,h);},2000);}
  }).catch(function(){setTimeout(function(){follow(id,h);},4000);});
}
function sendJson(url,body,then){
  fetch(url,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})})
   .then(function(r){return r.json().then(function(j){return {status:r.status,j:j};});}).then(then)
   .catch(function(){failBox();});
}
function mbText(n){return (Math.round(n/104857.6)/10)+' MB';}
// Returns an error text for a chosen file, or '' when it is fine.
function fileProblem(f,max,types){
  if(!f){return 'Please choose a resume file first.';}
  var ext=(f.name.split('.').pop()||'').toLowerCase();
  if(types.length&&types.indexOf(ext)<0){return 'That file type is not allowed. Use one of: '+types.join(', ')+'.';}
  if(f.size>max){return 'That file is too big ('+mbText(f.size)+'). The limit is '+mbText(max)+'.';}
  if(f.size===0){return 'That file is empty.';}
  return '';
}
function chooser(list){
  var a=$('agent'),m=$('model'),ready=list.filter(function(x){return x.ready;});
  if(!ready.length){failBox('No AI tool is ready on this server. See docs/AI-AGENTS.md.');return;}
  opt(a,'','Automatic (tries '+ready.map(function(x){return x.name;}).join(', then ')+')');
  list.forEach(function(x){opt(a,x.id,x.ready?x.name:x.name+' - '+x.reason,!x.ready);});
  function models(){
    var x=ready.filter(function(y){return y.id===a.value;})[0];
    m.textContent='';setCls('mwrap',!!(x&&x.models.length));$('anote').textContent=x?x.note:'';
    if(!x){return;}
    opt(m,'','Usual ('+(x.default_model||'its own default')+')');
    x.models.forEach(function(y){opt(m,y.id,y.name);});
    var was=remember('cvModel:'+x.id);
    if(x.models.some(function(y){return y.id===was;})){m.value=was;}
  }
  var last=remember('cvAgent');
  if(ready.some(function(x){return x.id===last;})){a.value=last;}
  a.addEventListener('change',models);models();
}
function pickNow(){
  var a=$('agent'),m=$('model');
  remember('cvAgent',a.value);if(a.value){remember('cvModel:'+a.value,m.value);}
  return {agent:a.value,model:a.value?m.value:''};
}
function loadAgents(){
  fetch('/api/agents',{credentials:'same-origin'}).then(function(r){return r.json();}).then(function(j){
    if(j.agents){chooser(j.agents);}else{failBox(j.error);}
  }).catch(function(){failBox();});
}
function bindShowPw(){
  var s=$('showpw');if(!s){return;}
  s.addEventListener('change',function(){$('password').type=s.checked?'text':'password';});
}
"""

_FORM_AI = r"""<label class="f" for="agent">Which AI should do the work?</label><select id="agent"></select>
<div id="mwrap"><label class="f" for="model">Model</label><select id="model"></select></div>
<p class="muted note" id="anote"></p>"""

_PROGRESS = r"""<div id="wait" class="hide" role="status"><div class="spin" aria-hidden="true"></div>
<p><strong>Working on it.</strong> <span class="muted">Elapsed <span id="t">00:00</span></span></p>
<p class="muted">This can take a few minutes. Please keep this page open.</p>
<ol class="steps" id="steps"></ol>
<details><summary class="muted">Show details</summary><pre class="log" id="log" aria-live="polite"></pre></details></div>
<div id="fail" class="hide" role="alert"><div class="box bad" id="msg"></div></div>
<div id="ok" class="hide" role="status"><div class="box warn" style="background:var(--apply-bg);color:var(--apply);border-color:var(--apply)"><strong id="okmsg"></strong></div></div>"""

PERSON_PAGE = HEAD.replace("TITLE", "Person") + BASE_CSS + PEOPLE_CSS + _bar(
    '<a href="/people">People</a><a href="/logout">Log out</a>') + r"""
<main id="main" class="wide" data-person="{person}" data-max="{max}" data-types="{types}"><div class="card">
<h1>{person}</h1>
<p class="muted" style="margin:0">Update this person's resume. Nothing changes until you press Accept on the review.</p>
<div class="actions"><a class="btn" href="/people">All people</a> <a class="btn" href="{site}">View their jobs</a></div>

<div class="sect"><h2>Daily search &amp; scripts (admin only)</h2>
<p class="muted note" id="runstat">Loading status...</p>
<div class="actions"><button class="btn primary" id="rundaily" type="button">Run daily search now</button> <button class="btn" id="runsite" type="button">Rebuild their website</button> <button class="btn" id="runlog" type="button">Today's run log</button></div>
<div id="runout" class="hide"><p><strong><span id="runtitle"></span></strong> <span class="chip run" id="runchip" role="status">Running</span> <span class="muted">Elapsed <span id="runt">00:00</span></span></p>
<pre class="log" id="runpre" aria-live="polite"></pre></div></div>

<div class="sect"><h2>Which AI</h2>
""" + _FORM_AI + r"""</div>

<div class="sect"><h2>Option 1: upload a new resume</h2>
<label class="f" for="newresume">Resume file (PDF, DOCX, TXT or MD)</label>
<input id="newresume" type="file" accept=".pdf,.docx,.txt,.md">
<div class="actions"><button class="btn primary" id="upload" type="button">Upload and update</button></div></div>

<div class="sect"><h2>Option 2: tell the AI what to change</h2>
<label class="f" for="chatmsg">For example: add that I now work at Acme as team lead since March 2026</label>
<textarea id="chatmsg" maxlength="2000"></textarea>
<div class="actions"><button class="btn primary" id="send" type="button">Send</button></div></div>

<div class="sect" id="progress">""" + _PROGRESS + r"""</div>

<div id="review" class="hide sect"><h2>Review the changes</h2>
<ul id="rsum"></ul><div id="rchanges"></div>
<div class="box warn hide" id="rwarn" role="alert"></div>
<div class="actions"><button class="btn primary" id="accept" type="button">Accept the changes</button>
<button class="btn" id="discard" type="button">Throw them away</button></div></div>

<div class="sect"><h2>Earlier versions</h2>
<p class="muted note">A copy of the old files is saved for 7 days every time you accept. Restore puts an old version back (and saves the current one first).</p>
<ul class="rows" id="backups"></ul></div>

<div class="sect"><h2>Recent requests</h2><ul class="rows" id="history"></ul></div>
</div></main>
<script>
(function(){
{sharedjs}
var main=$('main'),person=main.dataset.person,max=parseInt(main.dataset.max||'5242880',10)||5242880;
var types=(main.dataset.types||'pdf,docx,txt,md').split(',');
var key=person,taskLive=null;
afterEnd=function(){busy(false);};
function busy(on){['upload','send','accept','discard','rundaily','runsite','runlog'].forEach(function(i){var e=$(i);if(e){e.disabled=!!on;}});}
function stopTaskClock(){if(taskLive&&taskLive.clock){clearInterval(taskLive.clock);taskLive.clock=null;}}
function taskTick(){
  if(!taskLive){return;}
  var s=Math.floor((Date.now()-taskLive.t0)/1000),m=Math.floor(s/60);s=s%60;
  $('runt').textContent=(m<10?'0':'')+m+':'+(s<10?'0':'')+s;
}
function addRunLines(a){
  var el=$('runpre');
  if(!a||!a.length){return;}
  el.textContent+=(el.textContent?'\n':'')+a.join('\n');
  el.scrollTop=el.scrollHeight;
}
function setRunChip(cls,txt){var c=$('runchip');if(c){c.className='chip '+cls;c.textContent=txt;}}
function beginTask(label){
  stopTaskClock();
  taskLive={t0:Date.now(),n:0,clock:setInterval(taskTick,1000)};
  $('runtitle').textContent=label;$('runpre').textContent='';$('runt').textContent='00:00';
  setRunChip('run','Running');setCls('runout',true);
}
function pollTask(id,label){
  if(!taskLive){beginTask(label||'Working');}
  fetch('/api/people/task/'+id+'?since='+taskLive.n,{credentials:'same-origin'}).then(function(r){
    return r.json().then(function(j){return {status:r.status,j:j};});
  }).then(function(x){
    var s=x.j||{};
    if(x.status===404){stopTaskClock();remember('peopleTask:'+key,null);setRunChip('bad','Not found');busy(false);return;}
    if(s.label){$('runtitle').textContent=s.label;}
    addRunLines(s.log);if(typeof s.log_total==='number'){taskLive.n=s.log_total;}
    if(s.state==='done'){stopTaskClock();remember('peopleTask:'+key,null);setRunChip('ok','Done');busy(false);loadHistory();}
    else if(s.state==='failed'){stopTaskClock();remember('peopleTask:'+key,null);setRunChip('bad','Failed (code '+s.exit_code+')');busy(false);loadHistory();}
    else{setTimeout(function(){pollTask(id,label);},2000);}
  }).catch(function(){setTimeout(function(){pollTask(id,label);},4000);});
}
function startRun(act,label,ask){
  if(ask&&typeof confirm==='function'&&!confirm(label+' for '+person+'?')){return;}
  busy(true);beginTask(label);
  sendJson('/api/people/'+encodeURIComponent(person)+'/run/'+act,{},function(x){
    if(x.j&&x.j.id){remember('peopleTask:'+key,x.j.id);pollTask(x.j.id,label);}
    else{stopTaskClock();setRunChip('bad','Failed');addRunLines([(x.j&&x.j.error)||'Could not start.']);busy(false);}
  });
}
function line(parent,text,cls){var li=document.createElement('li');if(cls){li.className=cls;}li.textContent=text;parent.appendChild(li);return li;}
function fillList(el,items,empty){
  el.textContent='';
  if(!items||!items.length){line(el,empty);return false;}
  return true;
}
function loadHistory(){
  fetch('/api/people/'+encodeURIComponent(person)+'/history',{credentials:'same-origin'}).then(function(r){return r.json();}).then(function(j){
    var h=$('history'),b=$('backups'),rs=$('runstat');
    if(rs&&j.run){
      var bits=[];
      if(j.run.country){bits.push('Country: '+j.run.country);}
      if(j.run.last_at){bits.push('Last run: '+j.run.last_at+(j.run.last_ok===false?' (failed)':' (ok)'));}
      else{bits.push('No search run yet');}
      rs.textContent=bits.join(' | ');
    }
    if(fillList(h,j.chat,'Nothing yet.')){
      j.chat.forEach(function(c){
        line(h,(c.at||'')+' - '+(c.kind==='refresh'?'Resume upload':'Change request')+' ('+c.state+'): '+(c.request||'')
          +((c.summary&&c.summary.length)?' - '+c.summary.join('; '):''));
      });
    }
    if(fillList(b,j.backups,'No earlier versions yet.')){
      j.backups.forEach(function(x){
        var li=document.createElement('li'),sp=document.createElement('span'),bt=document.createElement('button');
        sp.textContent=(x.at||x.id)+' - '+((x.files||[]).join(', '));
        bt.className='btn restore';bt.type='button';bt.dataset.id=x.id;bt.textContent='Restore this version';
        bt.addEventListener('click',function(){restore(x.id);});
        li.appendChild(sp);li.appendChild(bt);b.appendChild(li);
      });
    }
  }).catch(function(){});
}
function restore(id){
  busy(true);begin();
  sendJson('/api/people/'+encodeURIComponent(person)+'/restore',{backup:id},function(x){
    busy(false);stopClock();
    if(x.j&&x.j.ok){$('okmsg').textContent='Restored. A copy of the version you replaced was saved too.';panel('ok');loadHistory();}
    else{failBox(x.j&&x.j.error);}
  });
}
function showReview(s,id){
  var r=s.review||{},sum=$('rsum'),ch=$('rchanges'),w=$('rwarn');
  sum.textContent='';ch.textContent='';
  (r.summary||[]).forEach(function(t){line(sum,t);});
  if(!(r.summary||[]).length){line(sum,'The AI made no clear list of changes. Read the details below.');}
  (r.files||[]).forEach(function(f){
    var d=document.createElement('details'),sm=document.createElement('summary'),ul=document.createElement('ul');
    d.className='chg';sm.textContent=f.file+(f.changed?' (changed)':' (no change)');d.appendChild(sm);d.appendChild(ul);
    (f.added||[]).forEach(function(t){line(ul,'+ '+t,'add');});
    (f.removed||[]).forEach(function(t){line(ul,'- '+t,'rem');});
    ch.appendChild(d);
  });
  var sk=r.skills||{};
  if((sk.added&&sk.added.length)||(sk.removed&&sk.removed.length)){
    var d2=document.createElement('details'),s2=document.createElement('summary'),u2=document.createElement('ul');
    d2.className='chg';s2.textContent='Skills';d2.appendChild(s2);d2.appendChild(u2);
    (sk.added||[]).forEach(function(t){line(u2,'+ '+t,'add');});
    (sk.removed||[]).forEach(function(t){line(u2,'- '+t,'rem');});
    ch.appendChild(d2);
  }
  var pf=r.profile||{},names=Object.keys(pf);
  if(names.length){
    var d3=document.createElement('details'),s3=document.createElement('summary'),u3=document.createElement('ul');
    d3.className='chg';s3.textContent='Profile settings';d3.appendChild(s3);d3.appendChild(u3);
    names.forEach(function(k){line(u3,k+': '+JSON.stringify(pf[k].before)+' -> '+JSON.stringify(pf[k].after));});
    ch.appendChild(d3);
  }
  var warns=r.warnings||[];
  w.textContent=warns.join('\n');w.className=warns.length?'box warn':'box warn hide';
  live.reviewId=id;panel('review');busy(false);
}
function onDone(s){
  busy(false);stopClock();
  $('okmsg').textContent=s.state==='discarded'?'Changes thrown away. Nothing was changed.':(s.message||'Done.');
  panel('ok');loadHistory();
}
function started(x){
  if(x.j&&x.j.id){remember('peopleJob:'+key,x.j.id);follow(x.j.id,{key:key,review:showReview,done:onDone});}
  else{busy(false);failBox(x.j&&x.j.error);}
}
$('upload').addEventListener('click',function(){
  var f=$('newresume').files&&$('newresume').files[0],bad=fileProblem(f,max,types);
  if(bad){failBox(bad);return;}
  var p=pickNow(),fd=new FormData();
  fd.append('resume',f,f.name);fd.append('agent',p.agent);fd.append('model',p.model);
  busy(true);begin();
  fetch('/api/people/'+encodeURIComponent(person)+'/resume',{method:'POST',credentials:'same-origin',body:fd})
   .then(function(r){return r.json().then(function(j){return {status:r.status,j:j};});}).then(started).catch(function(){busy(false);failBox();});
});
$('send').addEventListener('click',function(){
  var msg=($('chatmsg').value||'').trim();
  if(!msg){failBox('Please type what you want changed.');return;}
  var p=pickNow();busy(true);begin();
  sendJson('/api/people/'+encodeURIComponent(person)+'/chat',{message:msg,agent:p.agent,model:p.model},started);
});
$('accept').addEventListener('click',function(){
  var id=live&&live.reviewId;if(!id){return;}
  busy(true);begin();
  sendJson('/api/people/job/'+id+'/accept',{},function(x){
    busy(false);stopClock();remember('peopleJob:'+key,null);
    if(x.j&&x.j.ok){$('okmsg').textContent='Accepted. The new resume is live. An older copy was saved so you can undo it below.';$('chatmsg').value='';panel('ok');loadHistory();}
    else{failBox(x.j&&x.j.error);}
  });
});
$('discard').addEventListener('click',function(){
  var id=live&&live.reviewId;if(!id){return;}
  busy(true);begin();
  sendJson('/api/people/job/'+id+'/discard',{},function(x){
    busy(false);stopClock();remember('peopleJob:'+key,null);
    if(x.j&&x.j.ok){$('okmsg').textContent='Changes thrown away. Nothing was changed.';panel('ok');loadHistory();}
    else{failBox(x.j&&x.j.error);}
  });
});
$('rundaily').addEventListener('click',function(){startRun('daily','Run daily search now',true);});
$('runsite').addEventListener('click',function(){startRun('site','Rebuild their website',false);});
$('runlog').addEventListener('click',function(){startRun('log',"Today's run log",false);});
loadAgents();loadHistory();
var oldTask=remember('peopleTask:'+key);
if(oldTask){busy(true);beginTask('Daily search');pollTask(oldTask,'Daily search');}
var old=remember('peopleJob:'+key);
if(old){busy(true);begin();follow(old,{key:key,review:showReview,done:onDone});}
})();
</script></body></html>
"""


def person_card(p):
    """One <li> for the hub list from a list_people() row (or a bare {"name":..}). Escapes everything."""
    n = html.escape(p.get("name", ""))
    me_href = "/as/%s/" % n
    bits = [html.escape(p.get("role") or "user")]
    if p.get("kit_short"):
        bits.append(html.escape(p["kit_short"]))
    if p.get("country"):
        bits.append("Searches: " + html.escape(p["country"]))
    bits.append("Resume updated: " + html.escape(p.get("resume_updated_text") or "never"))
    bits.append("Daily search: " + ("scheduled" if p.get("daily_timer") else "not scheduled yet"))
    flags = ""
    if p.get("pending_review"):
        flags += ' <span class="pill info">Review waiting</span>'
    if p.get("kit_ok") is False:
        flags += ' <span class="pill warn">Folder problem</span>'
    return ('<li><a class="pname" href="/people/%s">%s</a><span class="meta muted">%s%s</span>'
            '<a class="btn" href="%s">View jobs</a></li>' % (n, n, " | ".join(bits), flags, me_href))


def _fill(page, **kw):
    for k, v in kw.items():
        page = page.replace("{%s}" % k, v)
    return page


def hub_html(current, items, max_bytes, types, pwmin, countries=()):
    """The /people page. `items` is already-escaped <li> HTML (see person_card)."""
    from webapp import templates_html as T
    page = T.PEOPLE_PAGE
    # big blocks first, then the small data values (so data can never be mistaken for a block name)
    page = _fill(page, peoplecss=PEOPLE_CSS, progress=_PROGRESS, sharedjs=SHARED_JS)
    return _fill(page, max=str(int(max_bytes)), types=html.escape(",".join(types)), pwmin=str(int(pwmin)),
                 current=html.escape(current), items=items,
                 countryopts="".join('<option value="%s">%s</option>' % (html.escape(c["id"], quote=True), html.escape(c["name"]))
                                     for c in countries))


def person_html(name, site_href, max_bytes, types):
    page = _fill(PERSON_PAGE, sharedjs=SHARED_JS)
    return _fill(page, person=html.escape(name), site=html.escape(site_href, quote=True),
                 max=str(int(max_bytes)), types=html.escape(",".join(types)))
