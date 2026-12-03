"""HTML strings for the login page, CV waiting page, people page, server page and Google page.
Fill with html.escape()d values only. All pages share the design system in scripts/ui_theme.py."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from ui_theme import THEME  # noqa: E402

BASE_CSS = THEME + """
.top-in{min-height:56px;flex-wrap:nowrap}.brand{margin-right:auto}
main{max-width:460px;margin:24px auto;padding:0 16px}main.wide{max-width:920px}
.card{padding:22px}.card h1{margin:0 0 4px;font-size:1.4rem}.card h2{margin:0 0 4px;font-size:1.3rem}
form .btn{width:100%;margin-top:20px}input,select{width:100%}
.showpw{display:flex;align-items:center;gap:10px;min-height:44px;margin-top:8px;font-size:.92rem;color:var(--muted)}
.showpw input{width:22px;min-height:22px;height:22px;margin:0}
.err{color:var(--bad);background:var(--bad-bg);border:1px solid var(--bad);border-radius:var(--radius-s);padding:10px 12px;margin:14px 0 0}
.actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:16px}
.log{font:13px/1.45 var(--mono);background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-s);padding:10px 12px;
max-height:340px;overflow:auto;white-space:pre-wrap;word-break:break-word;margin:8px 0 0}
.box{border-radius:var(--radius-s);padding:10px 12px;margin:12px 0}.box.bad{border:1px solid var(--bad);background:var(--bad-bg);color:var(--bad)}
.box.warn{background:var(--maybe-bg);color:var(--maybe);border:1px solid var(--maybe)}
.hide{display:none}
"""

HEAD = ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        "<meta name=\"color-scheme\" content=\"light dark\"><meta name=\"robots\" content=\"noindex,nofollow\">"
        "<title>Job Finder - TITLE</title>\n<style>")


def _bar(right):
    return ('</style></head><body><a class="skip" href="#main">Skip to content</a>'
            '<header class="top"><div class="top-in"><a class="brand" href="/">Job <b>Finder</b></a>'
            '<div class="who">' + right + "</div></div></header>")


LOGIN_PAGE = HEAD.replace("TITLE", "Sign in") + BASE_CSS + _bar("") + """
<main id="main"><form class="card" method="post" action="/login" autocomplete="on">
<h1>Sign in</h1>
<p class="muted" style="margin:0">Use your own name and password.</p>
{error}
<label class="f" for="name">Name</label><input id="name" name="name" autocomplete="username" autocapitalize="none" required autofocus>
<label class="f" for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" required>
<label class="showpw"><input type="checkbox" id="showpw"> Show password</label>
<button class="btn primary" type="submit">Sign in</button>
</form></main>
<script>document.getElementById('showpw').addEventListener('change',function(e){document.getElementById('password').type=e.target.checked?'text':'password';});</script>
</body></html>
"""

PEOPLE_PAGE = HEAD.replace("TITLE", "People") + BASE_CSS + "{peoplecss}" + _bar('<a href="/logout">Log out</a>') + r"""
<main id="main" class="wide" data-max="{max}" data-types="{types}" data-pwmin="{pwmin}"><div class="card">
<h1>People</h1><p class="muted" style="margin:0">Signed in as {current}. Open a person to update their resume.</p>
<ul class="people" id="plist">{items}</ul>
<div class="actions"><a class="btn" href="/">Back to my jobs</a></div>

