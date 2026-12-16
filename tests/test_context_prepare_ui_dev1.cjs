// dev2 supersedes the dev1 per-source preview test installed by the first patch.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tagName=tag;this.children=[];this.parent=null;this.dataset={};this.style={setProperty(k,v){this[k]=v}};this.textContent='';this.value='';this.disabled=false;}
 append(...xs){for(const x of xs){this.children.push(x);x.parent=this;}}
 replaceChildren(...xs){for(const c of this.children)c.parent=null;this.children=[];this.append(...xs);}
 get lastElementChild(){return this.children.at(-1)}
 get options(){return this.children.filter(x=>x.tagName==='option')}
 get isConnected(){return this===document.body||!!this.parent?.isConnected}
 remove(){if(this.parent){this.parent.children.splice(this.parent.children.indexOf(this),1);this.parent=null;}}
}
const document={createElement:t=>new Element(t),body:new Element('body'),addEventListener(){},removeEventListener(){}};
let extension;const app={registerExtension(e){extension=e},graph:{setDirtyCanvas(){}}};let copied='';const env={app,document,console,navigator:{clipboard:{writeText(t){copied=t;}}},window:{confirm:()=>true}};vm.createContext(env);
const source=n=>fs.readFileSync(path.join(__dirname,'../web',n),'utf8').replace(/^import .*?;\n/gm,'').replace(/^export const /gm,'const ');
vm.runInContext('var directorUI = (()=>{'+source('director_ui.js')+';return directorUI;})()',env);vm.runInContext(source('context_prepare.js'),env);
const walk=e=>[e,...e.children.flatMap(walk)];const find=(e,p)=>walk(e).find(p);const click=e=>{assert.ok(e,'button exists');e.onclick({stopPropagation(){}});};
function mockNode(type,dom=true){const node={type,inputs:[],properties:{},widgets:[{name:'use_refmods',value:true},{name:'editor_state',value:JSON.stringify({_picture_schema:2,_picture_items:{},picture_character_1:{name:'Alice'}}),options:{serialize:true},element:{style:{}},inputEl:{style:{}}}],size:[400,300],addWidget(kind,name,value,callback,options){const w={kind,name,value,callback,options};this.widgets.push(w);return w;},computeSize(){return [400,300]},setSize(s){this.size=s},setDirtyCanvas(){},graph:{change(){}}};if(dom)node.addDOMWidget=function(name,kind,element,options){const w={name,element,options};this.widgets.push(w);if(name==='director_context_mini_map')this.panel=element;return w;};extension.nodeCreated(node);return node;}
const picture=(id,slot,c)=>({reference_key:id,input_slot:slot,picture:slot,character_slot:c,target:c?'C'+c:'scenery',label:c?'Alice':'Room',role:c?'character':'environment',purpose:c?'identity anchor':'environment',retention:'auto',preview:'data:image/jpeg;base64,AA',editor_options:{target:c?'C'+c:'scenery',purpose:c?'identity anchor':'environment',retention:'auto',label:''}});
const ref=(slot,name='Bob')=>({reference_id:'rm_bob',assigned_slot:slot,character_slot:String(slot),name,original_name:'Bob',role:'character',default_role:'character',director_description:'Person',visual_active:true,previews:[{index:0,src:'data:image/jpeg;base64,BB'},{index:1,src:'data:image/jpeg;base64,CC'}],fingerprints:{visual:'fp'},retention:'auto'});
const char=(id,name,rm)=>({character_id:id,name,refmod_visual:rm,pictures:[],name_is_placeholder:false});
function execute(node,slot,name,rows=[picture('a',1,1),picture('b',2,1),picture('room',3,null)]){const data={status:'READY',reference_source:'OBVPM Bundle',references:[ref(slot,name),{reference_id:'rm_other',name:'Other',role:'object',visual_active:true,assigned_slot:null,previews:[]},{reference_id:'picture_character_1',picture_only:true,name:'Alice',character_slot:'1'}],reference_map:rows,characters:[char('C1',slot===1?name:'Alice',slot===1),...(slot===2?[char('C2',name,true)]:[])]};data.enabled=true;for(const c of data.characters)c.pictures=rows.filter(r=>'C'+r.character_slot===c.character_id).map(r=>({picture:r.picture}));node.onExecuted({context_prepare_ui:[JSON.stringify(data)]});return data;}
const entities=n=>walk(n.panel).filter(e=>e.tagName==='button'&&e.dataset.entity);
const option=(s,v)=>s.options.find(o=>o.value===v).textContent;
for(const type of ['H3DirectorContextPrepareBundle','H3DirectorContextPrepare']){
 const n=mockNode(type),state=n.widgets.find(w=>w.name==='editor_state');const initial=state.value;assert.equal(state.hidden,true);assert.equal(state.options.serialize,true);assert.equal(state.value,initial);assert.equal(state.element.style.display,'none');assert.equal(state.options.getMinHeight(),0);assert.equal(n.widgets.some(w=>w.name==='Edit Pictures'||w.name==='Edit RefMods'),false);
 const data=execute(n,2,'Bob');assert.deepEqual(entities(n).map(e=>e.dataset.entity),['C1','C2','unassigned:R:rm_other','scenery']);assert.equal(entities(n).length,4);assert.ok(find(entities(n)[0],e=>e.textContent==='2 Pictures'));assert.ok(find(entities(n)[1],e=>e.textContent==='1 RefMod'));assert.ok(find(entities(n).at(-1),e=>e.textContent==='1 Picture'));assert.ok(!find(n.panel,e=>/0 (?:RefMod|Picture)/.test(e.textContent))); assert.ok(find(entities(n)[1],e=>e.src==='data:image/jpeg;base64,BB'));assert.ok(find(entities(n)[2],e=>e.textContent==='No preview'));
 click(entities(n)[0]);const pictureModal=document.body.children.at(-1);const targetSelect=()=>find(pictureModal,e=>e.tagName==='select'&&e.options.some(o=>o.value==='C1')&&e.options.some(o=>o.value==='scenery'));assert.equal(option(targetSelect(),'C1'),'Character 1 — Alice');assert.equal(option(targetSelect(),'C2'),'Character 2 — Bob');
 const nameField=find(pictureModal,e=>e.tagName==='input'&&e.value==='Alice');assert.ok(nameField);nameField.value='Alice renamed';nameField.oninput();assert.equal(option(targetSelect(),'C1'),'Character 1 — Alice renamed');
 // Change actual picture assignment and verify it survives an inactive capture.
 targetSelect().value='C2';targetSelect().onchange();assert.equal(JSON.parse(state.value)._picture_items.a.target,'C2');
 execute(n,1,'Bob');assert.deepEqual(entities(n).map(e=>e.dataset.entity),['C1','unassigned:R:rm_other','scenery']);const hybrid=entities(n)[0];assert.ok(find(hybrid,e=>e.src==='data:image/jpeg;base64,BB'));assert.ok(find(hybrid,e=>e.src==='data:image/jpeg;base64,AA'));assert.ok(find(hybrid,e=>e.textContent==='+1'));assert.ok(find(hybrid,e=>e.textContent==='1 RefMod · 2 Pictures'));assert.ok(find(hybrid,e=>e.textContent==='RefMod'));assert.ok(find(hybrid,e=>e.textContent==='Picture'));assert.equal(option(targetSelect(),'C1'),'Character 1 — Bob');
 execute(n,1,'Bob',[picture('b',1,1),picture('room',2,null)]);assert.equal(JSON.parse(state.value)._picture_items.a.target,'C2');assert.equal(JSON.parse(state.value).picture_character_1.name,'Alice renamed');
 execute(n,1,'Bob',[picture('b',1,1),picture('a',2,2),picture('room',3,null)]);assert.equal(JSON.parse(state.value)._picture_items.a.target,'C2');assert.ok(entities(n).find(e=>e.dataset.entity==='C2'));
 // A RefMod inside the combined entity is accessible in the same modal.
 click(entities(n)[0]);const entityModal=document.body.children.at(-1);const rmTile=find(entityModal,e=>e.tagName==='button'&&e.title?.startsWith('RefMod · Bob'));click(rmTile);const pick=()=>find(entityModal,e=>e.tagName==='select'&&e.options.some(o=>o.value==='rm_bob'));assert.equal(pick().value,'rm_bob');execute(n,2,'Bob updated');assert.match(option(pick(),'rm_bob'),/Bob updated.*Character 2/);assert.equal(pick().value,'rm_bob');
 // Both reference maps on Prepare; saved map uses captured data, not current preview.
 const view=n.widgets.find(w=>w.name==='View Reference Map');view.callback();const map=document.body.children.at(-1);assert.ok(find(map,e=>e.textContent==='Character 2 · Bob updated'));assert.ok(find(map,e=>e.textContent==='Character 1 · Alice'));assert.ok(find(map,e=>e.textContent==='Other'));
 n.__directorSavedShotSources=()=>[{id:9,widgets:[{name:'shot_analysis',value:JSON.stringify({director_reference_map:[picture('saved',7,1)],director_reference_characters:[char('C1','Saved person',true)]})}]}];
 n.widgets.find(w=>w.name==='View Saved Reference Map').callback();const saved=document.body.children.at(-1);assert.ok(find(saved,e=>e.textContent==='Character 1 · Saved person'));assert.ok(!find(saved,e=>e.src==='data:image/jpeg;base64,BB'));
 const mapText=env.mapText(data.reference_map,data.references);assert.match(mapText,/picture_1 -> <Picture 1>/);assert.match(mapText,/RefMod -> Bob/);assert.doesNotMatch(mapText,/picture_character_1/);
 // Turn OFF while the current map and entity editor are open: stale RefMods vanish immediately.
 const toggle=n.widgets.find(w=>w.name==='use_refmods');const persisted=state.value;
 toggle.value=false;toggle.callback(false);
 assert.ok(!find(n.panel,e=>e.src==='data:image/jpeg;base64,BB'));
 assert.ok(!find(map,e=>e.src==='data:image/jpeg;base64,BB'));
 assert.ok(!find(map,e=>e.textContent.startsWith('RefMod ·')));
 find(map,e=>e.textContent==='Copy Reference Map').onclick();assert.doesNotMatch(copied,/RefMod ->/);assert.match(copied,/picture_1/);
 assert.equal(state.value,persisted);assert.ok(find(saved,e=>e.textContent==='Character 1 · Saved person'));
 // Backend disabled capture (even a legacy payload leaking raw RefMods is filtered by the UI).
 const off={...data,enabled:false,characters:[{...char('C1','Alice',false),pictures:[{picture:1},{picture:2}]}]};
 n.onExecuted({context_prepare_ui:[JSON.stringify(off)]});assert.deepEqual(entities(n).map(e=>e.dataset.entity),['C1','scenery']);
 assert.ok(!find(n.panel,e=>e.src==='data:image/jpeg;base64,BB'));assert.equal(state.value,persisted);
 toggle.value=true;toggle.callback(true);assert.ok(!find(n.panel,e=>e.src==='data:image/jpeg;base64,BB'));
 execute(n,2,'Bob');assert.ok(find(n.panel,e=>e.src==='data:image/jpeg;base64,BB'));assert.equal(state.value,persisted);
 // RefMod-only disabled context renders no entity card or copied RefMod entry.
 toggle.value=false;toggle.callback(false);n.onExecuted({context_prepare_ui:[JSON.stringify({...off,reference_map:[],characters:[]})]});assert.equal(entities(n).length,0);
 find(map,e=>e.textContent==='Copy Reference Map').onclick();assert.equal(copied,'');
 document.body.replaceChildren();n.onConfigure({});assert.equal(state.hidden,true);
 const legacy=mockNode(type,false);assert.ok(legacy.widgets.find(w=>w.name==='Edit Pictures'));assert.ok(legacy.widgets.find(w=>w.name==='Edit RefMods'));
 const shot=mockNode('H3DirectorShotState');assert.ok(!shot.widgets.find(w=>w.name==='View Saved Reference Map'));
}
console.log('PASS both Prepare variants: grouped entities, split thumbnails, ordering, scoped editing, rename/re-execute, reference reassignment, inactive state, saved/current maps, native fallback');
