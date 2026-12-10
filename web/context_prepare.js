import { app } from '../../scripts/app.js';

const PREPARE='H3DirectorContextPrepare';
const BUNDLE_PREPARE='H3DirectorContextPrepareBundle';
const isPrepare=t=>t===PREPARE||t===BUNDLE_PREPARE;
const characterName=id=>/^C[1-3]$/.test(String(id))?'Character '+String(id).slice(1):String(id||'Character');
const SHOT='H3DirectorShotState';
const make=(tag,text,style)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(style)Object.assign(e.style,style);return e;};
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
function mapText(rows){return rows.map(r=>`picture_${r.input_slot} -> <Picture ${r.picture}> | ${rowDetails(r)}`).join('\n');}
function subjectLabels(entries, predicate){
    const ids=[...new Set((entries||[]).filter(predicate).map(e=>Number(e.subject)).filter(n=>Number.isInteger(n)&&n>0))];
    return ids.map(n=>`<Subject ${n}>`).join(', ');
}
function viewMap(rows,heading,detail='',characters=[],entries=[]){
    const panel=modal(heading);
    if(detail)panel.append(make('div',detail,{whiteSpace:'pre-wrap',color:'#e4c18c'}));
    panel.append(make('p','H3 skips empty native image inputs. Use the actual <Picture N> labels shown here, not the physical socket numbers. Match the native H3 inputs and their order.'));
    for(const c of characters)panel.append(make('div',`${characterName(c.character_id)}${subjectLabels(entries,e=>e.character_id===c.character_id)?' → '+subjectLabels(entries,e=>e.character_id===c.character_id):''} · ${c.name} · ${c.refmod_visual?'Visual RefMod active':'Picture-only'} · ${retentionTitle(c.retention)} · ${c.pictures.map(p=>`<Picture ${p.picture}>`).join(', ')||'No native Pictures'}`));
    if(!Array.isArray(rows)){panel.append(make('p','No captured Reference Map. Execute Context Prepare first or use a shot generated with dev06.'));return;}
    if(!rows.length)panel.append(make('p','No native Picture references in this context.'));
    for(const r of rows){
        const line=make('div',undefined,{display:'flex',alignItems:'center',gap:'10px',borderTop:'1px solid #555',paddingTop:'8px'});
        if(r.preview){const i=make('img',undefined,{width:'90px',height:'76px',objectFit:'contain',background:'#151515'});i.src=r.preview;line.append(i);}
        const body=make('div',undefined,{flex:'1'});body.append(make('strong',`picture_${r.input_slot} → <Picture ${r.picture}>${subjectLabels(entries,e=>(e.source_pictures||[]).includes(r.picture))?' → '+subjectLabels(entries,e=>(e.source_pictures||[]).includes(r.picture)):''}`),make('div',`${rowDetails(r)}${r.from?` · ${r.from.join('×')} → ${r.to.join('×')}`:''}`,{opacity:'.8'}));
        const c=make('button','Copy label');c.onclick=()=>copy(`<Picture ${r.picture}>`);line.append(body,c);panel.append(line);
    }
    const all=make('button','Copy Reference Map');all.onclick=()=>copy(mapText(rows));panel.append(all);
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
    state.computeSize=()=>[0,-4];if(state.inputEl)state.inputEl.style.display='none';
    let payload=null,dirty=true,previewPanel=null,previewWidget=null;
    const status=node.addWidget('text','Context Status','IDLE · Execute node',null,{serialize:false,readOnly:true});if(status){status.disabled=true;status.tooltip='Last executed reference context; execute Prepare again after edits or source changes.';status.options={...(status.options||{}),tooltip:status.tooltip};}
    const mark=()=>{dirty=true;if(status)status.value='EDITED · Execute node to refresh';renderPreviews();node.graph?.change?.();app.graph?.setDirtyCanvas?.(true,true);};
    const read=()=>{try{const x=JSON.parse(state.value||'{}');return x&&typeof x==='object'&&!Array.isArray(x)?x:{};}catch{return {};}};
    const write=(s,semantic=true)=>{state.value=JSON.stringify(s);state.callback?.(state.value);if(semantic)mark();else{renderPreviews();node.graph?.change?.();app.graph?.setDirtyCanvas?.(true,true);}};
    const previewIndex=(r)=>{const saved=read()._preview_selection?.[r.reference_id];const frames=r.previews||[];const i=saved&&saved.fingerprint===r.fingerprints?.visual?frames.findIndex(x=>x.index===saved.index):-1;return i>=0?i:0;};
    const previewHeight=()=>previewPanel?Number(previewPanel.dataset.h||26):26;
    if(typeof node.addDOMWidget==='function'){
        previewPanel=make('div',undefined,{boxSizing:'border-box',padding:'2px 6px',width:'100%',overflow:'hidden',display:'flex',flexDirection:'column',gap:'4px'});
        previewPanel.dataset.h='26';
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
        const refs=payload?.references||[], rows=payload?.reference_map||[], chars=payload?.characters||[];
        const tiles=[];
        for(const c of chars){
            const n=Number(String(c.character_id).slice(1)), r=refs.find(x=>x.assigned_slot===n&&!x.picture_only&&x.visual_active);
            const ordinary=rows.find(x=>x.character_slot===n);
            const src=r?.previews?.[previewIndex(r)]?.src||ordinary?.preview;
            const editable=r||refs.find(x=>x.assigned_slot===n&&x.picture_only);
            tiles.push({name:c.name,group:characterName(c.character_id),detail:(c.refmod_visual?'RefMod · ':'')+(c.pictures||[]).map(x=>`<Picture ${x.picture}>`).join(', '),src,ref:editable?.reference_id});
        }
        const grouped=new Map();
        for(const r of rows.filter(x=>!x.character_slot)){
            const group=r.target||'auto';const k=/^P[1-3]$/.test(group)||group==='scenery'?group:r.reference_key||String(r.input_slot);
            if(!grouped.has(k)){const tile={name:r.label||targetTitle(group),group:targetTitle(group),detail:roleTitle(r.purpose||r.role),src:r.preview,slot:r.input_slot,count:1};grouped.set(k,tile);tiles.push(tile);}
            else {const tile=grouped.get(k);tile.count++;tile.detail=tile.count+' Pictures';}
        }
        previewPanel.append(make('div',!payload?'Reference Map · Execute node':`${payload.reference_source||'References'} · ${dirty?'STALE / re-execute':'Last executed'} · ${rows.length} pictures`,{fontSize:'11px',color:dirty?'#e4c18c':'var(--input-text,#ddd)',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis'}));
        const grid=make('div',undefined,{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))',gap:'4px'});
        for(const t of tiles){
            const cell=make('button',undefined,{minWidth:'0',padding:'3px',background:'#242424',color:'#ddd',border:'1px solid #555',borderRadius:'4px',display:'flex',flexDirection:'column',alignItems:'center',height:'112px',overflow:'hidden',cursor:'pointer'});
            cell.type='button';cell.title=`${t.group} · ${t.name} · ${t.detail} — Edit Context`;
            const title=make('div',`${t.group} · ${t.name}`,{fontSize:'10px',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis',width:'100%'});
            if(t.src){const img=make('img',undefined,{height:'70px',width:'100%',objectFit:'contain',background:'#151515'});img.src=t.src;cell.append(title,img);}else cell.append(title,make('div','No preview',{height:'70px',paddingTop:'20px',fontSize:'11px',color:'#aaa'}));
            cell.append(make('div',t.detail||'No native Pictures',{fontSize:'10px',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis',width:'100%'}));
            cell.onpointerdown=e=>e.stopPropagation();cell.onclick=e=>{e.stopPropagation();if(t.ref&& !t.ref.startsWith('picture_character_'))openRefMods(t.ref);else openPictures(t.slot);};grid.append(cell);
        }
        previewPanel.append(grid);
        const h=26+Math.ceil(tiles.length/2)*116;previewPanel.dataset.h=String(h);
        // A fixed-height DOM widget: the frontend's computeSize already includes
        // this height. Never add a delta to the persisted node size after reload.
        for(const name of ['height','min-height','max-height','--comfy-widget-height','--comfy-widget-min-height','--comfy-widget-max-height'])previewPanel.style.setProperty(name,h+'px');
        previewPanel.style.flex='0 0 '+h+'px';
        fitPreviewHeight();
        node.setDirtyCanvas?.(true,true);
    }
    // Wiring changes invalidate the last executed mapping. Upstream image changes
    // cannot always be seen locally; the modal always identifies its execution state.
    const changed=node.onConnectionsChange;node.onConnectionsChange=function(){const r=changed?.apply(this,arguments);mark();return r;};
    const toggle=node.widgets?.find(w=>w.name==='use_refmods');if(toggle){const old=toggle.callback;toggle.callback=function(){const r=old?.apply(this,arguments);mark();return r;};}
    function openRefMods(selectedReference){
        const panel=modal('Director · Edit RefMods');
        if(!payload){panel.append(make('p','Connect references and Execute node first. No LLM is required.'));return;}
        panel.append(make('p','RefMods and Pictures use the same Character targets. Assign each visual RefMod independently.')); 
        if(payload.audio_warning)panel.append(make('div',payload.audio_warning,{color:'#ffd28d',whiteSpace:'pre-wrap'}));
        const refs=payload.references||[];
        const visibleRefs=refs.filter(r=>!r.picture_only);if(!visibleRefs.length){panel.append(make('p','No RefMods connected.'));return;}
        const pick=select(visibleRefs.map(r=>[r.reference_id,`${r.name}${r.assigned_slot?' · Character '+r.assigned_slot:''}${r.picture_only?(r.assigned_slot?' · Picture-only':' · Inactive Picture-only slot'):(r.visual_active?' · RefMod (visual)':' · RefMod (no active visual)')}`]),selectedReference||visibleRefs[0]?.reference_id);pick.title='Choose a reference to edit; assign a RefMod using Assign RefMod to Character below.';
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
            const reset=make('button','Reset selected reference');reset.onclick=()=>{const s=read();delete s[r.reference_id];if(s._preview_selection)delete s._preview_selection[r.reference_id];r.override_applied=false;write(s);r.name=r.original_name;r.director_description=r.original_description;r.role=r.default_role;r.character_slot=r.picture_only?r.reference_id.slice(-1):'auto';r.retention='auto';renderRef();};refbox.append(reset);
        }
        pick.onchange=renderRef;renderRef();
        panel.append(make('p','Changes are saved in the node. Execute node to refresh context.'));
    }
    function openPictures(selectedSlot){
        const panel=modal('Director · Edit Picture References');
        if(!payload){panel.append(make('p','Connect references and Execute node first. No LLM is required.'));return;}
        const rows=payload.reference_map||[];
        if(read()._picture_schema!==2){panel.append(make('p','Legacy assignments have not been migrated yet. Execute node again before editing Pictures.'));return;}
        panel.append(make('p',`${rows.length} Pictures · Assign target, purpose and retention independently. Auto leaves classification to Pass #1.`));
        if(!rows.length){panel.append(make('p','No Pictures connected.'));return;}
        if(dirty)panel.append(make('p','Showing last executed Pictures. Execute node after changing upstream images.',{color:'#e4c18c'}));
        const reset=make('button','Set all displayed Pictures to Auto');
        const list=make('div',undefined,{display:'flex',flexDirection:'column',gap:'8px'});
        const names=make('div',undefined,{display:'flex',flexDirection:'column',gap:'6px'});
        function renderNames(){
            names.replaceChildren();const st=read();const targetsInUse=new Set(rows.map(r=>(st._picture_items?.[r.reference_key]||r.editor_options||{}).target));
            for(const n of [1,2,3]){
                if(!targetsInUse.has('C'+n))continue;
                if((payload.references||[]).some(r=>!r.picture_only&&r.assigned_slot===n&&r.visual_active))continue;
                const key='picture_character_'+n,r=(payload.references||[]).find(x=>x.reference_id===key),saved=st[key]||{};
                const name=input(saved.name??r?.name??'Character '+n,'Director name');
                const description=input(saved.description??r?.director_description,'Optional character description');
                const retain=select(retentionOptions,saved.retention??r?.retention??'auto');
                const row=make('div',undefined,{display:'grid',gridTemplateColumns:'minmax(0,1fr) minmax(0,2fr) minmax(0,1fr)',gap:'6px'});
                row.append(label('Character '+n+' name',name),label('Identity description',description),label('Subject retention',retain));names.append(row);
                const save=()=>{const s=read();s[key]={...(s[key]||{}),name:name.value,description:description.value,retention:retain.value};write(s);};name.oninput=save;description.oninput=save;retain.onchange=save;
            }
        }
        function renderRows(){
            list.replaceChildren();
            for(const r of rows){
                const opts=read()._picture_items?.[r.reference_key]||r.editor_options||{target:'auto',purpose:'auto',retention:'auto'};
                const line=make('div',undefined,{display:'flex',alignItems:'flex-start',gap:'10px',borderTop:'1px solid #555',paddingTop:'8px'});
                if(selectedSlot===r.input_slot)line.style.outline='1px solid #85bde5';
                const thumb=make('img',undefined,{width:'96px',height:'96px',flex:'0 0 96px',objectFit:'contain',background:'#151515',cursor:'zoom-in'});if(r.preview)thumb.src=r.preview;thumb.title='Preview';thumb.onclick=()=>{const p=modal('Picture preview');const img=make('img',undefined,{width:'100%',maxHeight:'75vh',objectFit:'contain'});if(r.preview)img.src=r.preview;p.append(img);};line.append(thumb);
                const controls=make('div',undefined,{flex:'1',minWidth:'0',display:'flex',flexDirection:'column',gap:'5px'});
                const choices=make('div',undefined,{display:'grid',gridTemplateColumns:'repeat(3,minmax(0,1fr))',gap:'6px'});
                const target=select(targets.map(([v,title])=>{const c=(payload.characters||[]).find(x=>x.character_id===v&&!x.name_is_placeholder);return [v,c?title+' — '+c.name:title];}),opts.target||'auto');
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
                target.onchange=()=>{purpose.replaceChildren();for(const x of purposeOptions(target.value)){const o=make('option',roleTitle(x));o.value=x;purpose.append(o);}purpose.value=purposeOptions(target.value)[0];store();renderNames();};purpose.onchange=store;retention.onchange=store;hint.oninput=store;timing.onchange=store;percent.oninput=store;
                updateFrame();line.append(controls);list.append(line);
            }
            renderNames();
        }
        reset.onclick=()=>{if(typeof window!=='undefined'&&window.confirm&&!window.confirm('Reset target, purpose, retention and hint for all displayed Pictures?'))return;const s=read();s._picture_schema=2;s._picture_items??={};delete s._picture_options;for(const r of rows)s._picture_items[r.reference_key]={target:'auto',purpose:'auto',retention:'auto',label:''};write(s);renderRows();};
        panel.append(reset,list,names,make('p','Changes are saved in the node. Execute node to refresh prepared context and Reference Map.'));renderRows();
    }
    button(node,'Edit Pictures',()=>openPictures(),'Execute Prepare first; assign Picture roles, purposes, hints and retention. Execute again to refresh the Reference Map.');
    button(node,'Edit RefMods',()=>openRefMods(),'Execute Prepare first; edit visual RefMod casting, descriptions and previews. Native weights are unchanged.');
    button(node,'View Reference Map',()=>viewMap(payload?.reference_map,'Director · Current Reference Map',(!payload?'Not executed yet.':dirty?'STALE — execute node to refresh. Last executed map shown.':'Last executed Context Prepare — re-execute after upstream changes.')+(payload?.status?'\n'+payload.status:''),payload?.characters||[]),'Show the last executed mapping from physical slots to native Picture labels; re-execute after input or editor changes.');
    // Size only after all buttons exist; configure may restore an oversized size.
    renderPreviews();
    const configured=node.onConfigure;node.onConfigure=function(){const r=configured?.apply(this,arguments);fitPreviewHeight();return r;};
    const executed=node.onExecuted;node.onExecuted=function(message){executed?.apply(this,arguments);let raw=message?.context_prepare_ui;if(Array.isArray(raw))raw=raw[0];if(!raw)return;try{payload=typeof raw==='string'?JSON.parse(raw):raw;
        if(payload.migrated_items&&payload.migration_source!=null&&String(state.value||'{}')===String(payload.migration_source||'{}')){
            const migrated=read();migrated._picture_schema=2;migrated._picture_items=payload.migrated_items;if(migrated._picture_options)migrated._legacy_picture_options=migrated._picture_options;delete migrated._picture_options;write(migrated,false);
        }
        dirty=read()._picture_schema!==2;if(status)status.value=(payload.audio_warning?'AUDIO REFMODS ACTIVE · ':'')+payload.status.split('\n')[0];renderPreviews();app.graph?.setDirtyCanvas?.(true,true);}catch(e){if(status)status.value='Context UI error: '+String(e);}};
}
function setupShot(node){
    if(node._contextMap06||!node.addWidget)return;node._contextMap06=true;
    button(node,'View Saved Reference Map',()=>{
        let data;try{data=JSON.parse(node.widgets?.find(w=>w.name==='shot_analysis')?.value||'{}');}catch{data={};}
        const rows=data.director_reference_map;
        viewMap(rows,'Director · Saved Shot Reference Map','Materialized shot mapping only. Subject labels are from the captured analysis contract; manual prompt edits may differ. Current Context Prepare inputs may differ.',data.director_reference_characters||[],data.reference_contract?.allowed_subjects||[]);
    },'Inspect the captured shot Reference Map; it may differ from the current Prepare inputs.');
}
app.registerExtension({name:'obvpm.director.context-prepare.dev10',nodeCreated(n){if(isPrepare(n.comfyClass)||isPrepare(n.type))setupPrepare(n);if(n.comfyClass===SHOT||n.type===SHOT)setupShot(n);},loadedGraphNode(n){if(isPrepare(n.comfyClass)||isPrepare(n.type)){setupPrepare(n);socketLabels(n);n._directorFitContextPreview?.();}if(n.comfyClass===SHOT||n.type===SHOT)setupShot(n);},async beforeRegisterNodeDef(t,d){if(!isPrepare(d.name)&&d.name!==SHOT)return;const old=t.prototype.onNodeCreated;t.prototype.onNodeCreated=function(){const r=old?.apply(this,arguments);if(isPrepare(d.name))setupPrepare(this);else setupShot(this);return r;};}});
