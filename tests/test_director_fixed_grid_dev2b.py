"""Chromium regression using the frontend 1.59.x WidgetGrid structure.
Run explicitly with playwright installed, e.g. python tests/test_director_fixed_grid_dev2b.py.
This reproduces CSS grid allocation, not an entire ComfyUI installation.
"""
from pathlib import Path
import os
import shutil

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'web/director_ui.js').read_text().replace('export const directorUI=', 'window.directorUI=')
HTML = '''<style>
*{box-sizing:border-box} .node{display:flex;flex-direction:column;width:460px;height:340px;border:1px solid black;}
[data-testid="node-widgets"]{display:grid;grid-template-columns:min-content minmax(80px,min-content) minmax(125px,1fr);gap:4px;padding-right:12px;}
.section{display:grid;grid-template-columns:subgrid;grid-template-rows:subgrid;grid-column:1/-1;}
[data-widget-name]{display:grid;grid-template-columns:subgrid;grid-column:1/-1;align-items:stretch;}
.slot{width:12px}.app{display:grid;grid-template-columns:subgrid;grid-column:span 2;}
.content{grid-column:span 2;display:flex;flex-direction:column}.content>*{flex:1;}
textarea{width:100%;height:100%;min-height:100px;resize:none;} .fixed{height:42px;min-height:42px;max-height:42px;}
</style><body></body>'''
SCRIPT = '''() => {
function grid(id, names, tracks, h=340) {
  const node=document.createElement('div');node.className='node';node.id=id;node.style.height=h+'px';
  const grid=document.createElement('div');grid.dataset.testid='node-widgets';grid.style.gridTemplateRows=tracks;grid.style.flex='1';
  for(const name of names){const section=document.createElement('div');section.className='section';section.style.gridRow='span 1';
    const row=document.createElement('div');row.dataset.widgetName=name;
    const slot=document.createElement('div');slot.className='slot';const app=document.createElement('div');app.className='app';const content=document.createElement('div');content.className='content';app.append(content);row.append(slot,app);section.append(row);grid.append(section);
    if(name==='prompt'){const t=document.createElement('textarea');content.append(t);}else{const e=document.createElement('div');e.style.height='20px';e.textContent=name;content.append(e);}
  } node.append(grid);document.body.append(node);return grid;
}
window.makeGrid=grid;
window.content=(g,n)=>g.querySelector(`[data-widget-name="${n}"] .content`);
window.track=(g,n)=>g.querySelector(`[data-widget-name="${n}"]`).getBoundingClientRect().height;
window.shot=grid('shot',['actions','status','prompt'],'auto min-content auto');
window.other=grid('other',['actions','prompt'],'auto auto');
window.mountToolbar=(g,n,labels,right=false)=>{const w={size:[460,340],addDOMWidget(name,type,element,options){content(g,n).replaceChildren(element);return {name,element,options};}};return directorUI.toolbar(w,n,labels.map(x=>directorUI.button(x,()=>{})),{right});};
}'''