<div class="sect"><h2>Add a person</h2>
<form id="addform" autocomplete="off">
<label class="f" for="name">Name (letters, numbers, dash)</label><input id="name" name="name" autocapitalize="none" autocomplete="off">
<label class="f" for="password">Password</label><input id="password" name="password" type="password" autocomplete="new-password">
<label class="showpw"><input type="checkbox" id="showpw"> Show password</label>
<label class="f" for="role">Type of account</label><select id="role"><option value="user">User (sees only their own jobs)</option><option value="admin">Admin (can manage everyone)</option></select>
<label class="f" for="country">Which country should they search jobs in?</label>
<select id="country"><option value="">Choose a country...</option>{countryopts}</select>
<label class="check"><input type="checkbox" id="needsvisa" checked><span>They need a visa or work permit there. Untick if they can already work in that country.</span></label>
<p class="muted note">This sets the job sites, the CV style and the visa and sponsorship checks for that country.</p>
<label class="f" for="agent">Which AI should read the resume?</label><select id="agent"></select>
<div id="mwrap"><label class="f" for="model">Model</label><select id="model"></select></div>
<p class="muted note" id="anote"></p>
<label class="f" for="resume">Their resume (PDF, DOCX, TXT or MD)</label>
<input id="resume" name="resume" type="file" accept=".pdf,.docx,.txt,.md">
<label class="check"><input type="checkbox" id="copyenv" checked><span>Share my AI and Apify logins with this person. Their searches and CVs then run on your accounts and your usage. Untick to give them none.</span></label>
<button class="btn primary" id="add" type="button">Add this person</button>
</form></div>

