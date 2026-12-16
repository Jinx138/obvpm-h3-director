const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const base=__dirname;
const patched=fs.readFileSync(process.env.DIRECTOR_STATE_JS || base+'/../web/director_state.js','utf8');
function fixture(source=patched){
 let now=0,timerId=0; const timers=new Map(), listeners=new Map();
 const editor={id:1,properties:{director_auto_approve_v1:false},widgets:[{name:'Status',value:''},{name:'materialized',value:false}]};
 const snapshot={id:2,widgets:[{name:'materialized',value:false}]};
 const recipe={id:3,type:'H3DirectorRecipePrompt',widgets:[{name:'prompt_text',value:'p'}]};
 const graph={_nodes:[editor,snapshot,recipe],getNodeById:id=>[editor,snapshot,recipe].find(n=>n.id===id)};
 const state={running:[],pending:[],history:{},httpError:false,historyError:false,queueCalls:0,submitted:0,nextIds:['a','b'],logs:[],idle:true};
 const api={
  addEventListener(type,cb){if(!listeners.has(type))listeners.set(type,new Set());listeners.get(type).add(cb)},
  removeEventListener(type,cb){listeners.get(type)?.delete(cb)},
  async fetchApi(path){state.queueCalls++;if(state.httpError||(state.historyError&&path.startsWith('/history/')))return {ok:false,status:503};
   const id=decodeURIComponent(path.split('/').pop());
   return {ok:true,json:async()=>path==='/queue'?{queue_running:state.running.map(id=>[1,id]),queue_pending:state.pending.map(id=>[2,id])}:state.history[id]?{[id]:state.history[id]}:{}};},
  async getQueue(){return {Running:state.idle?[]:[[1,'busy']],Pending:[]}},
  async queuePrompt(){const id=state.nextIds[state.submitted++];return {prompt_id:id}}
 };
 const app={graph,async queuePrompt(_n,_c,options){
  if(options?.queueNodeIds){await api.queuePrompt(0,{output:{1:{class_type:'H3DirectorShotState',inputs:{materialized:false}}}},{partialExecutionTargets:['1']});return true;}
  for(const _ of state.nextIds)await api.queuePrompt(0,{output:{1:{class_type:'H3DirectorShotState',inputs:{materialized:true}},3:{class_type:'H3DirectorRecipePrompt',inputs:{prompt_text:'p'}}}},{});
  return true;
 }};
 const ctx=vm.createContext({api,app,AbortController,console:{info:x=>state.logs.push(x),warn:x=>state.logs.push(x)},Date:{now:()=>now},setTimeout:(fn,delay)=>{const id=++timerId;timers.set(id,{fn,at:now+delay});return id},clearTimeout:id=>timers.delete(id),widgetOf:(n,name)=>n?.widgets?.find(w=>w.name===name),directorReachable:()=>[snapshot],isAnalysisSnapshotNode:()=>true,isRecipePromptNode:n=>n===recipe,snapshotComplete:()=>true,setMaterialized:(n,v)=>n.widgets.find(w=>w.name==='materialized').value=v,validationOutcome:()=>({state:'PASS'})});
 const body=source.slice(source.indexOf('const AUTO_APPROVE_KEY'),source.indexOf('// Persist the native Snapshot'));
 vm.runInContext(body+'\n globalThis.test={queueNativeHunt,runDirectorAndHunt,runTargetedDirector,oneRunStatus, getBusy:()=>directorOneRun};',ctx);
 const t=ctx.test,tx={editor,graph,recipe,mode:'obvpm'};
 function event(type,id,detail={}){for(const cb of [...(listeners.get(type)||[])])cb({type,detail:{prompt_id:id,...detail}})}
 async function flush(){for(let i=0;i<30;i++)await Promise.resolve()}
 async function advance(ms){now+=ms;const due=[...timers].filter(([,v])=>v.at<=now);for(const [id,v] of due){if(timers.delete(id))v.fn()}await flush()}
 return {editor,snapshot,recipe,state,api,t,tx,event,advance,flush,timers,listeners,setNow:v=>now=v};
}
const complete={status:{status_str:'success',completed:true,messages:[]}};
async function test(name,fn){await fn();console.log('PASS',name)}
(async()=>{
 await test('explicit busy feedback for active DIRECT transaction',async()=>{const f=fixture();f.editor.__directorQueuePending=true;assert.equal(await f.t.runDirectorAndHunt(f.editor),false);assert.match(f.editor.widgets[0].value,/DIRECT transaction already active/);assert.equal(f.state.submitted,0);});
 await test('two-job hunt: completed plus deleted pending; release after two valid observations',async()=>{const f=fixture();f.state.pending=['b'];await f.t.queueNativeHunt(f.tx,'p');f.event('execution_success','a');await f.advance(0);assert.ok(f.editor.__directorNativeRun);f.state.pending=[];await f.advance(3000);assert.ok(f.editor.__directorNativeRun);await f.advance(3000);assert.equal(f.editor.__directorNativeRun,undefined);assert.match(f.editor.widgets[0].value,/removed from Queue/);assert.equal(f.timers.size,0);assert.equal([...f.listeners.values()].reduce((s,x)=>s+x.size,0),0);});
 await test('fresh DIRECT after cancellation without refresh (manual mode)',async()=>{const f=fixture();await f.t.queueNativeHunt(f.tx,'p');f.event('execution_success','a');await f.advance(0);await f.advance(3000);assert.ok(!f.editor.__directorNativeRun);f.state.nextIds=['c'];f.state.submitted=0;const next=f.t.runDirectorAndHunt(f.editor);await f.flush();assert.equal(f.state.submitted,1);f.editor.widgets[1].value=true;f.snapshot.widgets[0].value=true;f.event('executed','c',{node:1,output:{director_shot_state:[JSON.stringify({materialized:true,shot_validation:'PASS'})]}});f.event('execution_success','c');assert.equal(await next,true);assert.match(f.editor.widgets[0].value,/Review/);assert.equal(f.t.getBusy(),null);});
 await test('running/pending jobs keep lock and repeated clicks cannot submit duplicates',async()=>{const f=fixture();f.state.running=['a'];f.state.pending=['b'];await f.t.queueNativeHunt(f.tx,'p');await f.advance(0);await f.advance(3000);assert.equal(await f.t.runDirectorAndHunt(f.editor),false);assert.match(f.editor.widgets[0].value,/checking Queue/);assert.equal(f.state.submitted,2);await f.flush();assert.ok(f.editor.__directorNativeRun);});
 await test('success recovered from exact History without WebSocket',async()=>{const f=fixture();await f.t.queueNativeHunt(f.tx,'p');f.state.history={a:complete,b:complete};await f.advance(0);assert.ok(!f.editor.__directorNativeRun);assert.match(f.editor.widgets[0].value,/completed/);});
 await test('HTTP queue errors cannot release lock or count as disappearance',async()=>{const f=fixture();await f.t.queueNativeHunt(f.tx,'p');await f.advance(0);f.state.httpError=true;await f.advance(3000);await f.advance(3000);assert.ok(f.editor.__directorNativeRun);f.state.httpError=false;await f.advance(3000);assert.ok(f.editor.__directorNativeRun);await f.advance(3000);assert.ok(!f.editor.__directorNativeRun);});
 await test('HTTP History errors cannot release lock',async()=>{const f=fixture();f.state.historyError=true;await f.t.queueNativeHunt(f.tx,'p');await f.advance(0);await f.advance(3000);await f.advance(3000);assert.ok(f.editor.__directorNativeRun);});
 await test('queue-to-history race: missing once then active again does not unlock',async()=>{const f=fixture();await f.t.queueNativeHunt(f.tx,'p');await f.advance(0);f.state.running=['a','b'];await f.advance(3000);assert.ok(f.editor.__directorNativeRun);f.state.running=[];f.state.history={a:complete,b:complete};await f.advance(3000);assert.ok(!f.editor.__directorNativeRun);assert.match(f.editor.widgets[0].value,/completed/);});
 await test('late start and duplicate events do not resurrect terminal job',async()=>{const f=fixture();await f.t.queueNativeHunt(f.tx,'p');f.event('execution_success','a');const status=f.editor.widgets[0].value;f.event('execution_start','a');assert.equal(f.editor.widgets[0].value,status);f.event('execution_error','a');f.event('execution_success','b');assert.match(f.editor.widgets[0].value,/completed/);assert.ok(!f.editor.__directorNativeRun);});
 await test('interrupt and history error are not classified as success',async()=>{const f=fixture();await f.t.queueNativeHunt(f.tx,'p');f.event('execution_interrupted','a');f.state.history.b={status:{status_str:'error',completed:false,messages:[]}};await f.advance(0);assert.ok(!f.editor.__directorNativeRun);assert.match(f.editor.widgets[0].value,/failed\/interrupted/);});
 await test('targeted job removed: fail closed, cleanup, no native generation',async()=>{const f=fixture();f.state.nextIds=['a'];const p=f.t.runDirectorAndHunt(f.editor);await f.flush();await f.advance(0);assert.ok(f.t.getBusy());await f.advance(3000);assert.equal(await p,false);assert.equal(f.state.submitted,1);assert.equal(f.t.getBusy(),null);assert.match(f.editor.widgets[0].value,/removed from Queue/);assert.equal(f.timers.size,0);});
 await test('targeted history success without fresh capture never triggers native generation',async()=>{const f=fixture();f.state.nextIds=['a'];const p=f.t.runDirectorAndHunt(f.editor);await f.flush();f.state.history.a=complete;await f.advance(0);assert.equal(await p,false);assert.match(f.editor.widgets[0].value,/No fresh Shot Editor capture/);assert.equal(f.state.submitted,1);});
 await test('terminal events racing ahead of submission response settle immediately',async()=>{const f=fixture();f.api.queuePrompt=async()=>{const id=f.state.nextIds[f.state.submitted++];f.event('execution_success',id);return {prompt_id:id}};await f.t.queueNativeHunt(f.tx,'p');assert.ok(!f.editor.__directorNativeRun);assert.equal(f.timers.size,0);});
 await test('partial native submission failure tracks accepted job until terminal',async()=>{const f=fixture();f.state.running=['a'];f.api.queuePrompt=async()=>{if(f.state.submitted++===0)return {prompt_id:'a'};throw Error('queue error')};await assert.rejects(f.t.queueNativeHunt(f.tx,'p'));assert.ok(f.editor.__directorNativeRun);await f.advance(0);assert.ok(f.editor.__directorNativeRun);f.event('execution_success','a');assert.ok(!f.editor.__directorNativeRun);assert.match(f.editor.widgets[0].value,/submission incomplete/);});
})().catch(e=>{console.error(e);process.exitCode=1});
