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
function load(name){const w=JSON.parse(fs.readFileSync(path.join(root,'examples',name),'utf8'));app.graph=graph(w);const d=w.definitions.subgraphs[0],host=app.graph._nodes.find(n=>n.type===d.id);host.subgraph=graph(d);host.subgraph.inputs=d.inputs;host.subgraph.outputs=d.outputs;env.host=host;return host;}
let h=load('H3-Director-Portable-OBVPM-OpenAI.json');let run=expr=>vm.runInContext(expr,env);assert.equal(run('isCore(host)'),true);let d=run('coreDiagnostics(host)');assert.equal(d.generators.length,2);assert.equal(d.editors.length,1);assert.equal(d.compatible,false);assert.equal(d.configurationIssue,'Model not configured');assert.match(run('buildCoreStatusReport(host)'),/FAIL · Model not configured/);assert.equal(d.generators[0].id,2);assert.equal(d.generators[1].id,6);
for(const gen of d.generators)gen.widgets.find(w=>w.name==='model').value='model-id';
assert.equal(run('coreDiagnostics(host).compatible'),true);let first=run('coreFingerprint(host,coreDiagnostics(host).snapshot,coreDiagnostics(host).editor)');
for(const key of ['seed','base_url','model','extra_body','temperature']){let w=d.generators[0].widgets.find(w=>w.name===key),old=w.value;w.value=String(old)+'-new';assert.notEqual(run('coreFingerprint(host,coreDiagnostics(host).snapshot,coreDiagnostics(host).editor)'),first,key);w.value=old;}
let url=d.generators[0].widgets.find(w=>w.name==='base_url'),oldUrl=url.value;url.value='';assert.equal(run('coreDiagnostics(host).configurationIssue'),'Endpoint not configured');url.value=oldUrl;
let prompt=d.generators[0].inputs.find(i=>i.name==='prompt'),old=prompt.link;prompt.link=null;assert.equal(run('coreDiagnostics(host).compatible'),false);d.generators[0].widgets.find(w=>w.name==='model').value='';assert.equal(run('coreDiagnostics(host).configurationIssue'),'');assert.match(run('buildCoreStatusReport(host)'),/missing\/incompatible Core/);prompt.link=old;
h=load('H3-Director-Portable-OBVPM-LlamaCpp.json');d=run('coreDiagnostics(host)');assert.equal(d.generators.length,2);assert.equal(d.compatible,true);assert.ok(d.generators.every(n=>n.type==='LlamaCppMtmd_Generate'));
console.log('PASS API core detection, actual bundled graph, seed order, empty model, fingerprint, wiring, local native core');