<div class="sect">{progress}</div>
</div></main>
<script>
(function(){
{sharedjs}
var main=$('main'),max=parseInt(main.dataset.max||'5242880',10)||5242880,pwmin=parseInt(main.dataset.pwmin||'8',10)||8;
var types=(main.dataset.types||'pdf,docx,txt,md').split(',');
afterEnd=function(){$('add').disabled=false;};
function started(x){
  if(x.j&&x.j.id){follow(x.j.id,{key:'new',done:onDone});}
  else{$('add').disabled=false;failBox(x.j&&x.j.error);}
}
function onDone(s){
  $('add').disabled=false;stopClock();
  $('okmsg').textContent=s.message||'Done.';panel('ok');
  var nm=($('name').value||'').trim().toLowerCase();
  if(nm&&s.state==='done'){
    var li=document.createElement('li'),a=document.createElement('a');
    a.className='pname';a.href='/people/'+encodeURIComponent(nm);a.textContent=nm;li.appendChild(a);$('plist').appendChild(li);
    var ok=$('ok'),lnk=document.createElement('a');
    lnk.className='btn primary';lnk.href='/people/'+encodeURIComponent(nm);lnk.textContent='Open '+nm+' and run search';
    ok.appendChild(lnk);
  }
  $('password').value='';
}
function go(){
  var name=($('name').value||'').trim().toLowerCase(),pw=$('password').value||'',f=$('resume').files&&$('resume').files[0];
  if(!name){failBox('Please type a name.');return;}
  if(!$('country').value){failBox('Please choose a country.');return;}
  if(pw.length<pwmin){failBox('The password must be at least '+pwmin+' characters.');return;}
  var bad=fileProblem(f,max,types);
  if(bad){failBox(bad);return;}
  var p=pickNow(),fd=new FormData();
  fd.append('name',name);fd.append('password',pw);fd.append('role',$('role').value);
  fd.append('agent',p.agent);fd.append('model',p.model);fd.append('copy_env',$('copyenv').checked?'1':'0');
  fd.append('country',$('country').value);fd.append('needs_sponsorship',$('needsvisa').checked?'1':'0');
  fd.append('resume',f,f.name);
  $('add').disabled=true;begin();
  fetch('/api/people',{method:'POST',credentials:'same-origin',body:fd})
   .then(function(r){return r.json().then(function(j){return {status:r.status,j:j};});}).then(started)
   .catch(function(){$('add').disabled=false;failBox();});
}
$('add').addEventListener('click',go);
$('addform').addEventListener('submit',function(e){if(e&&e.preventDefault){e.preventDefault();}go();});
bindShowPw();loadAgents();
})();
</script></body></html>
"""

CV_PAGE = HEAD.replace("TITLE", "Your CV") + BASE_CSS + """
.spin{width:36px;height:36px;border:4px solid var(--border);border-top-color:var(--accent);border-radius:50%;animation:s 1s linear infinite;margin:8px 0}
@keyframes s{to{transform:rotate(360deg)}}
iframe{width:100%;height:75vh;border:1px solid var(--border);border-radius:var(--radius-s);margin-top:14px;background:#fff}
details{margin-top:14px}summary{cursor:pointer;color:var(--muted);min-height:44px;display:flex;align-items:center}
h3{margin:14px 0 0;font-size:.95rem}
""" + _bar('<a href="/">Back to my jobs</a><a href="/logout">Log out</a>') + """
<main id="main" class="wide"><div class="card" id="app" data-url="{url}" data-fresh="{fresh}">
<h1>Your CV</h1>
<div id="pick" class="hide">
<label class="f" for="agent">Which AI should make it?</label><select id="agent"></select>
<div id="mwrap"><label class="f" for="model">Model</label><select id="model"></select></div>
<p class="muted" id="anote"></p>
<div class="actions"><button class="btn primary" id="go" type="button">Make my CV</button> <a class="btn" href="/">Back to my jobs</a></div></div>
<div id="wait" class="hide" role="status"><div class="spin" aria-hidden="true"></div>
<p><strong>Making your CV for this job.</strong> <span class="muted">Elapsed <span id="t">00:00</span></span></p>
<p class="muted">This takes a few minutes. Please keep this page open.</p></div>
<div id="fail" class="hide" role="alert"><div class="box bad" id="msg"></div></div>
<div id="ok" class="hide"><p><strong id="okmsg">Your CV is ready.</strong></p>
<div class="box warn hide" id="note">PDF maker not available \u2014 this is the CV as a web page. Use your browser's Print \u2192 Save as PDF.</div>
<div class="actions"><a class="btn primary" id="dl" href="#">Download</a> <a class="btn hide" id="fresh" href="#">Make a fresh one</a> <a class="btn" href="/">Back to my jobs</a></div>
<iframe id="pdf" title="CV preview"></iframe></div>
<div id="steps" class="hide"><h3 id="stitle">What's happening</h3><pre class="log" id="log" aria-live="polite"></pre></div>
<div id="failbtn" class="hide"><div class="actions"><a class="btn primary" href="/">Back to my jobs</a></div></div>
</div></main>
<script>
(function(){
var app=document.getElementById('app'),url=app.dataset.url,fresh=app.dataset.fresh==='1',logEl=document.getElementById('log');
var t0=Date.now(),clock=null,n=0;
function $(i){return document.getElementById(i);}
function show(id){['pick','wait','fail','ok'].forEach(function(x){$(x).className=x===id?'':'hide';});}
function tick(){var s=Math.floor((Date.now()-t0)/1000),m=Math.floor(s/60);s=s%60;$('t').textContent=(m<10?'0':'')+m+':'+(s<10?'0':'')+s;}
function addLines(a){
  if(!a||!a.length)return;
  logEl.textContent+=(logEl.textContent?'\\n':'')+a.join('\\n');
  logEl.scrollTop=logEl.scrollHeight;
}
function fail(m){clearInterval(clock);$('msg').textContent=m||'Something went wrong. Please try again.';show('fail');$('failbtn').className='';}
function collapse(){
  var d=document.createElement('details'),sm=document.createElement('summary');
  sm.textContent='Show steps';d.appendChild(sm);d.appendChild(logEl);
  $('steps').replaceChildren(d);
}
function poll(id){
  fetch('/api/cv/'+id+'?since='+n,{credentials:'same-origin'}).then(function(r){return r.json();}).then(function(s){
    addLines(s.log);if(typeof s.log_total==='number'){n=s.log_total;}
    if(s.state==='done'){
      clearInterval(clock);
      $('pdf').src='/cv/'+id+'/view';
      $('dl').href='/cv/'+id+'/download';
      $('dl').textContent=s.kind==='html'?'Download HTML':'Download PDF';
      $('note').className=s.kind==='html'?'box warn':'hide';
      if(s.message){$('okmsg').textContent=s.message;}
      if(s.saved){$('fresh').className='btn';$('fresh').href='/cv?url='+encodeURIComponent(url)+'&fresh=1';}
      show('ok');collapse();
    } else if(s.state==='failed'){fail(s.message);}
    else {setTimeout(function(){poll(id);},2000);}
  }).catch(function(){setTimeout(function(){poll(id);},4000);});
}
function start(agent,model){
  show('wait');$('steps').className='';t0=Date.now();clock=setInterval(tick,1000);
  fetch('/api/cv',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:url,fresh:fresh,agent:agent,model:model})})
   .then(function(r){return r.json();}).then(function(j){if(j.id){poll(j.id);}else{fail(j.error);}}).catch(function(){fail();});
}
function opt(sel,value,text,off){var o=document.createElement('option');o.value=value;o.textContent=text;o.disabled=!!off;sel.appendChild(o);}
function remember(k,v){try{if(v===undefined){return localStorage.getItem(k)||'';}localStorage.setItem(k,v);}catch(e){}return '';}
function chooser(list){
  var a=$('agent'),m=$('model'),ready=list.filter(function(x){return x.ready;});
  if(!ready.length){fail('No AI tool is ready on this server. See docs/AI-AGENTS.md.');return;}
  opt(a,'','Automatic (tries '+ready.map(function(x){return x.name;}).join(', then ')+')');
  list.forEach(function(x){opt(a,x.id,x.ready?x.name:x.name+' - '+x.reason,!x.ready);});
  function models(){
    var x=ready.filter(function(y){return y.id===a.value;})[0];
    m.textContent='';$('mwrap').className=x&&x.models.length?'':'hide';$('anote').textContent=x?x.note:'';
    if(!x)return;
    opt(m,'','Usual ('+(x.default_model||'its own default')+')');
    x.models.forEach(function(y){opt(m,y.id,y.name);});
    var was=remember('cvModel:'+x.id);
    if(x.models.some(function(y){return y.id===was;})){m.value=was;}
  }
  var last=remember('cvAgent');
  if(ready.some(function(x){return x.id===last;})){a.value=last;}
  a.addEventListener('change',models);models();
  $('go').addEventListener('click',function(){
    remember('cvAgent',a.value);if(a.value){remember('cvModel:'+a.value,m.value);}
    start(a.value,a.value?m.value:'');
  });
  show('pick');
}
fetch('/api/agents?url='+encodeURIComponent(url),{credentials:'same-origin'}).then(function(r){return r.json();}).then(function(j){
  if(!j.agents){fail(j.error);return;}
  if(j.saved&&!fresh){start('','');}else{chooser(j.agents);}
}).catch(function(){fail();});
})();
</script></body></html>
"""

SERVER_PAGE = HEAD.replace("TITLE", "Server") + BASE_CSS + """
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px;margin-top:12px}
button.act{margin:0;text-align:left;display:flex;flex-direction:column;gap:4px;padding:12px 14px;min-height:64px;font:inherit;color:var(--text);
background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-s);cursor:pointer}
button.act:hover{background:var(--surface2);border-color:var(--accent)}
button.act span{font-weight:400;font-size:.85rem;color:var(--muted)}
button.act[disabled]{opacity:.5;cursor:not-allowed}
.chip{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.85rem;font-weight:700;border:1px solid var(--border)}
.chip.run{color:var(--blue);background:var(--blue-bg)}.chip.ok{color:var(--apply);background:var(--apply-bg)}.chip.bad{color:var(--bad);background:var(--bad-bg)}
""" + _bar('<a href="/">Back to my jobs</a><a href="/logout">Log out</a>') + """
<main id="main" class="wide"><div class="card">
<h1>Server</h1>
<p class="muted" style="margin:4px 0 0">Safe buttons only. Pick one to run it.</p>
<div class="grid" id="grid">{buttons}</div>
<div id="out" class="hide"><h2 style="margin:18px 0 0;font-size:1rem"><span id="title"></span> <span class="chip run" id="chip" role="status">Running</span> <span class="muted">Elapsed <span id="t">00:00</span></span></h2>
<pre class="log" id="log" aria-live="polite"></pre></div>
</div></main>
<script>
(function(){
function $(i){return document.getElementById(i);}
var logEl=$('log'),n=0,t0=0,clock=null,timer=null,busy=false;
function setChip(cls,txt){$('chip').className='chip '+cls;$('chip').textContent=txt;}
function tick(){var s=Math.floor((Date.now()-t0)/1000),m=Math.floor(s/60);s=s%60;$('t').textContent=(m<10?'0':'')+m+':'+(s<10?'0':'')+s;}
function addLines(a){
  if(!a||!a.length)return;
  logEl.textContent+=(logEl.textContent?'\\n':'')+a.join('\\n');
  logEl.scrollTop=logEl.scrollHeight;
}
function lock(on){busy=on;var b=document.querySelectorAll('button.act');for(var i=0;i<b.length;i++){b[i].disabled=on;}}
function stopClock(){if(clock){clearInterval(clock);clock=null;}}
function begin(label){
  logEl.textContent='';n=0;t0=Date.now();$('title').textContent=label;$('out').className='';
  setChip('run','Running');tick();stopClock();clock=setInterval(tick,1000);lock(true);
}
function problem(m){stopClock();setChip('bad','Failed');addLines([m||'Something went wrong.']);lock(false);}
function poll(id){
  fetch('/api/server/task/'+id+'?since='+n,{credentials:'same-origin'}).then(function(r){return r.json();}).then(function(s){
    addLines(s.log);if(typeof s.log_total==='number'){n=s.log_total;}
    if(s.state==='done'){stopClock();setChip('ok','Done');lock(false);}
    else if(s.state==='failed'){stopClock();setChip('bad','Failed (code '+s.exit_code+')');lock(false);}
    else{timer=setTimeout(function(){poll(id);},2000);}
  }).catch(function(){timer=setTimeout(function(){poll(id);},4000);});
}
function waitBack(tries){
  fetch('/server',{credentials:'same-origin',cache:'no-store'}).then(function(r){
    if(r.ok){stopClock();setChip('ok','Done');addLines(['The website is back.']);lock(false);}
    else{throw new Error('x');}
  }).catch(function(){
    if(tries>30){problem('The website did not come back yet. Reload this page in a minute.');}
    else{setTimeout(function(){waitBack(tries+1);},2000);}
  });
}
function run(btn){
  if(busy)return;
  var label=btn.querySelector('strong').textContent;
  var hp=btn.querySelector('span');
  if(btn.dataset.confirm==='1'&&!window.confirm(label+'?'+(hp?'\\n\\n'+hp.textContent:'')))return;
  begin(label);
  fetch('/api/server/'+encodeURIComponent(btn.dataset.id),{method:'POST',credentials:'same-origin'})
   .then(function(r){return r.json();}).then(function(j){
    if(j.id){poll(j.id);}
    else if(j.restart){addLines([j.message]);setTimeout(function(){waitBack(0);},3000);}
    else{problem(j.error);}
   }).catch(function(){problem('Could not reach the server.');});
}
var bs=document.querySelectorAll('button.act');
for(var i=0;i<bs.length;i++){bs[i].addEventListener('click',function(e){run(e.currentTarget);});}
})();
</script></body></html>
"""

GOOGLE_PAGE = HEAD.replace("TITLE", "Gmail Connect") + BASE_CSS + """
.card+.card{margin-top:16px}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.chip{display:inline-block;padding:3px 11px;border-radius:999px;font-size:.85rem;font-weight:700;border:1px solid var(--border)}
.chip.ok{color:var(--apply);background:var(--apply-bg)}.chip.warn{color:var(--maybe);background:var(--maybe-bg)}
.chip.bad{color:var(--bad);background:var(--bad-bg)}
textarea{width:100%;min-height:110px;font:13px/1.4 var(--mono);padding:10px 12px;border:1px solid var(--border);
border-radius:var(--radius-s);background:var(--bg);color:var(--text);resize:vertical}
ol.steps{margin:10px 0 14px;padding-left:20px;line-height:1.55;color:var(--muted);font-size:.92rem}
ol.steps li+li{margin-top:4px}
.hand{list-style:none;padding:0;margin:8px 0 0;display:grid;gap:6px}
.hand li{padding:8px 10px;border:1px solid var(--border);border-radius:var(--radius-s);background:var(--bg);font-size:.9rem}
.box.ok{background:var(--apply-bg);color:var(--apply);border:1px solid var(--apply)}
details{margin-top:12px}summary{cursor:pointer;color:var(--muted);font-weight:600}
""" + _bar('<a href="/">Back to my jobs</a><a href="/logout">Log out</a>') + """
<main id="main" class="wide" data-status="{status_json}">
<div class="card">
  <div class="row">
    <div>
      <h1>Gmail (Read-Only)</h1>
      <p class="muted" style="margin:4px 0 0">Reads company replies (interview, rejection, offer) and updates your tracker. Never sends or deletes email.</p>
    </div>
    <span class="chip warn" id="badge" role="status">Checking…</span>
  </div>
  <div id="msg" class="box hide" role="alert"></div>
