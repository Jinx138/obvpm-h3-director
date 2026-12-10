const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
let ext;
const app={graph:{change(){},setDirtyCanvas(){}},registerExtension(e){ext=e}};
const env={app,console,api:{}};vm.createContext(env);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/request_builder_history.js'),'utf8').replace(/^import .* from .*;\s*$/gm,''),env);
class Builder { constructor(type){this.type=this.comfyClass=type;this.properties={};this.widgets=[{name:'direction',value:'First shot'}];this.onNodeCreated();} addWidget(type,name,value,callback,options){const w={type,name,value,callback,options};this.widgets.push(w);return w;} setDirtyCanvas(){} }
const type='H3DirectorContextRequestBuilderVanilla';ext.beforeRegisterNodeDef(Builder,{name:type});let b=new Builder(type);
assert.ok(b.__directorHistory);assert.ok(b.widgets.some(w=>w.name==='director_history_status'));assert.ok(!b.widgets.some(w=>w.name==='director_effective_duration'));
b.onExecuted({director_request_history:[JSON.stringify({direction:'First shot',reference_roles:''})],director_effective_duration:['5.2 s']});
assert.equal(b.properties.director_request_history_v1.length,1);assert.ok(!b.widgets.some(w=>w.name==='director_effective_duration'));
let info={properties:{}};b.onSerialize(info);assert.equal(info.properties.director_request_history_v1[0].direction,'First shot');
console.log('PASS compact Vanilla builder: attach direction-only history, record, serialize, no redundant duration status');
