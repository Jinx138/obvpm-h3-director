const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const dev=path.resolve(__dirname,'..'), director=process.argv[2]||dev;
function load(file){let extension;const env={app:{registerExtension(e){extension=e;}},api:{},console};vm.createContext(env);vm.runInContext(fs.readFileSync(file,'utf8').replace(/^import .* from .*;\s*$/gm,'').replaceAll('import.meta.url', '"http://localhost/extensions/h3-obvpm-director/director_state.js"'),env);return{env,extension};}
const state=load(path.join(director,'web/director_state.js'));
const prep=load(path.join(dev,'web/context_prepare.js'));
for(const [e,type,key,label] of [[state.extension,'H3DirectorContextRequestBuilderBundle','timeline_bundle','h3_timeline_outputs'],[prep.extension,'H3DirectorContextPrepareBundle','ref_images_bundle','h3_ref_images'],[prep.extension,'H3DirectorContextPrepare','ref_images_bundle','h3_ref_images']]){
  const unrelated={name:'mods',link:81,type:'H3_REF_MODS'},slot={name:key,link:82,type:'OBVPM_BUNDLE',localized_name:key};
  const n={type,inputs:[unrelated,slot],properties:{}};
  e.nodeCreated(n);assert.equal(slot.label,label);assert.equal(slot.localized_name,label);
  assert.equal(slot.name,key);assert.equal(slot.link,82);assert.equal(n.inputs[0],unrelated);assert.equal(n.inputs[1],slot);
  // Simulate restored slots from a pre-dev15b workflow.
  n.inputs[1]={...slot,label:key,localized_name:key};e.loadedGraphNode(n);assert.equal(n.inputs[1].label,label);assert.equal(n.inputs[1].localized_name,label);assert.equal(n.inputs[1].name,key);assert.equal(n.inputs[1].link,82);assert.equal(n.inputs[0],unrelated);
  const other={type:'OtherNode',inputs:[{name:key,link:82}]};e.nodeCreated(other);e.loadedGraphNode(other);assert.equal(other.inputs[0].label,undefined);
}
const cb=()=>{}, widget={name:'x',callback:cb,value:42,options:{serialize:false,foo:1}};
state.env.directorWidgetTip(widget,'tip');assert.equal(widget.tooltip,'tip');assert.equal(widget.options.tooltip,'tip');assert.equal(widget.callback,cb);assert.equal(widget.value,42);assert.equal(widget.options.serialize,false);assert.equal(widget.options.foo,1);
const wf=JSON.parse(fs.readFileSync(path.join(dev,'examples/H3-Director-Portable-OBVPM-LlamaCpp.json'),'utf8'));
for(const [type,key,label] of [['H3DirectorContextRequestBuilderBundle','timeline_bundle','h3_timeline_outputs'],['H3DirectorContextPrepareBundle','ref_images_bundle','h3_ref_images']]){const n=wf.nodes.find(n=>n.type===type),i=n.inputs.find(i=>i.name===key),idx=n.inputs.indexOf(i);assert.equal(i.label,label);assert.equal(i.localized_name,label);assert.ok(wf.links.some(l=>l[0]===i.link&&l[3]===n.id&&l[4]===idx));}
console.log('PASS: new and restored sockets, stable executable names/indices/links, unrelated nodes, widget metadata, portable workflow labels');
