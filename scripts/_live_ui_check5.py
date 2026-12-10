import os, json
from playwright.sync_api import sync_playwright
root=r"D:\Yantra3loka LLP\Training\Week 5 (1 December to 5 December)\GraphRAG"
shots=os.path.join(root,"reports","compliance","screenshots"); os.makedirs(shots,exist_ok=True)
base="http://127.0.0.1:8501"
def shot(page,name): page.screenshot(path=os.path.join(shots,name), full_page=False); print('SHOT',name)
def click_radio(page,name): page.locator("label").filter(has_text=name).first.click(force=True, timeout=8000); page.wait_for_timeout(2200)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", headless=True)
    context=browser.new_context(viewport={"width":1600,"height":1000})
    page=context.new_page()
    errs=[]; page.on("pageerror", lambda e: errs.append(str(e)[:500]))
    page.goto(base,timeout=30000,wait_until='domcontentloaded'); page.wait_for_timeout(4000)
    # run query
    click_radio(page,'New Research')
    ta=page.locator('textarea').first
    ta.fill("What is the relationship between obesity, insulin resistance, inflammation and type 2 diabetes?")
    page.get_by_role("button", name="Retrieve evidence").click(timeout=8000)
    for i in range(70):
        page.wait_for_timeout(3000)
        body=page.inner_text('body')
        if "Research brief" in body or "Unable to complete" in body:
            print('RESULT_READY',i*3); break
        if i%10==0: print('waiting',i*3)
    shot(page,'F1_research_answer.png')
    body=page.inner_text('body')
    for k in ["Research brief","Retrieved passages","Verified citations","Unable to complete","Verified PMID references"]:
        print('HAS',k,k in body)
    # sources
    page.get_by_role('tab', name='Sources').click(timeout=5000); page.wait_for_timeout(2000)
    shot(page,'F2_sources.png')
    # graph tab
    page.get_by_role('tab', name='Knowledge graph').click(timeout=5000); page.wait_for_timeout(5000)
    shot(page,'F3_graph_tab.png')
    frame=None
    for f in page.frames:
        try:
            if f.locator('#graph').count()>0: frame=f; break
        except: pass
    print('FRAME', bool(frame))
    if frame:
        info=frame.evaluate("""()=>{
            const c=document.querySelector('#graph canvas'); let webgl=false; if(c){try{webgl=!!(c.getContext('webgl2')||c.getContext('webgl'));}catch(e){}}
            const r=c?c.getBoundingClientRect():null;
            return {hasCanvas:!!c,webgl,w:c?.width,h:c?.height,cw:c?.clientWidth,ch:c?.clientHeight,rect:r?{w:r.width,h:r.height}:null,count:document.getElementById('count')?.innerText,status:document.getElementById('status')?.innerText,err:document.getElementById('webglError')?.classList.contains('visible'), legend:document.getElementById('legend')?.innerText?.slice(0,120)};
        }""")
        print('GRAPH', json.dumps(info, ensure_ascii=False))
        box=frame.locator('#graph').bounding_box()
        print('BOX', box)
        if box and box['width']>100:
            frame.locator('#graph').click(position={'x':box['width']*0.5,'y':box['height']*0.45}); page.wait_for_timeout(1500)
            sel=frame.evaluate("""()=>{const p=document.getElementById('panel');const d=document.getElementById('details');return {v:p.classList.contains('visible'),t:(d.innerText||'').slice(0,500)};}""")
            print('SELECTED', json.dumps(sel, ensure_ascii=False)[:900])
            shot(page,'F4_graph_selected_node.png')
            # rotate
            frame.locator('#graph').drag_to(frame.locator('#graph'), source_position={'x':box['width']*0.3,'y':box['height']*0.5}, target_position={'x':box['width']*0.75,'y':box['height']*0.45})
            page.wait_for_timeout(800); shot(page,'F5_graph_rotated.png')
            # filter
            frame.locator('#nodeFilter').select_option('Disease'); page.wait_for_timeout(800)
            print('FILTER', frame.evaluate("()=>document.getElementById('count').innerText"))
            shot(page,'F6_graph_filtered.png')
            frame.locator('#nodeFilter').select_option('All'); page.wait_for_timeout(400)
            frame.locator('#rotate').click(timeout=2000); page.wait_for_timeout(300)
            print('ROTATE', frame.evaluate("()=>document.getElementById('rotate').innerText"))
            frame.locator('#fit').click(timeout=2000); frame.locator('#reset').click(timeout=2000); page.wait_for_timeout(300)
            frame.locator('#search').fill('diabetes'); frame.locator('#focus').click(timeout=2000); page.wait_for_timeout(800)
            sel2=frame.evaluate("""()=>{const p=document.getElementById('panel');return {v:p.classList.contains('visible'),t:document.getElementById('details').innerText.slice(0,250)};}""")
            print('SEARCH_SELECT', json.dumps(sel2, ensure_ascii=False)[:500])
    # knowledge graph page
    click_radio(page,'Knowledge Graph'); page.wait_for_timeout(4000); shot(page,'F7_knowledge_graph_page.png')
    frame2=None
    for f in page.frames:
        try:
            if f.locator('#graph').count()>0: frame2=f; break
        except: pass
    if frame2:
        info2=frame2.evaluate("""()=>{const c=document.querySelector('#graph canvas');const r=c?c.getBoundingClientRect():null;return {hasCanvas:!!c,w:c?.width,h:c?.height,rect:r?{w:r.width,h:r.height}:null,count:document.getElementById('count')?.innerText,status:document.getElementById('status')?.innerText};}""")
        print('GRAPH_PAGE', json.dumps(info2))
    # evaluation / system status
    click_radio(page,'Evaluation Dashboard'); page.wait_for_timeout(2500); shot(page,'F8_evaluation.png')
    click_radio(page,'System Status'); page.wait_for_timeout(2500); shot(page,'F9_system_status.png')
    click_radio(page,'Dataset Explorer'); page.wait_for_timeout(2500); shot(page,'F10_dataset.png')
    click_radio(page,'Settings'); page.wait_for_timeout(2000); shot(page,'F11_settings.png')
    print('PAGE_ERRORS',len(errs))
    for e in errs[:8]: print(' PE',e[:250])
    context.close(); browser.close(); print('DONE')
