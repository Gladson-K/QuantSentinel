SPA_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><title>DecisionGraph</title>
<style>body{font-family:system-ui;max-width:900px;margin:2rem auto}table{width:100%;border-collapse:collapse}
td,th{border:1px solid #ddd;padding:.4rem}button{margin-right:.3rem}.muted{color:#666}</style>
</head>
<body>
<h1>DecisionGraph</h1>
<p class="muted">Local workspace. Owner-reviewed AI-assisted decisions.</p>
<label>User <input id="user" value="alice"></label>
<label>Workspace <input id="workspace" value="ws-1"></label>
<button onclick="load()">Refresh</button>
<h2>Decision feed</h2><table id="feed"></table>
<h2>New decision</h2>
<input id="title" placeholder="Title"><input id="statement" placeholder="Statement">
<button onclick="create()">Create</button>
<h2>Audit</h2><ul id="audit"></ul>
<script src="/app.js"></script>
</body></html>
"""

SPA_JS = """function headers(){return {'Content-Type':'application/json','X-User':document.getElementById('user').value};}
function ws(){return document.getElementById('workspace').value;}
async function load(){
  const r=await fetch('/decisions?workspace='+encodeURIComponent(ws()),{headers:headers()});
  const data=await r.json();
  const rows=(data.decisions||[]).map(d=>`<tr><td>${d.id}</td><td>${d.title}</td><td>${d.status}</td>
    <td><button onclick="transition('${d.id}','accepted')">Accept</button>
    <button onclick="transition('${d.id}','archived')">Archive</button></td></tr>`).join('');
  document.getElementById('feed').innerHTML='<tr><th>ID</th><th>Title</th><th>Status</th><th>Actions</th></tr>'+rows;
  const a=await fetch('/audit?workspace='+encodeURIComponent(ws()),{headers:headers()});
  const events=await a.json();
  document.getElementById('audit').innerHTML=(events.events||[]).map(e=>`<li>${e.action}: ${e.target}</li>`).join('');
}
async function create(){
  await fetch('/decisions',{method:'POST',headers:headers(),body:JSON.stringify({
    workspace_id:ws(),title:document.getElementById('title').value,
    statement:document.getElementById('statement').value,owner:document.getElementById('user').value})});
  load();
}
async function transition(id,status){
  await fetch('/decisions/'+id+'/transition',{method:'POST',headers:headers(),body:JSON.stringify({status:status})});
  load();
}
load();
"""
