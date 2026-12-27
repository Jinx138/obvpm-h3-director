// Exercise actual released portable graphs with mock LiteGraph/DOM adapters.
// This is not a browser rendering or a live inference test.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
class Element{constructor(tag){this.tagName=tag;this.children=[];this.style={setProperty(k,v){this[k]=v;}};this.disabled=false;this.textContent='';}append(...xs){this.children.push(...xs);}addEventListener(){} }
const document={createElement:t=>new Element(t),body:new Element('body')};
let ext,queued=0;const app={graph:{_nodes:[]},registerExtension(e){ext=e;},queuePrompt(){queued++;throw Error('Unexpected generation');}};
const env={app,api:{},console:{info(){},warn(){},log(){}},document,requestAnimationFrame:f=>f(),window:{confirm:()=>false,alert(){}}};vm.createContext(env);
const source=n=>fs.readFileSync(path.join(root,'web',n),'utf8').replace(/^import .* from .*;\s*$/gm,'').replace(/^export const /gm,'const ');
vm.runInContext('var directorUI=(()=>{'+source('director_ui.js')+';return directorUI;})()',env);
vm.runInContext(source('director_state.js').replaceAll('import.meta.url', '"http://localhost/extensions/h3-obvpm-director/director_state.js"'),env);
const run=s=>vm.runInContext(s,env);
function mock(n,g){n.graph=g;n.widgets=Object.entries(n.widgets_values_named||{}).map(([name,value])=>({name,value,options:{}}));n.size=n.size||[400,300];n.addWidget=function(type,name,value,callback,options){const w={type,name,value,callback,options};this.widgets.push(w);return w;};n.addDOMWidget=function(name,type,element,options){const w={name,type,element,options};this.widgets.push(w);return w;};n.setDirtyCanvas=()=>{};n.onResize=()=>{};return n;}
function graph(doc){const g={_nodes:doc.nodes,links:{},change(){},setDirtyCanvas(){}};for(const l of doc.links)g.links[Array.isArray(l)?l[0]:l.id]=l;g.getNodeById=id=>g._nodes.find(n=>String(n.id)===String(id));for(const n of g._nodes)mock(n,g);return g;}
function load(name){const w=JSON.parse(fs.readFileSync(path.join(root,'examples',name),'utf8'));app.graph=graph(w);const d=w.definitions.subgraphs[0],host=app.graph._nodes.find(n=>n.type===d.id);host.subgraph=graph(d);host.subgraph.inputs=d.inputs;host.subgraph.outputs=d.outputs;env.host=host;return host;}
const widget=(n,name)=>n.widgets.find(w=>w.name===name);
const click=e=>e.onclick({stopPropagation(){}});
for(const backend of ['Ollama','LlamaCpp','OpenAI']){
 const host=load('H3-Director-Portable-OBVPM-'+backend+'.json');const diag=run('coreDiagnostics(host)'),{snapshot,editor}=diag;assert.ok(snapshot&&editor,backend);
 const other=mock({id:99999,type:'H3DirectorShotState',widgets_values_named:{materialized:true,shot_h3_prompt:'other'}},app.graph);app.graph._nodes.push(other);
 env.snapshot=snapshot;env.editor=editor;env.other=other;
 widget(snapshot,'materialized').value=true;widget(editor,'materialized').value=true;widget(editor,'shot_h3_prompt').value='captured prompt';widget(snapshot,'snapshot_raw_analysis').value='{}';widget(snapshot,'snapshot_director_context').value='{}';
 const before=widget(editor,'shot_h3_prompt').value;run('syncDirectorCore()');
 const actions=widget(host,'director_core_actions'),reset=widget(host,'director_core_reset');assert.ok(actions&&reset,backend);assert.deepEqual(actions.element.children.map(b=>b.textContent),['direction','status']);assert.deepEqual(reset.element.children.map(b=>b.textContent),['reset director context']);assert.equal(reset.element.children[0].style.background,'#602928');assert.equal(reset.element.style.justifyContent,'flex-end');assert.equal(reset.serialize,false);assert.equal(actions.serialize,false);assert.equal(widget(host,'Reset Director Context').hidden,true);
 const freeze=host.__directorCoreControls.freeze;assert.equal(freeze.value,true);const beforeCount=host.widgets.length;run('syncDirectorCore()');assert.equal(host.widgets.length,beforeCount);
 freeze.callback(false);assert.equal(widget(snapshot,'materialized').value,false);assert.equal(widget(editor,'materialized').value,false);assert.equal(widget(other,'materialized').value,true);assert.equal(widget(editor,'shot_h3_prompt').value,before);assert.equal(widget(snapshot,'snapshot_raw_analysis').value,'{}');assert.equal(queued,0);
 // Turning ON does not freeze the Shot Editor.
 freeze.callback(true);assert.equal(widget(snapshot,'materialized').value,true);assert.equal(widget(editor,'materialized').value,false);
 // Shot Editor independently freezes/unfreezes; reverse direction is absent.
 run('setMaterialized(editor,true);setMaterialized(editor,false)');assert.equal(widget(snapshot,'materialized').value,true);
 // Programmatic snapshot changes/readout refresh must not cascade.
 run('setMaterialized(editor,true);setMaterialized(snapshot,false);syncDirectorCore()');assert.equal(widget(editor,'materialized').value,true);assert.equal(freeze.value,false);
 // Redundant OFF is not a new ON→OFF transition.
 freeze.callback(false);assert.equal(widget(editor,'materialized').value,true);
 // The map is sourced from the actual connected Shot, not a random other editor.
 const prepare=app.graph._nodes.find(n=>['H3DirectorContextPrepareBundle','H3DirectorContextPrepare'].includes(n.type));assert.ok(prepare);ext.nodeCreated(prepare);assert.deepEqual(Array.from(prepare.__directorSavedShotSources(),n=>n.id),[editor.id]);
 // No serialization of compact controls, width-aware layout does not accumulate heights.
 for(const row of [actions,reset]){const h=row.options.getHeight();assert.equal(row.options.getHeight(),h);assert.equal(row.options.serialize,false);}
 console.log('PASS '+backend+': compact Core, actual connected gate coupling, no queue/prompt reset, saved map lookup');
}
// Exercise the real Shot creation hooks and action callbacks.
class Shot {constructor(){mock(this,app.graph);this.type='H3DirectorShotState';this.id=10001;this.widgets=[{name:'materialized',value:false,options:{}},{name:'shot_h3_prompt',value:'',options:{}}];this.onNodeCreated();}}
(async()=>{await ext.beforeRegisterNodeDef(Shot,{name:'H3DirectorShotState'});app.graph={_nodes:[],setDirtyCanvas(){},change(){},getNodeById(id){return this._nodes.find(n=>n.id===id);}};
 const shot=new Shot();app.graph._nodes.push(shot);env.editor=shot;const row=widget(shot,'director_shot_actions');assert.ok(row);assert.deepEqual(row.element.children.map(b=>b.textContent),['DIRECT','APPLY']);const [direct,apply]=row.element.children;assert.equal(direct.style.background,'#21593a');assert.equal(apply.disabled,true);assert.equal(widget(shot,'▶ DIRECT').hidden,true);assert.equal(widget(shot,'Apply approved prompt to Recipe').hidden,true);assert.ok(!widget(shot,'Reset Director Context (clear saved state)'));
 // A prompt alone cannot bypass the existing approval prerequisites.
 widget(shot,'shot_h3_prompt').value='test prompt';run('syncApplyButton(editor)');assert.equal(apply.disabled,true);widget(shot,'materialized').value=true;run('syncApplyButton(editor)');assert.equal(apply.disabled,true);
 const recipe=mock({id:10002,type:'H3DirectorRecipePrompt',widgets_values_named:{prompt_text:''}},app.graph);app.graph._nodes.push(recipe);run('syncApplyButton(editor)');assert.equal(apply.disabled,false);assert.equal(apply.style.background,'#2e7d4f');click(apply);assert.equal(widget(recipe,'prompt_text').value,'test prompt');
 widget(shot,'shot_h3_prompt').value=' ';run('syncApplyButton(editor)');assert.equal(apply.disabled,true);click(apply);assert.equal(widget(recipe,'prompt_text').value,'test prompt');assert.equal(queued,0);
 // In frontend 1.59.x canvas layout, computeSize()[1]+4 is fixed;
 // only growable widgets participate in spare-height allocation. Verify
 // the toolbar stays fixed through height changes and only wraps on width.
 const h=row.options.getHeight();assert.equal(row.computeSize()[1]+4,h);
 assert.equal(row.computeLayoutSize().minHeight,h);assert.equal(row.computeLayoutSize().maxHeight,h);
 assert.equal(row.element.style.flex,'0 0 '+h+'px');
 const width=shot.size[0];for(const height of [300,600,1200,400]){shot.size=[width,height];assert.equal(row.computeSize()[1]+4,h);assert.equal(row.computeLayoutSize().maxHeight,h);}
 // Node width handling and fallback, without a real DOM layout engine.
 shot.size=[90,300];assert.ok(row.options.getHeight()>=50);assert.equal(row.computeSize()[1]+4,row.options.getHeight());assert.equal(row.computeLayoutSize().maxHeight,row.options.getHeight());shot.size=[width,900];assert.equal(row.computeSize()[1]+4,h);const fallback=mock({id:10003,widgets_values_named:{}},app.graph);delete fallback.addDOMWidget;env.fallback=fallback;assert.equal(run('compactActions(fallback,"foo",[])'),null);
 console.log('PASS Shot DIRECT/APPLY layout, active/disabled action guards, approval handoff, narrow-row and fallback');
})().catch(e=>{console.error(e);process.exitCode=1;});
