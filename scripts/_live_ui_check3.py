import os, json, time, traceback
from playwright.sync_api import sync_playwright
root = r"D:\Yantra3loka LLP\Training\Week 5 (1 December to 5 December)\GraphRAG"
shots = os.path.join(root, "reports", "compliance", "screenshots")
base = "http://127.0.0.1:8501"
def shot(page, name):
    page.screenshot(path=os.path.join(shots,name), full_page=False); print("SHOT", name)
def click_radio(page, name):
    page.locator("label").filter(has_text=name).first.click(force=True, timeout=8000); page.wait_for_timeout(2500)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", headless=True)
    context = browser.new_context(viewport={"width":1600,"height":1000})
    page = context.new_page()
    errs=[]; reqfails=[]
    page.on("pageerror", lambda e: errs.append(str(e)[:500]))
    page.on("requestfailed", lambda r: reqfails.append(f"{r.url[:180]}::{r.failure}"))
    page.goto(base, timeout=30000, wait_until="domcontentloaded"); page.wait_for_timeout(4000)
    click_radio(page, "New Research")
    ta = page.locator('textarea').first
    ta.fill("What is the relationship between obesity, insulin resistance, inflammation and type 2 diabetes?")
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Retrieve evidence").click(timeout=8000)
    done=False
    for i in range(70):
        page.wait_for_timeout(3000)
        body = page.inner_text("body")
        if "Research brief" in body or "Unable to complete" in body:
            done=True; print("RESULT_READY", i*3); break
        if i%5==0: print("waiting", i*3)
    shot(page, "02b_research_result_after_fix.png")
    body = page.inner_text("body")
    for k in ["Research brief","Retrieved passages","Verified citations","Sources","Knowledge graph","Reasoning & retrieval","Unable to complete","Verified PMID references"]:
        print("HAS",k,"=>",k in body)
    # sources
    try:
        page.get_by_role("tab", name="Sources").click(timeout=5000); page.wait_for_timeout(2000)
        shot(page, "03b_sources_tab.png"); print("SOURCES_OK")
    except Exception as e:
        print("SOURCES_ERR", str(e)[:200])
    # graph
    try:
        page.get_by_role("tab", name="Knowledge graph").click(timeout=5000); page.wait_for_timeout(5000)
        shot(page, "04b_knowledge_graph_tab.png"); print("GRAPH_TAB_OK")
    except Exception as e:
        print("GRAPH_TAB_ERR", str(e)[:200])
    graph_frame=None
    for f in page.frames:
        try:
            if f.locator('#graph').count()>0: graph_frame=f; break
        except: pass
    if graph_frame:
        graph_frame.wait_for_timeout(3000)
        info = graph_frame.evaluate("""() => {
            const canvas=document.querySelector('#graph canvas');
            let webgl=false; if(canvas){try{webgl=!!(canvas.getContext('webgl2')||canvas.getContext('webgl'));}catch(e){}}
            const err=document.getElementById('webglError');
            return {hasCanvas:!!canvas, webgl, count:document.getElementById('count')?.innerText||'', status:document.getElementById('status')?.innerText||'', webglErrorVisible:err?err.classList.contains('visible'):null, canvasW:canvas?.width||0, canvasH:canvas?.height||0, legend:document.getElementById('legend')?.innerText||''};
        }""")
        print("GRAPH_INFO", json.dumps(info, ensure_ascii=False))
        ui = graph_frame.evaluate("""()=>{return {labels:Array.from(document.querySelectorAll('.caption')).map(e=>e.textContent).slice(0,10), btns:Array.from(document.querySelectorAll('button')).map(b=>b.textContent.trim()), selects:Array.from(document.querySelectorAll('select')).map(s=>s.id)};}""")
        print("GRAPH_UI", json.dumps(ui, ensure_ascii=False)[:1200])
        box = graph_frame.locator('#graph canvas').bounding_box()
        if box:
            # click a few positions to try to select node
            for pos,label in [((box['width']*0.5, box['height']*0.45),'mid'),((box['width']*0.35,box['height']*0.35),'left'),((box['width']*0.62,box['height']*0.55),'right')]:
                graph_frame.locator('#graph canvas').click(position={"x":pos[0],"y":pos[1]})
                graph_frame.wait_for_timeout(1200)
                sel = graph_frame.evaluate("""()=>{const p=document.getElementById('panel'); const d=document.getElementById('details'); return {v:p.classList.contains('visible'), t:(d.innerText||'').slice(0,350)};}""")
                print("CLICK",label, json.dumps(sel, ensure_ascii=False)[:500])
                if sel['v']: break
            shot(page, "05b_graph_node_selected.png")
            # rotate/drag
            graph_frame.locator('#graph canvas').drag_to(graph_frame.locator('#graph canvas'), source_position={"x":box['width']*0.3,"y":box['height']*0.5}, target_position={"x":box['width']*0.7,"y":box['height']*0.45})
            graph_frame.wait_for_timeout(800)
            shot(page, "05c_graph_rotated.png")
        # filter/search/buttons
        try:
            graph_frame.locator('#nodeFilter').select_option('Disease'); graph_frame.wait_for_timeout(800)
            print("FILTER_DISEASE", graph_frame.evaluate("()=>document.getElementById('count').innerText"))
            shot(page, "05d_graph_filtered_disease.png")
            graph_frame.locator('#nodeFilter').select_option('All'); graph_frame.wait_for_timeout(500)
        except Exception as e: print("FILTER_ERR",str(e)[:200])
        try:
            graph_frame.locator('#search').fill('obesity'); graph_frame.locator('#focus').click(timeout=2000); graph_frame.wait_for_timeout(800)
            print("SEARCH", graph_frame.evaluate("""()=>{const p=document.getElementById('panel');return {v:p.classList.contains('visible'),t:document.getElementById('details').innerText.slice(0,200)};}"""))
        except Exception as e: print("SEARCH_ERR",str(e)[:200])
        try:
            graph_frame.locator('#rotate').click(timeout=2000); graph_frame.wait_for_timeout(300)
            print("ROTATE", graph_frame.evaluate("()=>document.getElementById('rotate').innerText"))
            graph_frame.locator('#fit').click(timeout=2000); graph_frame.locator('#reset').click(timeout=2000); graph_frame.wait_for_timeout(300)
            print("FIT_RESET_OK")
        except Exception as e: print("BTN_ERR",str(e)[:200])
        shot(page, "06b_graph_after_interaction.png")
    else:
        print("NO_GRAPH_FRAME")

    # knowledge graph page
    click_radio(page, "Knowledge Graph"); page.wait_for_timeout(3000); shot(page, "07b_knowledge_graph_page.png")
    # evaluation
    click_radio(page, "Evaluation Dashboard"); page.wait_for_timeout(2500); shot(page, "08b_evaluation_dashboard.png")
    page.mouse.wheel(0,900); page.wait_for_timeout(700); shot(page, "09b_evaluation_scrolled.png")
    # dataset/system/settings
    click_radio(page, "Dataset Explorer"); page.wait_for_timeout(2500); shot(page, "10c_dataset_explorer.png")
    click_radio(page, "System Status"); page.wait_for_timeout(2500); shot(page, "11b_system_status.png")
    click_radio(page, "Settings"); page.wait_for_timeout(2500); shot(page, "12b_settings.png")

    # console errors summary
    with open(os.path.join(shots,'console_errors_after_fix.json'),'w',encoding='utf-8') as f: json.dump({'page_errors':errs[:50],'request_failed':reqfails[:50]},f,ensure_ascii=False,indent=2)
    print("PAGE_ERRORS",len(errs))
    for e in errs[:10]: print(" PE:",e[:300])
    print("REQ_FAILS",len(reqfails))
    for r in reqfails[:10]: print(" RF:",r[:300])
    context.close(); browser.close(); print("DONE")
