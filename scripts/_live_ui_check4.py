import os, json
from playwright.sync_api import sync_playwright
root = r"D:\Yantra3loka LLP\Training\Week 5 (1 December to 5 December)\GraphRAG"
shots = os.path.join(root, "reports", "compliance", "screenshots")
base="http://127.0.0.1:8501"
def shot(page,name): page.screenshot(path=os.path.join(shots,name), full_page=False); print('SHOT',name)
def click_radio(page,name): page.locator("label").filter(has_text=name).first.click(force=True, timeout=8000); page.wait_for_timeout(2000)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", headless=True)
    context=browser.new_context(viewport={"width":1600,"height":1000})
    page=context.new_page()
    page.goto(base,timeout=30000,wait_until='domcontentloaded'); page.wait_for_timeout(4000)
    # go to knowledge graph page (has last graph)
    click_radio(page,'Knowledge Graph')
    page.wait_for_timeout(4000)
    shot(page,'07c_knowledge_graph_page.png')
    frame=None
    for f in page.frames:
        try:
            if f.locator('#graph').count()>0: frame=f; break
        except: pass
    print('FRAME', bool(frame))
    if frame:
        info=frame.evaluate("""()=>{
            const c=document.querySelector('#graph canvas');
            let webgl=false; if(c){try{webgl=!!(c.getContext('webgl2')||c.getContext('webgl'));}catch(e){}}
            const r=c?c.getBoundingClientRect():null;
            return {hasCanvas:!!c, webgl, w:c?.width,h:c?.height, clientW:c?.clientWidth, clientH:c?.clientHeight, rect:r?{x:r.x,y:r.y,w:r.width,h:r.height}:null, count:document.getElementById('count')?.innerText, status:document.getElementById('status')?.innerText, err:document.getElementById('webglError')?.classList.contains('visible')};
        }""")
        print('INFO', json.dumps(info))
        # if canvas exists but zero-sized, inspect CSS
        diag=frame.evaluate("""()=>{
            const g=document.getElementById('graph');
            const c=document.querySelector('#graph canvas');
            const s=g?getComputedStyle(g):null;
            return {graphW:g?.clientWidth, graphH:g?.clientHeight, display:s?.display, vis:s?.visibility, opacity:s?.opacity, canvasDisplay:c?getComputedStyle(c).display:null, canvasVis:c?getComputedStyle(c).visibility:null};
        }""")
        print('DIAG', json.dumps(diag))
        # click by position on frame
        box=frame.locator('#graph').bounding_box()
        print('GRAPH_BOX', box)
        if box and box['width']>100:
            frame.locator('#graph').click(position={'x':box['width']*0.5,'y':box['height']*0.5})
            frame.wait_for_timeout(1500)
            sel=frame.evaluate("""()=>{const p=document.getElementById('panel'); const d=document.getElementById('details'); return {v:p.classList.contains('visible'),t:(d.innerText||'').slice(0,400)};}""")
            print('SEL', json.dumps(sel, ensure_ascii=False)[:800])
            shot(page,'07d_graph_page_node_click.png')
            # drag
            frame.locator('#graph').drag_to(frame.locator('#graph'), source_position={'x':box['width']*0.3,'y':box['height']*0.5}, target_position={'x':box['width']*0.7,'y':box['height']*0.45})
            frame.wait_for_timeout(800)
            shot(page,'07e_graph_page_rotated.png')
    context.close(); browser.close(); print('DONE')