</div>

<div class="card" id="connected-card">
  <h2>Sync &amp; Status</h2>
  <p class="muted" id="scan-summary" style="margin:6px 0 0">No scan run yet.</p>
  <div class="actions">
    <button class="btn primary" id="scan-btn" type="button">Scan Gmail now (14 days)</button>
    <button class="btn" id="disconnect-btn" type="button">Disconnect Google</button>
  </div>
  <pre class="log hide" id="scan-log" aria-live="polite"></pre>
  <div id="hand-wrap" class="hide">
    <h3 style="margin:14px 0 0;font-size:.95rem">Recent updates</h3>
    <ul class="hand" id="hand-list"></ul>
  </div>
</div>

<div class="card" id="auth-card">
  <h2>Quick Connect: Gmail App Password</h2>
  <p class="muted" style="margin:4px 0 0">Fastest option (1 minute, never expires). Saved privately for your own login only, and opened in read-only IMAP mode.</p>
  <ol class="steps">
    <li>Make sure <b>2-Step Verification</b> is ON in your Google Account.</li>
    <li>Open <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noopener noreferrer">Google App Passwords</a>, enter any name (e.g. <code>Job Finder</code>), and click <b>Create</b>.</li>
    <li>Enter your Gmail and paste the 16-character password below:</li>
  </ol>
  <label class="f" for="imap-email">Gmail address</label>
  <input id="imap-email" type="email" autocomplete="email" placeholder="you@gmail.com">
  <label class="f" for="imap-pass">16-character App Password</label>
  <input id="imap-pass" type="password" autocomplete="off" placeholder="abcd efgh ijkl mnop">
  <div class="actions"><button class="btn primary" id="save-imap-btn" type="button">Verify &amp; Connect Gmail</button></div>

  <details style="margin-top:18px"><summary>Advanced: Connect with Google Cloud OAuth instead (strict gmail.readonly)</summary>
  <p class="muted" style="margin:8px 0 0">Uses strict <code>gmail.readonly</code> permission. Works over your server IP without needing a domain.</p>
  <div id="step-client">
    <ol class="steps">
      <li>Open <a href="https://console.cloud.google.com" target="_blank" rel="noopener noreferrer">Google Cloud Console</a> → create a project → <b>APIs &amp; Services → Library → Gmail API → Enable</b>.</li>
      <li><b>OAuth consent screen</b> → External → add your Gmail under <b>Test users</b>.</li>
      <li><b>Credentials → Create OAuth client ID → Desktop app</b> → <b>Download JSON</b>.</li>
    </ol>
    <label class="f" for="client-file">Upload client JSON file</label>
    <input id="client-file" type="file" accept=".json,application/json">
    <label class="f" for="client-text">Or paste the client JSON here</label>
    <textarea id="client-text" placeholder='{"installed":{"client_id":"...","client_secret":"..."}}'></textarea>
    <div class="actions"><button class="btn primary" id="save-client-btn" type="button">Save OAuth client</button></div>
  </div>
  <div id="step-oauth" class="hide" style="margin-top:14px">
    <p class="muted" id="client-hint" style="margin:0 0 10px"></p>
    <div class="actions" style="margin-top:8px">
      <button class="btn primary" id="start-auth-btn" type="button">1. Open Google Sign-In (Read-Only)</button>
    </div>
    <p id="auth-link-wrap" class="hide" style="margin:10px 0 0;font-size:.9rem">
      If a new tab didn't open: <a id="auth-link" href="#" target="_blank" rel="noopener noreferrer">Open Google Sign-In</a>
    </p>
    <div id="finish-wrap" class="hide" style="margin-top:14px">
      <p class="muted" style="margin:0 0 6px">After approving, the browser lands on a <code>127.0.0.1</code> page that fails to load — that is normal. Copy the <b>full URL</b> from the address bar and paste it here:</p>
      <label class="f" for="pasted-url">Redirected URL</label>
      <input id="pasted-url" type="url" placeholder="http://127.0.0.1:8765/?state=...&amp;code=...">
      <div class="actions"><button class="btn primary" id="finish-auth-btn" type="button">2. Complete connection</button></div>
    </div>
    <details><summary>Replace OAuth client JSON</summary><div id="replace-slot"></div></details>
  </div>
  </details>
