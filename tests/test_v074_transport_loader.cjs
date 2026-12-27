// Exercise the real transport loader with injected module imports and resource URLs.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const src=fs.readFileSync(__dirname+'/../web/director_state.js','utf8');
const body=src.slice(src.indexOf('async function directorTimelineRawQueue()'),src.indexOf('const AUTO_APPROVE_KEY'))
    .replaceAll('import.meta.url','"https://example.test/comfy/extensions/h3-obvpm-director/director_state.js"')
    .replace('await import(candidates[0]??standard)','await loadModule(candidates[0]??standard)');
function fixture(resources=[],module={tlQueuePromptRaw:()=>{}},change=false,fail=false){
    const api={queuePrompt(){}},app={queuePrompt(){}},urls=[];
    const ctx=vm.createContext({app,api,URL,console:{warn(){}},performance:{getEntriesByType:()=>resources.map(name=>({name}))},
        async loadModule(url){urls.push(url);if(change)app.queuePrompt=()=>{};if(fail)throw Error('missing');return module;}});
    vm.runInContext(body+'\nglobalThis.loadRaw=directorTimelineRawQueue;',ctx);
    return {load:ctx.loadRaw,urls,module};
}
(async()=>{
    let f=fixture();assert.equal(await f.load(),f.module.tlQueuePromptRaw);assert.deepEqual(f.urls,['https://example.test/comfy/extensions/comfyui-obvpm-timeline/h3_tl_queue.js']);
    f=fixture(['https://example.test/comfy/extensions/renamed-timeline/h3_tl_queue.js?v=1']);assert.equal(await f.load(),f.module.tlQueuePromptRaw);assert.equal(f.urls[0],'https://example.test/comfy/extensions/renamed-timeline/h3_tl_queue.js?v=1');
    f=fixture([],{});assert.equal(await f.load(),null);
    f=fixture([],{},false,true);assert.equal(await f.load(),null);
    f=fixture([],{},true);await assert.rejects(f.load(),/not already loaded/);
    f=fixture(['https://example.test/comfy/extensions/a/h3_tl_queue.js','https://example.test/comfy/extensions/b/h3_tl_queue.js']);await assert.rejects(f.load(),/Multiple Timeline/);assert.equal(f.urls.length,0);
    f=fixture(['https://other.test/comfy/extensions/evil/h3_tl_queue.js']);assert.equal(await f.load(),f.module.tlQueuePromptRaw);assert.equal(f.urls[0],'https://example.test/comfy/extensions/comfyui-obvpm-timeline/h3_tl_queue.js');
    console.log('PASS v0.7.4 transport loader: standard and renamed extension, legacy fallback, wrapper mutation, ambiguous and foreign URLs');
})().catch(e=>{console.error(e);process.exitCode=1});
