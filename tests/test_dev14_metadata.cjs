const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
let ext;const app={registerExtension(e){ext=e;}};
const ctx={app};vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/director_version_metadata.js'),'utf8').replace(/^import .*\n/,''),ctx);
const recipe={type:'H3DirectorRecipePrompt',properties:{ver:'0.6.4.dev11'},widgets_values:['unchanged']};
const status={comfyClass:'H3DirectorStatus',properties:{ver:'0.6.4.dev12'}};
const foreign={type:'SomeOtherNode',properties:{ver:'0.6.4.dev12'}};
const valid={type:'H3DirectorShotState',properties:{ver:'0.6.4-dev.14'}};
const wrongPack={type:'H3DirectorShotState',properties:{cnr_id:'other-pack',ver:'0.6.4.dev12'}};
const created={type:'H3DirectorFlavour',properties:{ver:'0.6.4.dev14'}};
app.graph={_nodes:[recipe,{subgraph:{_nodes:[status,foreign,valid,wrongPack]}}]};
ext.afterConfigureGraph();ext.nodeCreated(created);ext.loadedGraphNode(recipe);
assert.equal(recipe.properties.ver,'0.6.4-dev.11');assert.deepEqual(recipe.widgets_values,['unchanged']);
assert.equal(status.properties.ver,'0.6.4-dev.12');assert.equal(created.properties.ver,'0.6.4-dev.14');
assert.equal(foreign.properties.ver,'0.6.4.dev12');assert.equal(wrongPack.properties.ver,'0.6.4.dev12');assert.equal(valid.properties.ver,'0.6.4-dev.14');
console.log('PASS: narrow version migration, nested Core, existing state untouched');

// All current Director node classes must serialize valid SemVer metadata.
const currentTypes=['H3DirectorStatus','H3DirectorFlavour','H3DirectorRequestBuilder','H3DirectorContextRequestBuilder','H3DirectorContextRequestBuilderVanilla','H3DirectorContextRequestBuilderBundle','H3DirectorVRAMHandoff','H3DirectorAnalysisSnapshot','H3DirectorContextReset','H3DirectorAnalysisCompose','H3DirectorResponseValidator','H3DirectorShotState','H3DirectorRecipePrompt','H3DirectorOpenAIGenerate','H3DirectorRefModContext','H3DirectorCharacterContext','H3DirectorContextPrepare','H3DirectorContextPrepareBundle'];
for(const type of currentTypes){
 for(const version of ['0.7.1.dev1','0.7.1.dev2']){
  const n={type,properties:{cnr_id:'h3-obvpm-director',ver:version},widgets_values:['keep'],inputs:[{link:42}]};
  ext.nodeCreated(n);assert.equal(n.properties.ver,version.replace('.dev','-dev.'));assert.deepEqual(n.widgets_values,['keep']);assert.equal(n.inputs[0].link,42);
 }
 const stable={type,properties:{ver:'0.7.0'}};ext.loadedGraphNode(stable);assert.equal(stable.properties.ver,'0.7.0');
 const other={type,properties:{cnr_id:'other-pack',ver:'0.7.1.dev2'}};ext.loadedGraphNode(other);assert.equal(other.properties.ver,'0.7.1.dev2');
}
const foreignDev={type:'OtherNode',properties:{ver:'0.7.1.dev2'}};ext.nodeCreated(foreignDev);assert.equal(foreignDev.properties.ver,'0.7.1.dev2');
const nested={type:'H3DirectorOpenAIGenerate',properties:{ver:'0.7.1.dev2'}};app.graph={_nodes:[{subgraph:{_nodes:[nested]}}]};ext.afterConfigureGraph();assert.equal(nested.properties.ver,'0.7.1-dev.2');
console.log('PASS: all 18 current Director types, dev1/dev2 metadata, nested graph, foreign and stable versions untouched');