def main():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        executable = os.environ.get('CHROMIUM_PATH') or shutil.which('chromium') or shutil.which('chromium-browser')
        browser = p.chromium.launch(executable_path=executable, args=['--no-sandbox'])
        page = browser.new_page()
        page.set_content(HTML)
        page.evaluate(SCRIPT)
        # Unmodified CSS grid: both auto tracks share spare height, like the screenshot.
        baseline = page.evaluate("track(shot,'actions')")
        assert baseline > 60, baseline
        page.add_script_tag(content=JS)
        page.evaluate("window.toolbar=mountToolbar(shot,'actions',['DIRECT','APPLY'])")
        page.wait_for_function("shot.hasAttribute('data-obvpm-director-fixed-grid')")
        before = page.evaluate("[track(shot,'actions'),track(shot,'prompt'),track(other,'actions')]")
        assert before[0] <= 30, before
        page.evaluate("document.querySelector('#shot').style.height='700px'")
        after = page.evaluate("[track(shot,'actions'),track(shot,'prompt'),track(other,'actions')]")
        assert abs(after[0]-before[0]) < 1 and after[1]-before[1] > 350 and after[2]==before[2], (before,after)
        # Vue may rewrite its inline style; the targeted correction persists.
        page.evaluate("shot.style.gridTemplateRows='auto min-content auto'")
        assert page.evaluate("track(shot,'actions')") <= 30
        page.evaluate("window.core=makeGrid('core',['readout','actions','reset'],'auto auto auto',400);const r=content(core,'readout').firstChild;r.className='fixed';directorUI.fixedLayout(r);mountToolbar(core,'actions',['direction','status']);mountToolbar(core,'reset',['reset director context'],true)")
        page.wait_for_function("core.getAttribute('data-obvpm-director-fixed-grid')==='compact'")
        heights = page.evaluate("['readout','actions','reset'].map(n=>track(core,n))")
        assert heights[0] == 42 and all(h<=30 for h in heights[1:]), heights
        page.evaluate("window.historyGrid=makeGrid('history',['direction','actions','delete','status'],'auto auto auto min-content',400);content(historyGrid,'direction').replaceChildren(document.createElement('textarea'));mountToolbar(historyGrid,'actions',['◀ Previous','Next ▶','Save','Export History','Import History']);mountToolbar(historyGrid,'delete',['Delete'],true)")
        page.wait_for_function("historyGrid.getAttribute('data-obvpm-director-fixed-grid')==='mixed'")
        assert page.evaluate("track(historyGrid,'actions')") <= 30
        assert page.evaluate("track(historyGrid,'delete')") <= 30
        # Width-driven wrap in a genuinely rendered Vue-shaped grid.
        page.evaluate("document.querySelector('#history').style.width='260px'")
        page.wait_for_function("track(historyGrid,'actions')>30")
        wrapped = page.evaluate("track(historyGrid,'actions')")
        assert 40 <= wrapped <= 90, wrapped
        page.evaluate("document.querySelector('#history').style.width='460px'")
        page.wait_for_function("track(historyGrid,'actions')<=30")
        # Remove fixed controls, then remount: no stale grid override or other node effect.
        page.evaluate("content(shot,'actions').replaceChildren(document.createElement('div'))")
        page.wait_for_function("!shot.hasAttribute('data-obvpm-director-fixed-grid')")
        page.evaluate("mountToolbar(shot,'actions',['DIRECT','APPLY'])")
        page.wait_for_function("shot.hasAttribute('data-obvpm-director-fixed-grid')")
        assert page.evaluate("track(shot,'actions')") <= 30
        assert page.evaluate("!other.hasAttribute('data-obvpm-director-fixed-grid')")
        # Exercise the actual history extension's creation path, not just a
        # handwritten list of buttons in the layout fixture.
        history_js = (ROOT / 'web/request_builder_history.js').read_text()
        history_js = '\n'.join(line for line in history_js.splitlines() if not line.startswith('import '))
        page.add_script_tag(content="window.app={graph:{change(){},setDirtyCanvas(){}},registerExtension(e){window.historyExt=e;}};" + history_js)
        page.evaluate("""() => {
          window.builder={type:'H3DirectorContextRequestBuilderBundle',size:[460,400],properties:{},widgets:[{name:'direction',value:'Test scene'}],addWidget(type,name,value,callback,options){const w={type,name,value,callback,options};this.widgets.push(w);return w;},addDOMWidget(name,type,element,options){const w={name,type,element,options};this.widgets.push(w);return w;},setDirtyCanvas(){}};
          historyExt.nodeCreated(builder);
        }""")
        assert page.evaluate("builder.widgets.find(w=>w.name==='director_history_actions').element.textContent") == '◀ PreviousNext ▶SaveExport HistoryImport History'
        assert page.evaluate("builder.widgets.find(w=>w.name==='director_history_delete').element.textContent") == 'Delete'
        assert page.evaluate("builder.widgets.find(w=>w.name==='director_history_delete').element.style.justifyContent") == 'flex-end'
        page.evaluate("builder.widgets.find(w=>w.name==='director_history_actions').element.children[2].click()")
        assert page.evaluate("builder.properties.director_request_history_v1.length") == 1
        browser.close()
        print(f'PASS Chromium: old toolbar {baseline:.0f}px, fixed {before[0]:.0f}px at both heights; prompt +{after[1]-before[1]:.0f}px; core {heights}; history wraps {wrapped:.0f}px; unmount/remount and scope')

if __name__ == '__main__':
    main()
