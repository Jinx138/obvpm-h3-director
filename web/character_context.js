import { app } from '../../scripts/app.js';
import { directorUI } from './director_ui.js';

const TYPE = 'H3DirectorCharacterContext';
const ROLES = ['character', 'voice', 'environment', 'object', 'motion', 'style', 'generic'];
const make = (tag, text, style) => {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if(tag==='button'&&typeof directorUI!=='undefined')directorUI.styleButton(el,/^Reset/.test(text||'')?'danger':'neutral',/^Reset/.test(text||''));
    if (style) Object.assign(el.style, style);
    return el;
};
function install(node) {
    if (node._directorRefmodPanel) return;
    const stateWidget = node.widgets?.find(w => w.name === 'editor_state');
    if (!stateWidget || !node.addWidget) return;
    const root = make('div', undefined, {
        display: 'flex', flexDirection: 'column', gap: '6px', padding: '7px',
        boxSizing: 'border-box', width: '100%', flex: '1', minHeight: '0', overflowY: 'auto',
        color: 'var(--input-text, #ddd)', background: 'var(--comfy-input-bg, #252525)',
        borderRadius: '6px', fontSize: '12px', fontFamily: 'sans-serif'
    });
    const title = make('strong', 'Character Context · Execute node to inspect');
    const picker = make('select');
    const imageBox = make('div', undefined, {height:'240px', minHeight:'160px', display:'flex', alignItems:'center', justifyContent:'center', background:'#151515', borderRadius:'4px'});
    const img = make('img', undefined, {maxWidth:'100%', maxHeight:'100%', objectFit:'contain'});
    const empty = make('span', 'No embedded preview', {color:'#aaa'});
    const bar = make('div', undefined, {display:'flex', gap:'6px', alignItems:'center'});
    const prev = make('button', '◀'), next = make('button', '▶');
    const count = make('span', '', {flex:'1', textAlign:'center'});
    bar.append(prev, count, next);
    const name = make('input'); name.type = 'text'; name.placeholder = 'Director name';
    const role = make('select');
    for (const r of ROLES) { const opt = make('option', r); opt.value = r; role.append(opt); }
    const desc = make('textarea', undefined, {width:'100%', minHeight:'120px', resize:'vertical', boxSizing:'border-box'});
    desc.placeholder = 'Director description';
    const fields = make('div', undefined, {display:'flex', flexDirection:'column', gap:'5px'});
    const modal = make('div', '', {fontSize:'11px', opacity:'.9'});
    const original = make('details');
    const summary = make('summary', 'Original description / member details');
    const origText = make('pre', '', {whiteSpace:'pre-wrap', overflowWrap:'anywhere', margin:'4px 0', fontSize:'11px'});
    original.append(summary, origText);
    const reset = make('button', 'Reset selected character');
    const slot = make('select');
    for (const [v,l] of [['auto','Auto'],['none','Not assigned'],['1','Character 1'],['2','Character 2'],['3','Character 3']]) {const o=make('option',l);o.value=v;slot.append(o);}
    const slotStatus=make('span','');
    const picSelects=[make('select'),make('select')];
    const purposes=[make('select'),make('select')];
    for(const p of purposes)for(const v of ['identity anchor','current outfit','styling','body proportions','general reference']){const o=make('option',v);o.value=v;p.append(o);}
    const bindingFields=make('div',undefined,{display:'flex',flexDirection:'column',gap:'6px'});
    for(let i=0;i<2;i++){const line=make('div',undefined,{display:'flex',gap:'6px'});picSelects[i].style.flex='1';purposes[i].style.flex='1';line.append(picSelects[i],purposes[i]);bindingFields.append(make('label',`Global Picture reference ${i+1}`),line);}
    const help=make('div','For reusable characters, describe persistent identity and distinguishing features. Add shot-specific clothing, styling, jewellery and accessories in your current direction.',{opacity:'.75',fontSize:'11px'});
    const refBar=make('div',undefined,{display:'flex',gap:'6px',alignItems:'center'});
    const refPrev=make('button','Previous'),refNext=make('button','Next');
    picker.style.flex='1';refBar.append(refPrev,picker,refNext);
    fields.append(refBar, imageBox, bar, modal, make('label','Director name'),name,make('label','Reference role'),role,make('label','Director character slot'),slot,slotStatus,make('label','Director description'),desc,help,bindingFields,reset,original);
    const status = make('pre', 'Connect the RefMod stack and use Execute node. No LLM or sampler is required.', {whiteSpace:'pre-wrap', overflowWrap:'anywhere', margin:'0', fontSize:'11px', borderTop:'1px solid #555', paddingTop:'6px'});
    const statusDetails=make('details');statusDetails.append(make('summary','Status report'),status);
    const audioWarning = make('div', '', {display:'none', color:'#ffce80', background:'#46351e', padding:'9px', borderRadius:'6px', whiteSpace:'pre-wrap', overflowWrap:'anywhere'});
    root.append(title, audioWarning, fields, statusDetails);
    fields.style.display = 'none';
    for (const e of [picker,name,role,desc,reset,prev,next]) {
        e.addEventListener('pointerdown', ev=>ev.stopPropagation());
        e.addEventListener('keydown', ev=>ev.stopPropagation());
    }
    // Native action widget and detached modal, using the existing Director UI pattern.
    // Do not change the type of the serialized Python input: Vue and legacy
    // widget renderers differ, and both must keep sending the JSON value.
    const overlay = make('div', undefined, {
        position:'fixed', inset:'0', zIndex:'2147483640', background:'rgba(0,0,0,.7)',
        display:'flex', alignItems:'center', justifyContent:'center', padding:'3vh 3vw'
    });
    const dialog = make('div', undefined, {
        display:'flex', flexDirection:'column', gap:'10px', width:'min(780px,94vw)',
        maxHeight:'92vh', height:'min(790px,92vh)', padding:'14px', boxSizing:'border-box',
        borderRadius:'12px', background:'var(--comfy-menu-bg,#242424)', color:'var(--input-text,#eee)',
        boxShadow:'0 10px 35px #0009'
    });
    const header = make('div', undefined, {display:'flex', justifyContent:'space-between', alignItems:'center'});
    const close = make('button','Close');
    header.append(make('strong','Director Character Editor'), close);
    dialog.append(header, root); overlay.append(dialog);
    function dismiss() { overlay.remove(); document.removeEventListener('keydown', onKey, true); }
    function onKey(e) { if(e.key==='Escape') { e.stopPropagation(); dismiss(); } }
    close.onclick=dismiss;
    overlay.addEventListener('click', e=>{if(e.target===overlay)dismiss();});
    const open=()=>{
        if(!overlay.isConnected){document.body.append(overlay);document.addEventListener('keydown',onKey,true);}
    };
    const readout=node.addWidget('text','Character Status','IDLE · Execute node',null,{serialize:false,readOnly:true});
    if(readout)readout.disabled=true;
    const editButton=node.addWidget('button','Edit Characters',null,open,{serialize:false});
    if(editButton){editButton.color='#275e52';editButton.bgcolor='#275e52';editButton.options={...editButton.options,backgroundColor:'#275e52'};}
    if(editButton&&typeof directorUI!=='undefined'&&typeof node.addDOMWidget==='function'){
        const bar=directorUI.toolbar(node,'director_legacy_context_actions',[directorUI.button('edit characters',open,'neutral')]);
        if(bar){editButton.computeSize=()=>[0,-4];editButton.draw=()=>{};editButton.hidden=true;}
    }
    reset.style.alignSelf='flex-start';
    // Keep native widget type and serialization intact. In legacy canvas,
    // computeSize collapses it; Vue may still expose it (safe fallback).
    stateWidget.computeSize=()=>[0,-4];
    if(stateWidget.inputEl)stateWidget.inputEl.style.display='none';
    if(stateWidget.element?.style)stateWidget.element.style.display='none';
    stateWidget.options??={};stateWidget.options.getMinHeight=()=>0;stateWidget.options.getMaxHeight=()=>0;stateWidget.options.getHeight=()=>0;stateWidget.draw=()=>{};try{stateWidget.hidden=true;}catch{}
    let availablePictures=[], rows = [], selected = '', frame = 0, lastStatus = '', lastAudioWarning = '', dirty = false;
    const current = () => rows.find(r=>r.reference_id === selected);
    const readState = () => {
        try { const s = JSON.parse(stateWidget.value || '{}'); return s && typeof s === 'object' && !Array.isArray(s) ? s : {}; }
        catch {return {};}
    };
    const writeState = s => {
        stateWidget.value = JSON.stringify(s);
        stateWidget.callback?.(stateWidget.value);
        node.graph?.change?.();
        app.graph?.setDirtyCanvas?.(true, true);
        dirty = true;
        if(readout)readout.value=(lastAudioWarning?'AUDIO REFMODS ACTIVE · ':'')+'EDITED · Execute node to update';
        status.textContent = lastStatus + '\nEdited locally — Execute node again to refresh the context output.';
    };
    const showPreview = () => {
        const r = current(), p = r?.previews || [];
        imageBox.replaceChildren();
        if (p.length) {
            frame = Math.min(Math.max(0,frame),p.length-1);
            img.src = p[frame].src; imageBox.append(img);
            count.textContent = `${p[frame].index+1} / ${r.preview_count} · ${p.length} preview samples`;
        } else {
            img.removeAttribute('src'); imageBox.append(empty); count.textContent = '0 embedded previews';
        }
        prev.disabled = next.disabled = p.length <= 1;
    };
    const labelFor=r=>(r.override_applied?'✓ ':'')+(r.name||r.original_name)+(r.assigned_slot?' · C'+r.assigned_slot:'');
    const show = () => {
        const r = current();
        fields.style.display = r ? 'flex' : 'none';
        if (!r) return;
        refPrev.disabled=refNext.disabled=rows.length<=1;
        name.value = r.name; role.value = r.role; desc.value = r.director_description;
        role.disabled=!!r.picture_only; slot.disabled=!!r.picture_only; slot.value=r.character_slot||'auto';
        slotStatus.textContent=r.assigned_slot?'Current output: character_'+r.assigned_slot:'Not assigned to an active output';
        for(let i=0;i<2;i++){let p=picSelects[i];p.replaceChildren();let none=make('option','None');none.value='';p.append(none);for(const n of availablePictures){let o=make('option','Picture '+n);o.value=String(n);p.append(o);}let b=(r.picture_bindings||[])[i];p.value=b?String(b.picture):'';purposes[i].value=b?.purpose||'general reference';}
        
        modal.textContent = [r.visual_active?'Visual active':null,r.audio_active?'Audio active':null,r.voice_reference?'Voice concept':null,`${r.stack_tokens} reported tokens`].filter(Boolean).join(' · ');
        origText.textContent = (r.original_description || '(no description)') + '\n\n' + r.members.map(m=>`${m.name} | ${m.kind} | ${m.concept_type} | ${m.copies} × [${m.strengths.join(', ')}]`).join('\n');
        showPreview();
    };
    const edit = () => {
        const r = current(); if (!r) return;
        const s = readState();
        const old = s[r.reference_id];
        const savedFingerprints = r.override_applied && old?.fingerprints ? old.fingerprints : {};
        const pictures=picSelects.flatMap((p,i)=>p.value?[{picture:Number(p.value),purpose:purposes[i].value}]:[]);
        s[r.reference_id] = {name:name.value,role:role.value,description:desc.value,character_slot:slot.value,pictures,fingerprints:{...savedFingerprints,...r.fingerprints}};
        r.character_slot=slot.value;r.picture_bindings=pictures;
        r.name = name.value; r.role = role.value; r.director_description = desc.value; r.override_applied = true;
        const opt = [...picker.options].find(o=>o.value===r.reference_id);
        if (opt) opt.textContent = labelFor(r);
        writeState(s);
    };
    slot.addEventListener('change',edit);for(const w of [...picSelects,...purposes])w.addEventListener('change',edit);name.addEventListener('input',edit); role.addEventListener('change',edit); desc.addEventListener('input',edit);
    picker.addEventListener('change',()=>{selected=picker.value;frame=0;show();});
    function stepRef(delta){if(!rows.length)return;const i=rows.findIndex(r=>r.reference_id===selected);selected=rows[(i+delta+rows.length)%rows.length].reference_id;picker.value=selected;frame=0;show();}
    refPrev.onclick=()=>stepRef(-1);refNext.onclick=()=>stepRef(1);
    prev.onclick = () => { const p=current()?.previews||[]; if(p.length){frame=(frame+p.length-1)%p.length;showPreview();} };
    next.onclick = () => { const p=current()?.previews||[]; if(p.length){frame=(frame+1)%p.length;showPreview();} };
    reset.onclick = () => {
        const r=current(); if(!r)return;
        const s=readState(); delete s[r.reference_id];
        r.name=r.original_name;r.role=r.default_role;r.director_description=r.original_description;r.override_applied=false;r.picture_bindings=[];r.character_slot=r.picture_only?r.reference_id.slice(-1):'auto';
        const opt=[...picker.options].find(o=>o.value===r.reference_id);if(opt)opt.textContent=r.name;
        writeState(s);show();
    };
    node._directorRefmodPanel = {render(payload) {
        availablePictures=payload.available_pictures||[];rows = Array.isArray(payload.references) ? payload.references : [];
        picker.replaceChildren();
        for (const r of rows) {const opt=make('option',labelFor(r));opt.value=r.reference_id;picker.append(opt);}
        if (!current()) {selected=rows[0]?.reference_id||'';frame=0;}
        picker.value=selected;
        lastStatus=String(payload.status||''); dirty=false;
        lastAudioWarning=String(payload.audio_warning||'');
        audioWarning.textContent=lastAudioWarning;
        audioWarning.style.display=lastAudioWarning?'block':'none';
        if(readout)readout.value=(lastAudioWarning?'AUDIO REFMODS ACTIVE · ':'')+((lastStatus.split('\n')[0]||'Context received').replace(' | AUDIO REFMODS ACTIVE',''));
        status.textContent=lastStatus;
        title.textContent=`Character Context · ${rows.length} reference / picture-only entry${rows.length===1?'':'s'}`;
        show();
        app.graph?.setDirtyCanvas?.(true,true);
    }};
    const old = node.onExecuted;
    node.onExecuted = function(message) {
        old?.apply(this,arguments);
        let raw=message?.character_context_ui;
        if(Array.isArray(raw))raw=raw[0];
        if(!raw)return;
        try {this._directorRefmodPanel.render(typeof raw==='string'?JSON.parse(raw):raw);}
        catch(e){status.textContent='RefMod UI payload error: '+String(e);}
    };
    const size = node.computeSize?.() || [380, 220];
    node.setSize?.([Math.max(380,node.size?.[0]||0,size[0]),Math.max(150,size[1])]);
}
app.registerExtension({
    name:'obvpm.director.character-context.dev',
    nodeCreated(node) { if(node.comfyClass===TYPE || node.type===TYPE) install(node); },
    loadedGraphNode(node) { if(node.comfyClass===TYPE || node.type===TYPE) install(node); },
    async beforeRegisterNodeDef(nodeType,nodeData) {
        if (nodeData.name !== TYPE) return;
        const previous=nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated=function(){const result=previous?.apply(this,arguments);install(this);return result;};
    }
});
