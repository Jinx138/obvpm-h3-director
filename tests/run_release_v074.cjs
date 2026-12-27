// Current frontend acceptance suite. Older VM fixtures are retained but are not
// certified by this runner; see TEST_REPORT.md for the explicit limitations.
const {spawnSync}=require('node:child_process');
const path=require('node:path');
const fs=require('node:fs');
const scripts=['test_dev14_metadata.cjs','test_hunt_guard_frontend.cjs','test_rc24_request_builder_frontend.cjs','test_v063_fixed_sockets_frontend.cjs','test_aux_id_dev12b.cjs','test_dev15b_metadata.cjs','test_vanilla_rc1.cjs','test_openai_core.cjs','test_ollama_core_dev3.cjs','test_context_prepare_ui_dev1.cjs','test_director_ui_dev2.cjs','test_queue_reconciliation_v072.cjs','test_v073_project_history.cjs','test_v073_manual_approval.cjs','test_v074_transport_loader.cjs'];
for(const script of scripts){
  console.log('=== '+script);const r=spawnSync(process.execPath,[path.join(__dirname,script)],{stdio:'inherit'});
  if(r.status!==0)process.exit(1);
}
const root=path.join(__dirname,'..','web');
const modules=fs.readdirSync(root).filter(n=>n.endsWith('.js'));
for(const file of modules){const r=spawnSync(process.execPath,['--input-type=module','--check'],{input:fs.readFileSync(path.join(root,file)),stdio:['pipe','inherit','inherit']});if(r.status!==0)process.exit(1);}
console.log(`PASS ${scripts.length} current frontend scripts; ${modules.length} ES-module syntax checks`);