</div>
</main>
<script>
(function(){
function $(i){return document.getElementById(i);}
var main=$('main'),st=JSON.parse(main.dataset.status||'{}');
function showMsg(txt,kind){
  var el=$('msg');
  if(!txt){el.className='box hide';el.textContent='';return;}
  el.className='box '+(kind==='bad'?'bad':(kind==='ok'?'ok':'warn'));
  el.textContent=txt;
}
function post(url,body){
  return fetch(url,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})})
   .then(function(r){
     return r.text().then(function(txt){
       var j=null;try{j=JSON.parse(txt);}catch(_e){}
       if(!j)throw new Error('Server error (HTTP '+r.status+'). Reload and try again.');
       if(!r.ok)throw new Error(j.error||'Request failed.');
       return j;
     });
   });
}
function render(s){
  st=s||st;
  var badge=$('badge');
  if(st.connected){
    badge.className='chip ok';
    badge.textContent=st.method==='app_password'
      ?('Connected ('+(st.email||'App Password')+')')
      :'Connected (read-only OAuth)';
  }
  else if(st.has_client){badge.className='chip warn';badge.textContent='Client saved · sign in';}
  else{badge.className='chip warn';badge.textContent='Not connected';}

  $('connected-card').className=st.connected?'card':'card hide';
  if(st.has_client){
    $('step-oauth').className='';
    $('replace-slot').appendChild($('step-client'));
    $('client-hint').textContent='Saved Desktop OAuth client: '+(st.client_hint||'ready');
  }else{
    $('step-oauth').className='hide';
    $('step-oauth').parentNode.insertBefore($('step-client'),$('step-oauth'));
  }

  var ls=st.last_scan;
  if(ls&&ls.at){
    var txt='Last scan: '+ls.at+' · '+ls.scanned+' checked · '+ls.updated+' updated';
    if(ls.check_by_hand_count)txt+=' · '+ls.check_by_hand_count+' check by hand (see Scan log)';
    if(ls.error)txt+=' · Error: '+ls.error;
    $('scan-summary').textContent=txt;
  }else{
    $('scan-summary').textContent='No scan run yet.';
  }
  var ch=(ls&&ls.changes)||[];
  var tc=(ls&&ls.tracked_check)||[];
  var ul=$('hand-list');ul.replaceChildren();
  if(ch.length||tc.length){
    $('hand-wrap').className='';
    ch.forEach(function(h){
      var li=document.createElement('li');
      var tag=document.createElement('span');
      tag.className='chip '+(h.sentiment==='negative'?'bad':'ok');
      tag.style.marginRight='8px';
      tag.textContent=h.sentiment==='negative'?'Negative':'Positive';
      li.appendChild(tag);
      var t=(h.company?h.company:'')+(h.title?' ('+h.title+')':'')+' · '+(h.to||'')+(h.subject?' — '+h.subject:'');
      li.appendChild(document.createTextNode(t));
      ul.appendChild(li);
    });
    tc.forEach(function(line){
      var li=document.createElement('li');
      var tag=document.createElement('span');
      tag.className='chip warn';tag.style.marginRight='8px';tag.textContent='Check';
      li.appendChild(tag);
      li.appendChild(document.createTextNode(line));
      ul.appendChild(li);
    });
  }else{$('hand-wrap').className='hide';}
}
$('save-imap-btn').addEventListener('click',function(){
  showMsg('');var btn=$('save-imap-btn');btn.disabled=true;btn.textContent='Checking Gmail…';
  post('/api/google/app-password',{email:$('imap-email').value,app_password:$('imap-pass').value}).then(function(s){
    $('imap-pass').value='';render(s);showMsg('Gmail connected (App Password, read-only IMAP). You can scan now!','ok');
  }).catch(function(e){showMsg(e.message,'bad');})
   .finally(function(){btn.disabled=false;btn.textContent='Verify & Connect Gmail';});
});
$('client-file').addEventListener('change',function(e){
  var f=e.target.files&&e.target.files[0];if(!f)return;
  var r=new FileReader();r.onload=function(){$('client-text').value=String(r.result||'');};r.readAsText(f);
});
$('save-client-btn').addEventListener('click',function(){
  showMsg('');
  post('/api/google/client',{json:$('client-text').value}).then(function(s){
    $('client-text').value='';render(s);showMsg('OAuth client saved. Now click Step 1 below to sign in.','ok');
  }).catch(function(e){showMsg(e.message,'bad');});
});
$('start-auth-btn').addEventListener('click',function(){
  showMsg('');
  post('/api/google/start',{}).then(function(j){
    $('auth-link').href=j.auth_url;
    $('auth-link-wrap').className='';
    $('finish-wrap').className='';
    window.open(j.auth_url,'_blank','noopener,noreferrer');
  }).catch(function(e){showMsg(e.message,'bad');});
});
$('finish-auth-btn').addEventListener('click',function(){
  showMsg('');
  post('/api/google/finish',{url:$('pasted-url').value}).then(function(s){
    $('pasted-url').value='';$('finish-wrap').className='hide';$('auth-link-wrap').className='hide';
    render(s);showMsg('Google connected (read-only Gmail). You can scan now!','ok');
  }).catch(function(e){showMsg(e.message,'bad');});
});
$('scan-btn').addEventListener('click',function(){
  showMsg('');var btn=$('scan-btn');btn.disabled=true;btn.textContent='Scanning…';
  post('/api/google/scan',{}).then(function(j){
    $('scan-log').textContent=j.output||'Done.';$('scan-log').className='log';
    render(j.status);
  }).catch(function(e){showMsg(e.message,'bad');})
   .finally(function(){btn.disabled=false;btn.textContent='Scan Gmail now (14 days)';});
});
$('disconnect-btn').addEventListener('click',function(){
  if(!window.confirm('Disconnect Google Gmail tracking?'))return;
  showMsg('');
  post('/api/google/disconnect',{}).then(function(s){
    $('scan-log').className='log hide';render(s);showMsg('Google disconnected.','ok');
  }).catch(function(e){showMsg(e.message,'bad');});
});
render(st);
})();
</script></body></html>
"""
