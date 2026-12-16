// SPDX-License-Identifier: GPL-3.0-only
// Director UI, independently implemented; visual reference: Chanon's public
// OBVPM Timeline (https://github.com/chanon/comfyui-obvpm-timeline),
// h3_mctx_ui.js: themePalette / result preview toolbar.
// No runtime dependency on OBVPM and no imported Timeline code.
const colors={primary:['#21593a','#f0f6f1','#19432c'],accept:['#2e7d4f','#f0f6f1','#1f5c38'],danger:['#602928','#f6efef','#47201f'],active:['#1f4390','#e8eaee','#17336b']};
function theme(){let light=false;try{const rgb=getComputedStyle(document.body).backgroundColor.match(/[\d.]+/g)?.slice(0,3).map(Number);if(rgb?.length===3)light=rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722>128;}catch{}return {rest:'var(--comfy-input-bg,'+(light?'#dfe2e8':'#17191f')+')',text:'var(--input-text,'+(light?'#23262b':'#e8eaee')+')',edge:light?'#b4b8c0':'#101216',sub:'var(--descrip-text,'+(light?'#5c6270':'#9aa1ac')+')'};}
function styleButton(b,kind='neutral',small=false){const p=theme(), c=colors[kind]||[p.rest,p.text,p.edge];Object.assign(b.style,{background:c[0],color:c[1],border:'1px solid '+c[2],borderRadius:'4px',padding:small?'1px 6px':'2px 8px',font:small?'10px/15px sans-serif':'11px/16px sans-serif',width:'auto',maxWidth:'100%',flex:'0 0 auto',boxSizing:'border-box',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis',cursor:b.disabled?'default':'pointer',opacity:b.disabled?'.48':'1',filter:'none'});b.onmouseenter=()=>{if(!b.disabled)b.style.filter='brightness(1.13)';};b.onmouseleave=()=>{b.style.filter='none';};return b;}
function button(label,action,kind='neutral',title='',small=false){const b=document.createElement('button');b.type='button';b.textContent=label;b.title=title;styleButton(b,kind,small);b.onpointerdown=e=>e.stopPropagation();b.onclick=e=>{e.stopPropagation();if(!b.disabled)action?.();};return b;}
function enable(b,ready,kind='accept'){if(!b)return;b.disabled=!ready;styleButton(b,ready?kind:'neutral');}
// Nodes 2.0 (Vue): WidgetGrid gives every widget with a layout-size
// function an `auto` CSS grid track, regardless of its maximum height.
// Keep the frontend's original inline track definition intact; override only
// tracks containing our explicitly marked fixed-height DOM elements. No
// global frontend patches, no changes to widget state or serialization.
const fixedMarker='data-obvpm-director-fixed';
const gridMarker='data-obvpm-director-fixed-grid';
const gridSelector='[data-testid="node-widgets"]';
const fixedSelector='['+fixedMarker+']';
const gridRowsVar='--obvpm-director-grid-rows';
const gridObservers=new WeakMap();
let fixedLayoutInstalled=false;
function syncFixedGrid(grid){
    const rows=Array.from(grid.children).flatMap(section=>Array.from(section.children).filter(row=>row.hasAttribute('data-widget-name')));
    // WidgetGrid in frontend 1.59.x emits exactly one track per rendered
    // row, with `auto` or `min-content`. Unknown layouts are left alone.
    const tracks=grid.style.gridTemplateRows.trim().split(/\s+/);
    const fixed=rows.map(row=>!!row.querySelector(fixedSelector));
    if(!fixed.some(Boolean)||tracks.length!==rows.length||tracks.some(t=>t!=='auto'&&t!=='min-content')){
        if(grid.hasAttribute(gridMarker))grid.removeAttribute(gridMarker);
        if(grid.style.getPropertyValue(gridRowsVar))grid.style.removeProperty(gridRowsVar);
        return;
    }
    const corrected=tracks.map((t,i)=>fixed[i]?'min-content':t);
    const value=corrected.join(' '), mode=corrected.includes('auto')?'mixed':'compact';
    if(grid.style.getPropertyValue(gridRowsVar)!==value)grid.style.setProperty(gridRowsVar,value);
    if(grid.getAttribute(gridMarker)!==mode)grid.setAttribute(gridMarker,mode);
}
function watchFixedGrid(grid){
    if(!grid)return;
    if(!gridObservers.has(grid)){
        const observer=new MutationObserver(()=>syncFixedGrid(grid));
        observer.observe(grid,{attributes:true,attributeFilter:['style'],childList:true,subtree:false});
        gridObservers.set(grid,observer);
    }
    syncFixedGrid(grid);
}
function installFixedLayout(){
    if(fixedLayoutInstalled||typeof MutationObserver==='undefined'||!document.head||!document.body)return;
    fixedLayoutInstalled=true;
    const style=document.createElement('style');style.id='obvpm-director-fixed-layout';
    style.textContent=`${gridSelector}[${gridMarker}]{grid-template-rows:var(${gridRowsVar}) !important;}${gridSelector}[${gridMarker}="compact"]{flex:0 0 auto !important;align-content:start;}`;
    document.head.append(style);
    const scan=(element,grids)=>{
        if(element?.nodeType!==1)return;
        if(element.matches(fixedSelector))grids.add(element.closest(gridSelector));
        for(const child of element.querySelectorAll(fixedSelector))grids.add(child.closest(gridSelector));
    };
    // Shared observer catches Vue mounts, reorders and unmounts. Only watch
    // style changes on grids that have actually hosted Director controls.
    const observer=new MutationObserver(records=>{
        const grids=new Set();
        for(const record of records){
            const grid=record.target.closest?.(gridSelector);
            if(grid&&gridObservers.has(grid))grids.add(grid);
            for(const added of record.addedNodes)scan(added,grids);
        }
        for(const grid of grids)watchFixedGrid(grid);
    });
    observer.observe(document.body,{childList:true,subtree:true});
    const grids=new Set();scan(document.body,grids);for(const grid of grids)watchFixedGrid(grid);
}
function fixedLayout(element){
    if(!element?.setAttribute)return;
    element.setAttribute(fixedMarker,'');
    installFixedLayout();
    if(fixedLayoutInstalled)watchFixedGrid(element.closest(gridSelector));
}
// Fixed, non-serialized DOM row. Wrap by estimated intrinsic widths, keeping
// narrow nodes usable without imposing width or changing saved prompt height.
function toolbar(node,name,buttons,{right=false}={}){if(typeof document==='undefined'||typeof node.addDOMWidget!=='function')return null;const row=document.createElement('div');Object.assign(row.style,{display:'flex',flexWrap:'wrap',gap:'4px',alignContent:'center',alignItems:'center',justifyContent:right?'flex-end':'flex-start',width:'100%',boxSizing:'border-box',padding:'1px 6px',overflow:'hidden'});row.append(...buttons);fixedLayout(row);let lastHeight=0;const height=()=>{const available=Math.max(60,(row.closest?.(gridSelector)&&row.clientWidth?row.clientWidth-12:(node.size?.[0]||320)-18));let lines=1,used=0;for(const b of buttons){const width=Math.min(available,Math.ceil(b.offsetWidth||String(b.textContent||'').length*6.4+20));if(used&&used+4+width>available){lines++;used=0;}used+=width+(used?4:0);}const h=lines*26; if(h!==lastHeight){lastHeight=h;for(const key of ['height','min-height','max-height','--comfy-widget-height','--comfy-widget-min-height','--comfy-widget-max-height'])row.style.setProperty?.(key,h+'px','important');row.style.flex='0 0 '+h+'px';}return h;};height();let w;try{w=node.addDOMWidget(name,'director-toolbar',row,{serialize:false,hideOnZoom:true,margin:0,getMinHeight:height,getMaxHeight:height,getHeight:height});}catch(e){console.warn('[OBVPM Director] Compact toolbar unavailable',e);return null;}if(!w)return null;w.serialize=false;if(w.options)w.options.serialize=false;
    // Canvas layout treats computeSize widgets as fixed allocations (+4px
    // spacing). Never let the toolbar compete with the flexible prompt.
    // Keep the DOM layout contract too, for newer frontend renderers.
    w.computeSize=()=>[0,Math.max(0,height()-4)];
    w.computeLayoutSize=()=>{const h=height();return {minWidth:0,minHeight:h,maxHeight:h};};
    // Vue may resize the actual grid cell without asking LiteGraph to lay out
    // this widget. Recalculate only on a width change, never on a height change.
    if(typeof ResizeObserver!=='undefined'){
        let width=-1;
        const observer=new ResizeObserver(()=>{const next=row.clientWidth;if(next>0&&next!==width){width=next;height();}});
        observer.observe(row);
        const removed=w.onRemove;w.onRemove=function(){observer.disconnect();return removed?.apply(this,arguments);};
    }
    return w;}
export const directorUI={theme,styleButton,button,enable,toolbar,fixedLayout};
