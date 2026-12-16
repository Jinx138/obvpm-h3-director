const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
let ext;
const env={app:{registerExtension(e){ext=e;}},console};vm.createContext(env);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/context_prepare.js'),'utf8').replace(/^import .*?;\n/gm,''),env);
for(const type of ['H3DirectorContextPrepare','H3DirectorContextPrepareBundle']){
 let calls=0;
 const n={type,properties:{aux_id:null,other:'keep',nested:{aux_id:null}},inputs:[],onSerialize(data){calls++;data.properties.aux_id=null;data.properties.fromPriorHook=true;},onConfigure(info){this.properties={...info.properties};}};
 ext.nodeCreated(n);assert.equal(Object.hasOwn(n.properties,'aux_id'),false);
 const hook=n.onSerialize;ext.loadedGraphNode(n);assert.equal(n.onSerialize,hook);
 n.onConfigure({properties:{aux_id:null,other:'keep',nested:{aux_id:null}}});assert.equal(Object.hasOwn(n.properties,'aux_id'),false);
 n.properties.aux_id=null; // manager may reinsert null after creation or load
 const data={properties:JSON.parse(JSON.stringify(n.properties)),widgets_values:['{}',true],inputs:[{link:42}]};
 n.onSerialize(data);assert.equal(calls,1);assert.equal(Object.hasOwn(data.properties,'aux_id'),false);assert.equal(Object.hasOwn(n.properties,'aux_id'),false);assert.equal(data.properties.other,'keep');assert.equal(data.properties.nested.aux_id,null);assert.equal(data.properties.fromPriorHook,true);assert.deepEqual(data.widgets_values,['{}',true]);assert.deepEqual(data.inputs,[{link:42}]);
 const good={type,properties:{aux_id:'owner/repo',cnr_id:'director'},inputs:[]};ext.nodeCreated(good);const copy={properties:{...good.properties}};good.onSerialize(copy);assert.equal(copy.properties.aux_id,'owner/repo');assert.equal(copy.properties.cnr_id,'director');good.onConfigure({properties:{aux_id:'owner/repo'}});assert.equal(good.properties.aux_id,'owner/repo');
 const absent={type,properties:{other:'keep'},inputs:[]};ext.nodeCreated(absent);const absentData={properties:{...absent.properties}};absent.onSerialize(absentData);assert.equal(Object.hasOwn(absentData.properties,'aux_id'),false);
}
const unrelated={type:'OtherNode',properties:{aux_id:null}};ext.nodeCreated(unrelated);assert.equal(unrelated.properties.aux_id,null);assert.equal(unrelated.onSerialize,undefined);
console.log('PASS: both Prepare variants, load/serialize, late null injection, hook chaining, valid metadata and unrelated node preservation');
