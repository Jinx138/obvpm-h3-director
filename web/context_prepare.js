import { app } from '../../scripts/app.js';
import { directorUI } from './director_ui.js';

const PREPARE='H3DirectorContextPrepare';
const BUNDLE_PREPARE='H3DirectorContextPrepareBundle';
const isPrepare=t=>t===PREPARE||t===BUNDLE_PREPARE;
const characterName=id=>/^C[1-3]$/.test(String(id))?'Character '+String(id).slice(1):String(id||'Character');
const make=(tag,text,style)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(tag==='button'&&typeof directorUI!=='undefined')directorUI.styleButton(e);if(style)Object.assign(e.style,style);return e;};
function modal(title){
    const shade=make('div',undefined,{position:'fixed',inset:'0',background:'#000b',zIndex:'2147483640',display:'flex',alignItems:'center',justifyContent:'center',padding:'3vh 3vw'});
    const panel=make('div',undefined,{width:'min(850px,94vw)',maxHeight:'92vh',overflow:'auto',background:'var(--comfy-menu-bg,#252525)',color:'var(--input-text,#eee)',padding:'16px',borderRadius:'10px',boxShadow:'0 10px 35px #0009',fontSize:'13px',display:'flex',flexDirection:'column',gap:'10px'});
    const header=make('div',undefined,{display:'flex',justifyContent:'space-between',alignItems:'center'});
    const close=make('button','Close');header.append(make('strong',title),close);panel.append(header);shade.append(panel);
    const key=e=>{if(e.key==='Escape'){e.stopPropagation();dismiss();}};
    function dismiss(){shade.remove();document.removeEventListener('keydown',key,true);}
    close.onclick=dismiss;shade.onclick=e=>{if(e.target===shade)dismiss();};document.body.append(shade);document.addEventListener('keydown',key,true);return panel;
}
const select=(options,value)=>{const el=make('select');for(const v of options){const a=Array.isArray(v)?v:[v,v];const o=make('option',a[1]);o.value=a[0];el.append(o);}el.value=value;return el;};
const input=(value,placeholder)=>{const e=make('input');e.value=value||'';e.placeholder=placeholder||'';return e;};
const label=(t,e)=>{const l=make('label',undefined,{display:'flex',flexDirection:'column',gap:'4px'});l.append(make('span',t),e);return l;};
const button=(node,name,action,tooltip='')=>{const w=node.addWidget('button',name,null,action,{serialize:false,tooltip});if(w){w.tooltip=tooltip;w.options={...w.options,serialize:false,tooltip};}return w;};
function copy(text){if(navigator.clipboard?.writeText)return navigator.clipboard.writeText(text);const e=make('textarea');e.value=text;document.body.append(e);e.select();document.execCommand('copy');e.remove();}
const retentionOptions=[['auto','Auto'],['fully_preserved','Full preservation'],['partially_preserved','Partial preservation'],['attribute_transfer','Attribute transfer'],['weak_reference','Weak reference']];
const targets=[['auto','Auto'],['C1','Character 1'],['C2','Character 2'],['C3','Character 3'],['scenery','Scenery'],['P1','Product 1'],['P2','Product 2'],['P3','Product 3'],['prop','Prop'],['composition','Composition / Blocking'],['frame','Frame anchor'],['style','Style / Mood'],['other','Other']];
const targetTitle=t=>targets.find(x=>x[0]===t)?.[1]||'Auto';
const charPurposes=['auto','identity anchor','current outfit','styling','body proportions','body detail','stance / pose','general reference'];
const productPurposes=['product identity','product detail','packaging','material / finish','general reference'];
const purposeOptions=t=>/^C[1-3]$/.test(t)?charPurposes:/^P[1-3]$/.test(t)?productPurposes:({auto:['auto'],scenery:['environment','spatial layout','lighting','scenery detail','general reference'],prop:['object identity','object detail','placement','general reference'],composition:['composition_anchor','loose_reference','spatial arrangement','target_perspective'],frame:['first_frame','middle_frame','end_keyframe','storyboard'],style:['style','color palette','lighting','loose_reference'],other:['general reference','custom','loose_reference']}[t]||['auto']);
const retentionTitle=v=>retentionOptions.find(x=>x[0]===v)?.[1]||'Auto';
const roleTitle=r=>({loose_reference:'Loose reference',composition_anchor:'Composition anchor',first_frame:'First frame',middle_frame:'Middle frame',end_keyframe:'Last frame',target_perspective:'Target perspective'})[r]||r;
function rowDetails(r){return r.character_slot?`${r.label||'Character '+r.character_slot} · ${r.purpose} · ${retentionTitle(r.retention)}${r.hint?' · '+r.hint:''}`:`${roleTitle(r.role)}${r.label?' · '+r.label:''}${r.role==='middle_frame'?` · ${r.position_percent==null?'Auto timing':r.position_percent+'%'}`:''} · ${retentionTitle(r.retention)}`;}
function refmodDetails(r){return `${r.name} · ${r.role||'generic'} · ${r.assigned_slot?'Character '+r.assigned_slot:'Not assigned to cast'} · ${r.visual_active?'Visual':'No active visual'}${r.audio_active?' + Audio':''} · ${retentionTitle(r.retention)}`;}
function mapText(rows,refs=[]){return [...rows.map(r=>`picture_${r.input_slot} -> <Picture ${r.picture}> | ${rowDetails(r)}`),...refs.filter(r=>!r.picture_only).map(r=>`RefMod -> ${refmodDetails(r)}`)].join('\n');}
// All tiles refer to captured sources, not Subject IDs or inferred identities.
function referenceTiles(rows=[],refs=[]){
    return [...rows.map(r=>({kind:'I',key:r.reference_key,slot:r.input_slot,group:r.character_slot?'C'+r.character_slot:r.target||'auto',title:`Picture ${r.picture}`,name:r.label||targetTitle(r.target),detail:rowDetails(r),src:r.preview})),
        ...refs.filter(r=>!r.picture_only).map(r=>({kind:'R',key:r.reference_id,group:r.assigned_slot?'C'+r.assigned_slot:'unassigned',title:r.name,name:r.name,detail:refmodDetails(r),src:r.previews?.[0]?.src}))];
}
// Only group authoritative entity targets. Auto, Other, Prop, composition,
// frame and unassigned RefMods may describe different entities; never merge
// them by name or by visual resemblance. Scenery and numbered products are
// explicit shared targets, just like Character slots.
function entityKey(t){return /^(C[1-3]|P[1-3]|scenery)$/.test(t.group)?t.group:`${t.group}:${t.kind}:${t.key??t.slot}`;}
function entityRank(group){if(/^C[1-3]$/.test(group))return Number(group.slice(1));if(/^P[1-3]$/.test(group))return 3+Number(group.slice(1));return ({prop:7,composition:8,frame:9,style:10,other:11,auto:12,unassigned:13,scenery:14})[group]??13;}
function referenceGroups(tiles){
    const groups=new Map();
    for(const t of tiles){const key=entityKey(t);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(t);}
    return [...groups.entries()].sort(([,a],[,b])=>entityRank(a[0].group)-entityRank(b[0].group));
}
function entityTitle(items,characters){const t=items[0];return /^C[1-3]$/.test(t.group)?referenceGroupTitle(t.group,characters):t.group==='unassigned'?t.name:referenceGroupTitle(t.group,characters);}
function referenceType(t){return t.kind==='R'?'RefMod':'Picture';}
function referenceCounts(refmods,pictures){return [refmods?`${refmods} RefMod${refmods===1?'':'s'}`:'',pictures?`${pictures} Picture${pictures===1?'':'s'}`:''].filter(Boolean).join(' · ');}
function entityButton(key,items,characters,onEdit){
    const cell=make('button',undefined,{position:'relative',minWidth:'0',width:'100%',padding:'3px',background:'var(--comfy-input-bg,#17191f)',color:'var(--input-text,#e8eaee)',border:'1px solid #101216',borderRadius:'4px',display:'flex',flexDirection:'column',alignItems:'stretch',height:'108px',overflow:'hidden',cursor:'pointer',boxSizing:'border-box'});
    cell.type='button';cell.dataset.entity=key;cell.title=entityTitle(items,characters)+' — '+items.map(t=>`${referenceType(t)} · ${t.title}`).join(' / ');
    cell.append(make('div',entityTitle(items,characters),{fontSize:'11px',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis',textAlign:'center',lineHeight:'16px'}));
    const strip=make('div',undefined,{display:'flex',gap:'2px',height:'66px',minHeight:'66px',overflow:'hidden',borderRadius:'3px'});
    // One RefMod + one Picture first, then up to two same-type sources.
    const ordered=[...items.filter(t=>t.kind==='R'),...items.filter(t=>t.kind==='I')];
    const r=ordered.find(t=>t.kind==='R'),i=ordered.find(t=>t.kind==='I');
    const shown=r&&i?[r,i]:ordered.slice(0,2);
    for(const t of shown){
        const part=make('div',undefined,{flex:'1',minWidth:'0',position:'relative',background:'#151515',overflow:'hidden'});
        const img=t.src?make('img',undefined,{width:'100%',height:'100%',objectFit:'contain'}):make('div','No preview',{height:'100%',display:'grid',placeItems:'center',fontSize:'10px',color:'#9aa1ac'});if(t.src)img.src=t.src;
        part.append(img,make('span',referenceType(t),{position:'absolute',top:'3px',left:'3px',background:t.kind==='I'?'#34516a':'#625136',color:'#fff',font:'bold 10px sans-serif',padding:'1px 4px',borderRadius:'3px'}));strip.append(part);
    }
    const extra=items.length-shown.length;if(extra>0){const last=strip.lastElementChild;last?.append(make('span','+'+extra,{position:'absolute',right:'3px',bottom:'3px',background:'#000b',color:'#fff',padding:'2px 4px',borderRadius:'3px',fontSize:'10px'}));}
    cell.append(strip,make('div',referenceCounts(items.filter(t=>t.kind==='R').length,items.filter(t=>t.kind==='I').length),{fontSize:'10px',lineHeight:'16px',textAlign:'center'}));
    cell.onpointerdown=e=>e.stopPropagation();cell.onclick=e=>{e.stopPropagation();onEdit(key);};return cell;
}
function referenceTile(t,onEdit,compact=false){
    const cell=make(onEdit?'button':'div',undefined,{position:'relative',minWidth:'0',padding:'3px',background:'var(--comfy-input-bg,#242424)',color:'var(--input-text,#ddd)',border:'1px solid #555',borderRadius:'4px',display:'flex',flexDirection:'column',alignItems:'center',height:compact?'100px':'130px',overflow:'hidden',cursor:onEdit?'pointer':'default',boxSizing:'border-box'});
    if(onEdit){cell.type='button';cell.onpointerdown=e=>e.stopPropagation();cell.onclick=e=>{e.stopPropagation();onEdit(t);};}
    cell.title=`${referenceType(t)} · ${t.title} · ${t.detail}${onEdit?' — Edit':''}`;
    const tag=make('span',referenceType(t),{position:'absolute',top:'20px',left:'5px',zIndex:'1',background:t.kind==='I'?'#34516a':'#625136',color:'#fff',font:'bold 10px sans-serif',padding:'2px 5px',borderRadius:'3px'});
    const title=make('div',t.title,{fontSize:'11px',boxSizing:'border-box',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis',width:'100%'});
    const imageStyle={height:compact?'60px':'85px',width:'100%',objectFit:'contain',background:'#151515',flexShrink:'0'};
    const image=t.src?make('img',undefined,imageStyle):make('div','No preview',{...imageStyle,display:'grid',placeItems:'center',fontSize:'11px',color:'#aaa'});
    if(t.src)image.src=t.src;
    cell.append(tag,title,image,make('div',t.kind==='I'?t.name:t.group==='unassigned'?'Unassigned':characterName(t.group),{fontSize:'10px',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis',width:'100%'}));
    return cell;
}
function referenceGroupTitle(group,characters){const c=characters.find(c=>c.character_id===group);return /^C[1-3]$/.test(group)?`${characterName(group)}${c&&!c.name_is_placeholder?' · '+c.name:''}`:group==='unassigned'?'Unassigned RefMods':targetTitle(group);}
function drawReferenceGroups(tiles,characters,onEdit,compact=false){
    const container=make('div',undefined,{display:'flex',flexDirection:'column',gap:'6px'});
    for(const [key,items] of referenceGroups(tiles)){
        const box=make('div',undefined,{border:'1px solid #555',borderRadius:'5px',padding:'4px',display:'flex',flexDirection:'column',gap:'4px'});
        box.append(make('div',entityTitle(items,characters),{fontSize:'11px',fontWeight:'bold',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis'}));
        const grid=make('div',undefined,{display:'grid',gridTemplateColumns:compact?'repeat(2,minmax(0,1fr))':'repeat(4,minmax(0,1fr))',gap:'4px',borderLeft:'2px solid #566779',paddingLeft:'6px'});
        for(const t of items)grid.append(referenceTile(t,onEdit,compact));box.append(grid);container.append(box);
    }
    return container;
}
function subjectLabels(entries, predicate){
    const ids=[...new Set((entries||[]).filter(predicate).map(e=>Number(e.subject)).filter(n=>Number.isInteger(n)&&n>0))];
    return ids.map(n=>`<Subject ${n}>`).join(', ');
}
function viewMap(rows,heading,detail='',characters=[],entries=[],refs=[],onEdit=null,existingPanel=null){
    const panel=existingPanel||modal(heading);
    if(existingPanel)while(panel.children.length>1)panel.lastElementChild.remove();
    if(detail)panel.append(make('div',detail,{whiteSpace:'pre-wrap',color:'#e4c18c'}));
    panel.append(make('p','H3 skips empty native image inputs. Use the actual <Picture N> labels shown here, not the physical socket numbers. Match the native H3 inputs and their order.'));
    for(const c of characters)panel.append(make('div',`${characterName(c.character_id)}${subjectLabels(entries,e=>e.character_id===c.character_id)?' → '+subjectLabels(entries,e=>e.character_id===c.character_id):''} · ${c.name} · ${c.refmod_visual?'Visual RefMod active':'Picture-only'} · ${retentionTitle(c.retention)} · ${c.pictures.map(p=>`<Picture ${p.picture}>`).join(', ')||'No native Pictures'}`));
    if(!Array.isArray(rows)){panel.append(make('p','No captured Reference Map. Execute Context Prepare first or use a shot generated with dev06.'));return panel;}
    if(!rows.length)panel.append(make('p','No native Picture references in this context.'));
    const tiles=referenceTiles(rows,refs);if(tiles.length){panel.append(make('div','Pictures and RefMods grouped by shared target (not a native Picture ID)',{fontSize:'11px',opacity:'.8'}),drawReferenceGroups(tiles,characters,onEdit));}
    for(const r of rows){
        const line=make('div',undefined,{display:'flex',alignItems:'center',gap:'10px',borderTop:'1px solid #555',paddingTop:'8px'});
        if(r.preview){const i=make('img',undefined,{width:'90px',height:'76px',objectFit:'contain',background:'#151515'});i.src=r.preview;line.append(i);}
        const body=make('div',undefined,{flex:'1'});body.append(make('strong',`picture_${r.input_slot} → <Picture ${r.picture}>${subjectLabels(entries,e=>(e.source_pictures||[]).includes(r.picture))?' → '+subjectLabels(entries,e=>(e.source_pictures||[]).includes(r.picture)):''}`),make('div',`${rowDetails(r)}${r.from?` · ${r.from.join('×')} → ${r.to.join('×')}`:''}`,{opacity:'.8'}));
        const c=make('button','Copy label');c.onclick=()=>copy(`<Picture ${r.picture}>`);line.append(body,c);panel.append(line);
    }
    for(const r of refs.filter(r=>!r.picture_only))panel.append(make('div','RefMod · '+refmodDetails(r),{borderTop:'1px solid #555',paddingTop:'8px'}));
    const all=make('button','Copy Reference Map');all.style.alignSelf='flex-start';all.onclick=()=>copy(mapText(rows,refs));panel.append(all);return panel;
}
function socketLabels(node){for(const x of node.inputs||[]){if(/^picture_[1-9]$/.test(x.name||''))x.label=x.name;else if(x.name==='ref_images_bundle'){x.label='h3_ref_images';x.localized_name='h3_ref_images';}}}

// dev12b: aux_id is optional in the ComfyUI workflow schema, but null is
// invalid. Keep valid metadata, all other properties and widget values intact.
function cleanPrepareAuxId(node){
    if(node?.properties?.aux_id===null)delete node.properties.aux_id;
}
function attachPrepareSerialization(node){
    cleanPrepareAuxId(node);
    if(node._directorAuxIdGuard)return;
    node._directorAuxIdGuard=true;
    const serialize=node.onSerialize;
    node.onSerialize=function(data){
        serialize?.apply(this,arguments);
        cleanPrepareAuxId(this);
        cleanPrepareAuxId(data);
    };
    const configure=node.onConfigure;
    node.onConfigure=function(){
        const result=configure?.apply(this,arguments);
        cleanPrepareAuxId(this);
        return result;
    };
}
function setupPrepare(node){
    attachPrepareSerialization(node);
    socketLabels(node);
    if(node._contextPrepare07)return;
    const state=node.widgets?.find(w=>w.name==='editor_state');if(!state||!node.addWidget)return;
    node._contextPrepare07=true;
    // Preserve native serialization even when the legacy canvas collapses the field.
    function hideEditorState(){
        state.options=state.options||{};state.options.getHeight=()=>0;state.options.getMinHeight=()=>0;state.options.getMaxHeight=()=>0;
        state.computeSize=()=>[0,-4];state.draw=()=>{};try{state.hidden=true;}catch(_){}
        if(state.inputEl?.style)state.inputEl.style.display='none';if(state.element?.style)state.element.style.display='none';
    }
    hideEditorState();
    let payload=null,dirty=true,previewPanel=null,previewWidget=null;
    const bundle=[node.type,node.comfyClass].includes(BUNDLE_PREPARE);
    let invalidated=false, observedState=String(state.value??''), observedSources=null;
    const openEditors=new Set();
    function refreshEditors(){for(const e of [...openEditors]){if(!e.panel.isConnected){openEditors.delete(e);continue;}e.refresh();}}
    const status=node.addWidget('text','Context Status','IDLE · Execute node',null,{serialize:false,readOnly:true});if(status){status.disabled=true;status.tooltip='Last executed reference context; execute Prepare again after edits or source changes.';status.options={...(status.options||{}),tooltip:status.tooltip};}
    const mark=()=>{dirty=true;if(status)status.value='EDITED · Execute node to refresh';renderPreviews();node.graph?.change?.();app.graph?.setDirtyCanvas?.(true,true);};
    const read=()=>{try{const x=JSON.parse(state.value||'{}');return x&&typeof x==='object'&&!Array.isArray(x)?x:{};}catch{return {};}};
    function sourceSignature(){return bundle?node.__directorReferenceInputSignature?.()??null:null;}
    function rememberInputs(){observedState=String(state.value??'');observedSources=sourceSignature();}
    const pendingText='References changed · Execute Prepare to refresh (no LLM required).';
    function invalidateReferences(){
        if(!payload)return;
        payload=null;dirty=true;invalidated=true;
        if(status)status.value='STALE · Execute Prepare';
        renderPreviews();refreshEditors();app.graph?.setDirtyCanvas?.(true,true);
    }
    function checkExternal(){
        if(!bundle)return;
        const nextState=String(state.value??''),nextSources=sourceSignature();
        const changed=nextState!==observedState||(observedSources!==null&&nextSources!==null&&nextSources!==observedSources);
        observedState=nextState;observedSources=nextSources;
        if(changed)invalidateReferences();
        // A native restore may also write a historical readout. It is not a
        // current execution result while the reference payload is invalid.
        if(invalidated&&status&&status.value!=='STALE · Execute Prepare'){
            status.value='STALE · Execute Prepare';node.setDirtyCanvas?.(true,true);
        }
    }
    if(bundle){
        node.__directorCheckReferenceInputs=checkExternal;
        const original=state.callback;
        state.callback=function(){const r=original?.apply(this,arguments);checkExternal();return r;};
    }
    const write=(s,semantic=true)=>{
        checkExternal();if(bundle&&invalidated)return;
        state.value=JSON.stringify(s);observedState=String(state.value??'');state.callback?.(state.value);
        if(semantic)mark();else{renderPreviews();node.graph?.change?.();app.graph?.setDirtyCanvas?.(true,true);}
    };
    // A disabled RefMod is diagnostic information, not an effective reference.
    // Also suppress the previous ON capture immediately when the user turns OFF;
    // its native Picture labels remain visible, explicitly marked as stale.
    const effectiveView=()=>{
        if(!payload)return {};
        if(payload.enabled===false)return {...payload,references:(payload.references||[]).filter(r=>r.picture_only)};
        if(node.widgets?.find(w=>w.name==='use_refmods')?.value!==false)return payload;
        const refs=(payload.references||[]).filter(r=>r.picture_only);
        const rows=(payload.reference_map||[]).map(r=>{
            if(!r.character_slot)return r;
            const fallback=refs.find(x=>Number(x.character_slot)===r.character_slot);
            return {...r,label:fallback?.name||'Character '+r.character_slot};
        });
        const characters=(payload.characters||[]).filter(c=>c.pictures?.length).map(c=>{
            if(!c.refmod_visual)return c;
            const n=Number(c.character_id.slice(1));
            const fallback=refs.find(x=>Number(x.character_slot)===n);
            return {...c,name:fallback?.name||'Character '+n,description:fallback?.director_description||'',refmod_visual:false,retention:fallback?.retention||'auto'};
        });
        return {...payload,references:refs,reference_map:rows,characters};
    };
    const previewIndex=(r)=>{const saved=read()._preview_selection?.[r.reference_id];const frames=r.previews||[];const i=saved&&saved.fingerprint===r.fingerprints?.visual?frames.findIndex(x=>x.index===saved.index):-1;return i>=0?i:0;};
    const previewHeight=()=>previewPanel?Number(previewPanel.dataset.h||26):26;
    if(typeof node.addDOMWidget==='function'){
        previewPanel=make('div',undefined,{boxSizing:'border-box',padding:'2px 6px',width:'100%',overflow:'hidden',display:'flex',flexDirection:'column',gap:'4px'});
        previewPanel.dataset.h='26';
        if(typeof directorUI!=='undefined')directorUI.fixedLayout(previewPanel);
        previewWidget=node.addDOMWidget('director_context_mini_map','custom',previewPanel,{serialize:false,hideOnZoom:true,margin:0,getMinHeight:previewHeight,getMaxHeight:previewHeight,getHeight:previewHeight});
        if(previewWidget)previewWidget.serialize=false;
    }
    // dev12a: keep the user's width, derive the height solely from current content.
    // computeSize() includes sockets, native widgets, buttons and the DOM widget's
    // getMinHeight(). This also repairs a previously oversized saved node.
    function fitPreviewHeight(){
        if(!previewWidget||typeof node.computeSize!=='function'||typeof node.setSize!=='function')return;
        const size=node.computeSize();
        if(!size||!Number.isFinite(size[0])||!Number.isFinite(size[1])||size[1]<=0)return;
        const width=Math.max(node.size?.[0]||0,size[0]),height=Math.ceil(size[1]);
        if(node.size?.[0]!==width||node.size?.[1]!==height){node.setSize([width,height]);node.setDirtyCanvas?.(true,true);}
    }
    node._directorFitContextPreview=fitPreviewHeight;
    function renderPreviews(){
        if(!previewPanel)return;
        previewPanel.replaceChildren();
        const view=effectiveView(), refs=view.references||[], rows=view.reference_map||[];
        const tiles=referenceTiles(rows,refs), groups=referenceGroups(tiles);
        previewPanel.append(make('div',!payload?(invalidated?'References changed · Execute Prepare':'References · Execute node'):`${payload.reference_source||'References'} · ${dirty?'STALE / re-execute':'Last executed'} · ${referenceCounts(refs.filter(r=>!r.picture_only).length,rows.length)||'No references'}`,{fontSize:'11px',color:dirty?'#e4c18c':'var(--input-text,#ddd)',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis'}));
        if(tiles.length){const grid=make('div',undefined,{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))',gap:'4px'});for(const [key,items] of groups)grid.append(entityButton(key,items,view.characters||[],openEntity));previewPanel.append(grid);}
        else if(payload)previewPanel.append(make('div','No references',{fontSize:'11px',opacity:'.8'}));
        const h=26+Math.ceil(groups.length/2)*112;previewPanel.dataset.h=String(h);
        // A fixed-height DOM widget: the frontend's computeSize already includes
        // this height. Never add a delta to the persisted node size after reload.
        for(const name of ['height','min-height','max-height','--comfy-widget-height','--comfy-widget-min-height','--comfy-widget-max-height'])previewPanel.style.setProperty(name,h+'px');
        previewPanel.style.flex='0 0 '+h+'px';
        fitPreviewHeight();
        node.setDirtyCanvas?.(true,true);
    }
    function editTile(t){openEntity(entityKey(t),null,t);}
    function openEntity(key,existingPanel=null,selected=null){
        checkExternal();
        const panel=existingPanel||modal('Director · Edit Entity');
        const entry={panel,refresh:()=>{openEditors.delete(entry);const active=referenceTiles(effectiveView().reference_map||[],effectiveView().references||[]);const moved=selected&&active.find(t=>t.kind===selected.kind&&t.key===selected.key);openEntity(moved?entityKey(moved):key,panel,moved||selected);}};
        for(const e of [...openEditors])if(!e.panel.isConnected||e.panel===panel)openEditors.delete(e);
        openEditors.add(entry);
        if(existingPanel)while(panel.children.length>1)panel.lastElementChild.remove();
        const tiles=referenceTiles(effectiveView().reference_map||[],effectiveView().references||[]);
        const groups=referenceGroups(tiles), group=groups.find(([k])=>k===key);
        if(!group){panel.append(make('p',invalidated?pendingText:'This entity is no longer active. Its saved reference assignments are retained.'));return;}
        const items=group[1];
        panel.append(make('strong',entityTitle(items,effectiveView().characters||[])),make('p',dirty?'Showing last executed entity membership. Execute node to update assignments.':'Select a reference to edit within this entity.'));
        const grid=make('div',undefined,{display:'grid',gridTemplateColumns:'repeat(3,minmax(0,1fr))',gap:'4px'});
        for(const t of items)grid.append(referenceTile(t,chosen=>openEntity(key,panel,chosen)));
        panel.append(grid);
        const t=selected&&items.find(x=>x.kind===selected.kind&&x.key===selected.key)||items[0];selected=t;
        // Use the very same editor functions and stored reference identity;
        // no duplicate editing state and no extra backend calls.
        const body=make('div',undefined,{display:'flex',flexDirection:'column',gap:'8px'});
        body.append(make('strong',t.kind==='R'?'Edit RefMod':'Edit Picture'));
        panel.append(body);
        if(t.kind==='R')openRefMods(t.key,body,key);
        else openPictures(t.slot,body,key);
    }
    // Wiring changes invalidate the last executed mapping. Upstream image changes
    // cannot always be seen locally; the modal always identifies its execution state.
    const changed=node.onConnectionsChange;node.onConnectionsChange=function(){const r=changed?.apply(this,arguments);if(bundle&&payload){rememberInputs();invalidateReferences();}else mark();return r;};
    const toggle=node.widgets?.find(w=>w.name==='use_refmods');if(toggle){const old=toggle.callback;toggle.callback=function(){const r=old?.apply(this,arguments);mark();refreshEditors();return r;};}
    function openRefMods(selectedReference,existingPanel=null,entity=null){
        checkExternal();
        const panel=existingPanel||modal('Director · Edit RefMods');
        if(existingPanel&&!entity)while(panel.children.length>1)panel.lastElementChild.remove();
        let currentReference=selectedReference;
        if(!entity){const entry={panel,refresh:()=>{openEditors.delete(entry);openRefMods(currentReference,panel);}};for(const e of openEditors)if(!e.panel.isConnected)openEditors.delete(e);openEditors.add(entry);}
        if(!payload){panel.append(make('p',invalidated?pendingText:'Connect references and Execute node first. No LLM is required.'));return;}
        panel.append(make('p','RefMods and Pictures use the same Character targets. Assign each visual RefMod independently.')); 
        if(payload.audio_warning)panel.append(make('div',payload.audio_warning,{color:'#ffd28d',whiteSpace:'pre-wrap'}));
        const refs=effectiveView().references||[];
        const visibleRefs=refs.filter(r=>!r.picture_only&&(!entity||entityKey({kind:'R',key:r.reference_id,group:r.assigned_slot?'C'+r.assigned_slot:'unassigned'})===entity));if(!visibleRefs.length){panel.append(make('p',node.widgets?.find(w=>w.name==='use_refmods')?.value===false?'Director RefMods disabled. Saved assignments are retained.':'No active RefMods in the last executed context.'));return;}
        const pick=select(visibleRefs.map(r=>[r.reference_id,`${r.name}${r.assigned_slot?' · Character '+r.assigned_slot:''}${r.picture_only?(r.assigned_slot?' · Picture-only':' · Inactive Picture-only slot'):(r.visual_active?' · RefMod (visual)':' · RefMod (no active visual)')}`]),visibleRefs.some(r=>r.reference_id===selectedReference)?selectedReference:visibleRefs[0]?.reference_id);pick.title='Choose a reference to edit; assign a RefMod using Assign RefMod to Character below.';
        const refbox=make('div',undefined,{display:'flex',flexDirection:'column',gap:'8px'});panel.append(label('Select reference to edit',pick),refbox);
        function renderRef(){
            refbox.replaceChildren();const r=refs.find(x=>x.reference_id===pick.value);if(!r)return;
            const saved=r.override_applied||r.picture_only?(read()[r.reference_id]||{}):{};
            const n=input(saved.name??r.name,'Director name');
            const d=make('textarea',undefined,{minHeight:'90px',resize:'vertical'});d.value=saved.description??r.director_description;
            const role=select(['character','voice','environment','object','motion','style','generic'],saved.role??r.role);role.disabled=!!r.picture_only;
            const slot=select([['auto','Auto (first free slot)'],['none','Not assigned'],['1','Character 1'],['2','Character 2'],['3','Character 3']],saved.character_slot??r.character_slot);slot.disabled=!!r.picture_only;slot.title='Auto fills free Character slots alphabetically, not by recognizing the images. Assign explicitly in mixed RefMod / Picture-only scenes.';
            const retention=select(retentionOptions,saved.retention??r.retention??'auto');retention.title='H3 retention_analysis marker for this Character Subject; does not change native RefMod weights.';
            const previews=r.previews||[];if(previews.length){let idx=previewIndex(r);const img=make('img',undefined,{width:'100%',height:'200px',objectFit:'contain',background:'#151515'});img.src=previews[idx].src;const nav=make('div',undefined,{display:'flex',justifyContent:'space-between'});const p=make('button','◀'),q=make('button','▶'),counter=make('span',`${idx+1} / ${previews.length}`);const go=k=>{idx=(idx+k+previews.length)%previews.length;img.src=previews[idx].src;counter.textContent=`${idx+1} / ${previews.length}`;const s=read();s._preview_selection??={};s._preview_selection[r.reference_id]={index:previews[idx].index,fingerprint:r.fingerprints?.visual};write(s,false);};p.onclick=()=>go(-1);q.onclick=()=>go(1);nav.append(p,counter,q);refbox.append(img,nav);}
            if(r.picture_only){const row=payload.reference_map?.find(x=>x.character_slot===Number(r.character_slot));if(row?.preview){const image=make('img',undefined,{width:'100%',height:'200px',objectFit:'contain',background:'#151515'});image.src=row.preview;refbox.append(image);}}
            refbox.append(label('Director name',n),label('Reference role',role),label(r.picture_only?'Fixed Character slot':'Assign RefMod to Character',slot),label('Director description',d),label('Character retention',retention));
            const save=()=>{const s=read();s[r.reference_id]={...(s[r.reference_id]||{}),name:n.value,description:d.value,role:role.value,character_slot:slot.value,retention:retention.value,fingerprints:r.fingerprints||{}};r.override_applied=true;write(s);};
            for(const e of [n,d])e.oninput=save;role.onchange=save;slot.onchange=save;retention.onchange=save;
            const reset=make('button','Reset selected reference');if(typeof directorUI!=='undefined')directorUI.styleButton(reset,'danger',true);reset.style.alignSelf='flex-start';reset.onclick=()=>{const s=read();delete s[r.reference_id];if(s._preview_selection)delete s._preview_selection[r.reference_id];r.override_applied=false;write(s);r.name=r.original_name;r.director_description=r.original_description;r.role=r.default_role;r.character_slot=r.picture_only?r.reference_id.slice(-1):'auto';r.retention='auto';renderRef();};refbox.append(reset);
        }
        pick.onchange=()=>{currentReference=pick.value;renderRef();};currentReference=pick.value;renderRef();
        panel.append(make('p','Changes are saved in the node. Execute node to refresh context.'));
    }
    function openPictures(selectedSlot,existingPanel=null,entity=null){
        checkExternal();
        const panel=existingPanel||modal('Director · Edit Picture References');
        if(existingPanel&&!entity)while(panel.children.length>1)panel.lastElementChild.remove();
        if(!entity){const entry={panel,refresh:()=>{openEditors.delete(entry);openPictures(selectedSlot,panel);}};for(const e of openEditors)if(!e.panel.isConnected)openEditors.delete(e);openEditors.add(entry);}
        if(!payload){panel.append(make('p',invalidated?pendingText:'Connect references and Execute node first. No LLM is required.'));return;}
        const allRows=effectiveView().reference_map||[];
        const rows=entity?allRows.filter(r=>entityKey({kind:'I',key:r.reference_key,slot:r.input_slot,group:r.character_slot?'C'+r.character_slot:r.target||'auto'})===entity):allRows;
        if(read()._picture_schema!==2){panel.append(make('p','Legacy assignments have not been migrated yet. Execute node again before editing Pictures.'));return;}
        panel.append(make('p',`${rows.length} Pictures · Assign target, purpose and retention independently. Auto leaves classification to Pass #1.`));
        if(!rows.length){panel.append(make('p','No Pictures connected.'));return;}
        if(dirty)panel.append(make('p','Showing last executed Pictures. Execute node after changing upstream images.',{color:'#e4c18c'}));
        const reset=make('button','Set all displayed Pictures to Auto');if(typeof directorUI!=='undefined')directorUI.styleButton(reset,'danger',true);reset.style.alignSelf='flex-start';
        const list=make('div',undefined,{display:'flex',flexDirection:'column',gap:'8px'});
        const names=make('div',undefined,{display:'flex',flexDirection:'column',gap:'6px'});
        const targetSelects=[];
        function refreshTargetLabels(){
            const st=read();
            for(const select of targetSelects)for(const option of select.options){
                const v=option.value,title=targetTitle(v);
                const c=(effectiveView().characters||[]).find(x=>x.character_id===v);
                const n=/^C[1-3]$/.test(v)?Number(v.slice(1)):0;
                const hasPicture=n&&allRows.some(r=>(st._picture_items?.[r.reference_key]||r.editor_options||{}).target===v);
                const activeRef=n&&(effectiveView().references||[]).find(r=>!r.picture_only&&r.assigned_slot===n&&r.visual_active);
                const name=activeRef?(activeRef.override_applied?st[activeRef.reference_id]?.name||activeRef.name:activeRef.name):hasPicture?(st['picture_character_'+n]?.name||(!c?.name_is_placeholder&&!c?.refmod_visual?c?.name:'')||''):'';
                option.textContent=name&&name!==title?title+' — '+name:title;
            }
        }
        function renderNames(){
            names.replaceChildren();const st=read();const targetsInUse=new Set(rows.map(r=>(st._picture_items?.[r.reference_key]||r.editor_options||{}).target));
            for(const n of [1,2,3]){
                if(!targetsInUse.has('C'+n))continue;
                if((effectiveView().references||[]).some(r=>!r.picture_only&&r.assigned_slot===n&&r.visual_active))continue;
                const key='picture_character_'+n,r=(effectiveView().references||[]).find(x=>x.reference_id===key),saved=st[key]||{};
                const name=input(saved.name??r?.name??'Character '+n,'Director name');
                const description=input(saved.description??r?.director_description,'Optional character description');
                const retain=select(retentionOptions,saved.retention??r?.retention??'auto');
                const row=make('div',undefined,{display:'grid',gridTemplateColumns:'minmax(0,1fr) minmax(0,2fr) minmax(0,1fr)',gap:'6px'});
                row.append(label('Character '+n+' name',name),label('Identity description',description),label('Subject retention',retain));names.append(row);
                const save=()=>{const s=read();s[key]={...(s[key]||{}),name:name.value,description:description.value,retention:retain.value};write(s);refreshTargetLabels();};name.oninput=save;description.oninput=save;retain.onchange=save;
            }
        }
        function renderRows(){
            list.replaceChildren();targetSelects.length=0;
            for(const r of rows){
                const opts=read()._picture_items?.[r.reference_key]||r.editor_options||{target:'auto',purpose:'auto',retention:'auto'};
                const line=make('div',undefined,{display:'flex',alignItems:'flex-start',gap:'10px',borderTop:'1px solid #555',paddingTop:'8px'});
                if(selectedSlot===r.input_slot)line.style.outline='1px solid #85bde5';
                const thumb=make('img',undefined,{width:'96px',height:'96px',flex:'0 0 96px',objectFit:'contain',background:'#151515',cursor:'zoom-in'});if(r.preview)thumb.src=r.preview;thumb.title='Preview';thumb.onclick=()=>{const p=modal('Picture preview');const img=make('img',undefined,{width:'100%',maxHeight:'75vh',objectFit:'contain'});if(r.preview)img.src=r.preview;p.append(img);};line.append(thumb);
                const controls=make('div',undefined,{flex:'1',minWidth:'0',display:'flex',flexDirection:'column',gap:'5px'});
                const choices=make('div',undefined,{display:'grid',gridTemplateColumns:'repeat(3,minmax(0,1fr))',gap:'6px'});
                const target=select(targets,opts.target||'auto');targetSelects.push(target);
                const purpose=select(purposeOptions(target.value).map(x=>[x,roleTitle(x)]),opts.purpose||'auto');
                const retention=select(retentionOptions,opts.retention||'auto');
                for(const e of [target,purpose,retention]){e.style.width='100%';e.style.minWidth='0';}
                choices.append(label('Target',target),label('Purpose',purpose),label('Retention',retention));controls.append(choices);
                const hint=input(opts.label,'Optional reference hint');hint.style.width='100%';hint.style.boxSizing='border-box';controls.append(hint);
                const timing=select([['auto','Auto timing'],['percent','Approximate position']],opts.position_percent===null?'auto':'percent');
                const percent=make('input');percent.type='range';percent.min='10';percent.max='90';percent.step='5';percent.value=String(opts.position_percent??50);
                const pct=make('span',percent.value+'%');const frame=make('div',undefined,{display:'flex',gap:'6px',alignItems:'center',flexWrap:'wrap'});frame.append(make('span','Middle frame position'),timing,percent,pct);controls.append(frame);
                const updateFrame=()=>{frame.style.display=purpose.value==='middle_frame'?'flex':'none';percent.style.display=pct.style.display=timing.value==='percent'?'':'none';pct.textContent=percent.value+'%';hint.placeholder=purpose.value==='body detail'?'Describe body part and relevant features':'Optional reference hint';};
                const store=()=>{const s=read();s._picture_schema=2;s._picture_items??={};delete s._picture_options;const v={target:target.value,purpose:purpose.value,retention:retention.value,label:hint.value};if(purpose.value==='middle_frame')v.position_percent=timing.value==='auto'?null:Number(percent.value);s._picture_items[r.reference_key]=v;write(s);updateFrame();};
                target.onchange=()=>{purpose.replaceChildren();for(const x of purposeOptions(target.value)){const o=make('option',roleTitle(x));o.value=x;purpose.append(o);}purpose.value=purposeOptions(target.value)[0];store();renderNames();refreshTargetLabels();};purpose.onchange=store;retention.onchange=store;hint.oninput=store;timing.onchange=store;percent.oninput=store;
                updateFrame();line.append(controls);list.append(line);
            }
            renderNames();refreshTargetLabels();
        }
        reset.onclick=()=>{if(typeof window!=='undefined'&&window.confirm&&!window.confirm('Reset target, purpose, retention and hint for all displayed Pictures?'))return;const s=read();s._picture_schema=2;s._picture_items??={};delete s._picture_options;for(const r of rows)s._picture_items[r.reference_key]={target:'auto',purpose:'auto',retention:'auto',label:''};write(s);renderRows();};
        panel.append(reset,list,names,make('p','Changes are saved in the node. Execute node to refresh prepared context and Reference Map.'));renderRows();
    }
    // Keep an accessibility/legacy fallback if DOM widgets are unavailable.
    if(!previewWidget){
        button(node,'Edit Pictures',()=>openPictures(),'Execute Prepare first; assign Picture roles, purposes, hints and retention.');
        button(node,'Edit RefMods',()=>openRefMods(),'Execute Prepare first; edit RefMod casting and descriptions.');
    }
    function currentMap(existingPanel=null){
        checkExternal();
        const view=effectiveView();
        const detail=(!payload?(invalidated?pendingText:'Not executed yet.'):dirty?'STALE — execute node to refresh. Last executed Pictures shown.':'Last executed Context Prepare — re-execute after upstream changes.')+(payload?.status?'\n'+payload.status:'');
        const panel=viewMap(view.reference_map,'Director · Current Reference Map',detail,view.characters||[],[],view.references||[],editTile,existingPanel);
        const entry={panel,refresh:()=>{openEditors.delete(entry);currentMap(panel);}};
        for(const e of [...openEditors])if(!e.panel.isConnected||e.panel===panel)openEditors.delete(e);
        openEditors.add(entry);
    }
    function savedMap(){
        const shots=node.__directorSavedShotSources?.()||[];
        if(!shots.length){modal('Director · Saved Shot Reference Map').append(make('p','No connected Shot Editor found. Connect this Context Prepare to a Director Core and Shot Editor.'));return;}
        const show=shot=>{let data;try{data=JSON.parse(shot.widgets?.find(w=>w.name==='shot_analysis')?.value||'{}');}catch{data={};}
            // Old captures only contain characters and native Pictures; never
            // use current RefMods or previews to impersonate saved references.
            const chars=data.director_reference_characters||[];
            const refs=chars.filter(c=>c.refmod_visual).map(c=>({reference_id:'captured:'+c.character_id,name:c.name,role:'character',visual_active:true,assigned_slot:Number(c.character_id.slice(1)),previews:[],retention:c.retention}));
            viewMap(data.director_reference_map,'Director · Saved Shot Reference Map','Captured shot mapping only. RefMod entries indicate captured visual casting, not current source IDs or previews. Subject labels are from the captured analysis; manual prompt edits may differ.',chars,data.reference_contract?.allowed_subjects||[],refs);};
        if(shots.length===1){show(shots[0]);return;}
        const panel=modal('Director · Choose Saved Shot');for(const shot of shots){const b=make('button',`${shot.title||'Shot Editor'} #${shot.id}`);b.onclick=()=>show(shot);panel.append(b);}
    }
    // Keep native controls as the fallback; normal frontends use compact tools.
    const mapButton=button(node,'View Reference Map',()=>currentMap(),'Show last executed Picture and RefMod mapping.');
    const savedButton=button(node,'View Saved Reference Map',savedMap,'Inspect the connected Shot Editor’s captured Reference Map.');
    if(typeof directorUI!=='undefined'&&typeof node.addDOMWidget==='function'){
        const bar=directorUI.toolbar(node,'director_context_actions',[directorUI.button('reference map',()=>currentMap(),'neutral',mapButton.tooltip),directorUI.button('saved shot map',savedMap,'neutral',savedButton.tooltip)]);
        if(bar)for(const w of [mapButton,savedButton]){w.computeSize=()=>[0,-4];w.draw=()=>{};w.hidden=true;}
    }
    // Size only after all buttons exist; configure may restore an oversized size.
    renderPreviews();
    const configured=node.onConfigure;node.onConfigure=function(){const r=configured?.apply(this,arguments);hideEditorState();if(bundle){rememberInputs();invalidateReferences();}fitPreviewHeight();return r;};
    const executed=node.onExecuted;node.onExecuted=function(message){executed?.apply(this,arguments);let raw=message?.context_prepare_ui;if(Array.isArray(raw))raw=raw[0];if(!raw)return;try{payload=typeof raw==='string'?JSON.parse(raw):raw;invalidated=false;rememberInputs();
        if(payload.migrated_items&&payload.migration_source!=null&&String(state.value||'{}')===String(payload.migration_source||'{}')){
            const migrated=read();migrated._picture_schema=2;migrated._picture_items=payload.migrated_items;if(migrated._picture_options)migrated._legacy_picture_options=migrated._picture_options;delete migrated._picture_options;write(migrated,false);
        }
        dirty=read()._picture_schema!==2;if(status)status.value=(payload.audio_warning?'AUDIO REFMODS ACTIVE · ':'')+payload.status.split('\n')[0];renderPreviews();refreshEditors();app.graph?.setDirtyCanvas?.(true,true);}catch(e){if(status)status.value='Context UI error: '+String(e);}};
}
app.registerExtension({name:'obvpm.director.context-prepare.dev10',nodeCreated(n){if(isPrepare(n.comfyClass)||isPrepare(n.type))setupPrepare(n);},loadedGraphNode(n){if(isPrepare(n.comfyClass)||isPrepare(n.type)){setupPrepare(n);socketLabels(n);n._directorFitContextPreview?.();}},async beforeRegisterNodeDef(t,d){if(!isPrepare(d.name))return;const old=t.prototype.onNodeCreated;t.prototype.onNodeCreated=function(){const r=old?.apply(this,arguments);setupPrepare(this);return r;};}});
