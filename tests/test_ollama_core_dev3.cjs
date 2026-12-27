const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const app={graph:{_nodes:[]},registerExtension(){}};
const env={app,api:{},console};vm.createContext(env);
vm.runInContext(fs.readFileSync(path.join(root,'web/director_state.js'),'utf8').replace(/^import .* from .*;\s*$/gm,'').replaceAll('import.meta.url', '"http://localhost/extensions/h3-obvpm-director/director_state.js"'),env);
function graph(doc){
  const g={_nodes:doc.nodes,links:{}};
  for(const l of doc.links)g.links[Array.isArray(l)?l[0]:l.id]=l;
  g.getNodeById=id=>g._nodes.find(n=>String(n.id)===String(id));
  for(const n of g._nodes){n.graph=g;n.widgets=Object.entries(n.widgets_values_named||{}).map(([name,value])=>({name,value}));}
  return g;
}
const w=JSON.parse(fs.readFileSync(path.join(root,'examples','H3-Director-Portable-OBVPM-Ollama.json'),'utf8'));
app.graph=graph(w);const d=w.definitions.subgraphs[0],host=app.graph._nodes.find(n=>n.type===d.id);host.subgraph=graph(d);host.subgraph.inputs=d.inputs;host.subgraph.outputs=d.outputs;env.host=host;
let run=expr=>vm.runInContext(expr,env);assert.equal(run('isCore(host)'),true);
let diagnostic=run('coreDiagnostics(host)');assert.equal(diagnostic.generators.length,2);assert.equal(diagnostic.editors.length,1);assert.equal(diagnostic.compatible,false);
const connectivity=[...host.subgraph._nodes,...app.graph._nodes].find(n=>n.type==='OllamaImageList_Connectivity');connectivity.widgets.find(w=>w.name==='model').value='local-vision-model';
assert.equal(run('coreDiagnostics(host).compatible'),true);
assert.equal(run('coreDiagnostics(host).generators[0].id'),1753);assert.equal(run('coreDiagnostics(host).generators[1].id'),1756);
const first=run('coreSeedTarget(host,coreDiagnostics(host).generators[0])'),second=run('coreSeedTarget(host,coreDiagnostics(host).generators[1])');
assert.notEqual(first.id,second.id);assert.equal(first.widgets.find(w=>w.name==='use_seed').value,true);assert.equal(second.widgets.find(w=>w.name==='use_seed').value,true);
assert.equal(first.widgets.find(w=>w.name==='num_predict').value,8192);assert.equal(second.widgets.find(w=>w.name==='num_predict').value,4096);
const fingerprint=()=>run('coreFingerprint(host,coreDiagnostics(host).snapshot,coreDiagnostics(host).editor)');
for(const [n,key,v] of [[connectivity,'model','another-model'],[first,'seed',43],[second,'temperature',0.6]]){
  const widget=n.widgets.find(w=>w.name===key),before=fingerprint(),old=widget.value;widget.value=v;assert.notEqual(fingerprint(),before,key);widget.value=old;
}
// Graph order must not affect pass discovery.
host.subgraph._nodes.reverse();assert.equal(run('coreDiagnostics(host).generators[0].id'),1753);assert.equal(run('coreDiagnostics(host).generators[1].id'),1756);assert.equal(run('coreDiagnostics(host).compatible'),true);
const gen=run('coreDiagnostics(host).generators[0]');const input=gen.inputs.find(i=>i.name==='images');assert.notEqual(input.link,null);assert.equal(run('coreDiagnostics(host).generators[1].inputs.find(i=>i.name==="images").link'),null);
let system=gen.inputs.find(i=>i.name==='system'),old=system.link;system.link=null;assert.equal(run('coreDiagnostics(host).compatible'),false);system.link=old;
assert.equal(run('coreDiagnostics(host).configurationIssue'),'');
connectivity.widgets.find(w=>w.name==='model').value='';
assert.equal(run('coreDiagnostics(host).configurationIssue'),'Model not configured');
assert.match(run('buildCoreStatusReport(host)'),/FAIL · Model not configured/);
assert.equal(run('coreDiagnostics(host).compatible'),false);
let p=gen.inputs.find(i=>i.name==='prompt'),saved=p.link;p.link=null;
assert.equal(run('coreDiagnostics(host).configurationIssue'),'');
assert.match(run('buildCoreStatusReport(host)'),/missing\/incompatible Core/);p.link=saved;
assert.equal(first.widgets.find(w=>w.name==='use_num_predict').value,false);
assert.equal(second.widgets.find(w=>w.name==='use_temperature').value,false);
console.log('PASS native Ollama core, shared connection, independent options, pass discovery, wiring and missing-model status');
