/* Exercise the actual Bundle history module with simulated local HTTP and project switches. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
let ext, rejectNext=false, pending=[], hold=false;
const A='a'.repeat(32),B='b'.repeat(32),pair=d=>({direction:d,reference_roles:''});
const docs=new Map([[A,{revision:1,entries:[pair('A1'),pair('A2')]}],[B,{revision:1,entries:[pair('B1')]}]]);
const timeline={type:'H3Timeline (obvpm)',widgets:[{name:'sequence',value:''}]};
const graph={_nodes:[timeline],change(){},setDirtyCanvas(){}};
const app={graph,registerExtension(e){ext=e}};
const api={async fetchApi(url,opts){assert.equal(url,'/obvpm/director/project_history');const p=JSON.parse(opts.body);const make=()=>{const d=docs.get(p.project.id);if(rejectNext){rejectNext=false;return {ok:false,status:409,json:async()=>({error:'conflict'})}}if(p.operation==='replace'){assert.equal(p.revision,d.revision);d.entries=p.entries;d.revision++;}return {ok:true,json:async()=>JSON.parse(JSON.stringify({project_id:p.project.id,...d}))}};if(hold)return new Promise(resolve=>pending.push(()=>resolve(make())));return make();}};
const ctx=vm.createContext({app,api,console:{info(){},warn(){}},window:{confirm:()=>true}});
vm.runInContext(fs.readFileSync(__dirname+'/../web/request_builder_history.js','utf8').replace(/^import .* from .*;\s*$/gm,'')+'\nglobalThis.h={reconcileScope,readEntries,previous,next,save,removeSelected,mergeHistory};',ctx);
const h=ctx.h;
class Builder {constructor(){this.type=this.comfyClass='H3DirectorContextRequestBuilderBundle';this.properties={director_request_history_v1:[pair('Legacy archive')]};this.widgets=[{name:'direction',value:'Current clip'}];this.onNodeCreated();}addWidget(type,name,value,callback,options){const w={type,name,value,callback,options};this.widgets.push(w);return w;}setDirtyCanvas(){}}
ext.beforeRegisterNodeDef(Builder,{name:'H3DirectorContextRequestBuilderBundle'});
function switchTo(id){timeline.widgets[0].value=JSON.stringify({project:{id,folder:id===A?'Alpha':'Beta'}})}
function direction(b){return b.widgets.find(w=>w.name==='direction')}
const flush=async()=>{for(let i=0;i<20;i++)await Promise.resolve()};
const entries=b=>JSON.parse(JSON.stringify(h.readEntries(b))).map(x=>x.direction);
async function test(){
 switchTo(A);const b=new Builder();graph._nodes.push(b);await flush();assert.deepEqual(entries(b),['A1','A2']);assert.equal(direction(b).value,'Current clip');
 h.previous(b);assert.equal(direction(b).value,'A2');h.previous(b);assert.equal(direction(b).value,'A1');h.next(b);h.next(b);assert.equal(direction(b).value,'Current clip');
 switchTo(B);h.reconcileScope(b);assert.deepEqual(entries(b),[]);await flush();assert.deepEqual(entries(b),['B1']);assert.equal(direction(b).value,'Current clip');
 direction(b).value='B2';h.save(b);await flush();assert.deepEqual(entries(b),['B1','B2']);assert.equal(docs.get(A).entries.length,2);
 h.removeSelected(b);await flush();assert.deepEqual(entries(b),['B1']);
 // Late result from project A must never be written into current B.
 b.onExecuted({director_request_history:[JSON.stringify(pair('late A'))],director_project_history:[JSON.stringify({project_id:A,stored:true})]});await flush();assert.deepEqual(entries(b),['B1']);
 b.onExecuted({director_request_history:[JSON.stringify(pair('unknown'))],director_project_history:[JSON.stringify({project_id:null,stored:false})]});assert.deepEqual(entries(b),['B1']);
 // A delayed read of A cannot repopulate B, even if it completes later.
 hold=true;switchTo(A);h.reconcileScope(b);switchTo(B);h.reconcileScope(b);assert.equal(pending.length,2);pending[1]();await flush();pending[0]();await flush();pending=[];hold=false;assert.deepEqual(entries(b),['B1']);
 // Conflict: no optimistic mutation and no automatic overwriting newer history.
 direction(b).value='Conflict';rejectNext=true;h.save(b);await flush();assert.deepEqual(entries(b),['B1']);assert.equal(direction(b).value,'Conflict');
 h.save(b);await flush();assert.deepEqual(entries(b),['B1']);h.save(b);await flush();assert.deepEqual(entries(b),['B1','Conflict']);
 // Workflow serialization retains the old archive, not current project entries.
 const info={};b.onSerialize(info);assert.deepEqual(JSON.parse(JSON.stringify(info.properties.director_request_history_v1)),[pair('Legacy archive')]);
 switchTo(A);h.reconcileScope(b);await flush();assert.deepEqual(entries(b),['A1','A2']);h.mergeHistory(b,[pair('Explicit import')]);await flush();assert.deepEqual(entries(b),['Explicit import','A1','A2']);
 console.log('PASS v0.7.3 project History: navigation, save/delete, project isolation, late result/read, conflict, legacy archive, explicit import');
}
test().catch(e=>{console.error(e);process.exitCode=1});
