import os, sys, json, time, traceback
from playwright.sync_api import sync_playwright

root = r"D:\Yantra3loka LLP\Training\Week 5 (1 December to 5 December)\GraphRAG"
shots = os.path.join(root, "reports", "compliance", "screenshots")
os.makedirs(shots, exist_ok=True)
base = "http://127.0.0.1:8501"

def shot(page, name):
    path = os.path.join(shots, name)
    page.screenshot(path=path, full_page=False)
    print("SHOT", name)

def click_radio(page, name):
    # click label text to avoid input intercept
    loc = page.locator("label").filter(has_text=name).first
    loc.click(force=True, timeout=8000)
    page.wait_for_timeout(2500)

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", headless=True)
    context = browser.new_context(viewport={"width": 1600, "height": 1000})
    page = context.new_page()
    page_errors = []
    console_errs = []
    page.on("pageerror", lambda e: page_errors.append(str(e)[:500]))
    page.on("console", lambda m: console_errs.append(f"[{m.type}]{m.text[:300]}") if m.type in ("error","warning","pageerror") else None)
    page.on("requestfailed", lambda r: console_errs.append(f"[requestfailed]{r.url[:200]}::{r.failure}"))

    page.goto(base, timeout=30000, wait_until="domcontentloaded")
    page.wait_for_timeout(4000)
    shot(page, "01_main_dashboard.png")
    print("TITLE", page.title())

    for name in ["Research Workspace","Knowledge Graph","Evaluation Dashboard","Dataset Explorer","System Status","Settings","New Research"]:
        try:
            click_radio(page, name)
            shot(page, f"page_{name.lower().replace(' ','_')}.png")
            print("PAGE", name, "OK")
        except Exception as e:
            print("PAGE_ERR", name, str(e)[:200])

    # research workflow
    click_radio(page, "New Research")
    q = "What is the relationship between obesity, insulin resistance, inflammation and type 2 diabetes?"
    ta = page.locator('textarea').first
    ta.fill(q)
    page.wait_for_timeout(500)
    page.get_by_role("button", name="Retrieve evidence").click(timeout=8000)
    done = False
    for i in range(60):
        page.wait_for_timeout(3000)
        body = page.inner_text("body")
        if "Research brief" in body or "Unable to complete" in body:
            done = True
            print("RESULT_READY", i*3, "s")
            break
        if i % 5 == 0:
            print("waiting...", i*3)
    shot(page, "02_research_result_answer.png")
    body = page.inner_text("body")
    for key in ["Research brief","Retrieved passages","Sources","Knowledge graph","Verified PMID references","Citation verified","Unable to complete"]:
        print("HAS", key, "=>", key in body)

    # sources tab
    try:
        page.get_by_role("tab", name="Sources").click(timeout=5000)
        page.wait_for_timeout(2000)
        shot(page, "03_sources_tab.png")
        print("SOURCES_TAB OK")
    except Exception as e:
        print("SOURCES_TAB_ERR", str(e)[:200])

    # graph tab
    try:
        page.get_by_role("tab", name="Knowledge graph").click(timeout=5000)
        page.wait_for_timeout(5000)
        shot(page, "04_knowledge_graph_tab.png")
        print("GRAPH_TAB OK")
    except Exception as e:
        print("GRAPH_TAB_ERR", str(e)[:200])

    graph_frame = None
    for f in page.frames:
        try:
            if f.locator('#graph').count() > 0:
                graph_frame = f
                print("GRAPH_FRAME_FOUND")
                break
        except Exception:
            pass
    if graph_frame:
        graph_frame.wait_for_timeout(3000)
        info = graph_frame.evaluate("""() => {
            const g = document.getElementById('graph');
            const canvas = g ? g.querySelector('canvas') : null;
            let webgl=false; if(canvas){try{webgl=!!(canvas.getContext('webgl2')||canvas.getContext('webgl'));}catch(e){}}
            const err=document.getElementById('webglError');
            return {hasCanvas:!!canvas, webgl, count: (document.getElementById('count')||{}).innerText||'', status:(document.getElementById('status')||{}).innerText||'', webglErrorVisible: err?err.classList.contains('visible'):null, canvasW:canvas?canvas.width:0, canvasH:canvas?canvas.height:0, legend:(document.getElementById('legend')||{}).innerText||''};
        }""")
        print("GRAPH_INFO", json.dumps(info, ensure_ascii=False))
        ui = graph_frame.evaluate("""() => {
            const labels = Array.from(document.querySelectorAll('.caption')).map(e=>e.textContent).slice(0,12);
            const btns = Array.from(document.querySelectorAll('button')).map(b=>b.textContent.trim());
            const selects = Array.from(document.querySelectorAll('select')).map(s=>({id:s.id, n:s.options.length}));
            return {labels, btns, selects, shellH: document.getElementById('shell')?.offsetHeight};
        }""")
        print("GRAPH_UI", json.dumps(ui, ensure_ascii=False)[:1500])
        box = graph_frame.locator('#graph canvas').bounding_box()
        if box:
            print("CANVAS_BOX", json.dumps(box))
            graph_frame.locator('#graph canvas').click(position={"x": box['width']/2, "y": box['height']/2})
            graph_frame.wait_for_timeout(1500)
            after = graph_frame.evaluate("""() => { const p=document.getElementById('panel'); const d=document.getElementById('details'); return {panelVisible:p.classList.contains('visible'), detail:d.innerText.slice(0,700)}; }""")
            print("AFTER_CLICK", json.dumps(after, ensure_ascii=False)[:1200])
            shot(page, "05_graph_node_selected.png")
            # click another spot
            graph_frame.locator('#graph canvas').click(position={"x": box['width']*0.3, "y": box['height']*0.35})
            graph_frame.wait_for_timeout(1000)
            after2 = graph_frame.evaluate("""() => { const p=document.getElementById('panel'); const d=document.getElementById('details'); return {panelVisible:p.classList.contains('visible'), detail:d.innerText.slice(0,400)}; }""")
            print("AFTER_CLICK2", json.dumps(after2, ensure_ascii=False)[:800])
            # drag/rotate
            graph_frame.locator('#graph canvas').drag_to(graph_frame.locator('#graph canvas'), source_position={"x":box['width']*0.3,"y":box['height']*0.5}, target_position={"x":box['width']*0.7,"y":box['height']*0.45})
            graph_frame.wait_for_timeout(800)
            shot(page, "05b_graph_rotated.png")
        # filter
        try:
            graph_frame.locator('#nodeFilter').select_option('Disease')
            graph_frame.wait_for_timeout(1000)
            print("FILTER_DISEASE", graph_frame.evaluate("()=>document.getElementById('count').innerText"))
            graph_frame.locator('#nodeFilter').select_option('All')
            graph_frame.wait_for_timeout(500)
        except Exception as e:
            print("FILTER_ERR", str(e)[:200])
        # buttons
        try:
            graph_frame.locator('#rotate').click(timeout=3000); graph_frame.wait_for_timeout(300)
            print("ROTATE", graph_frame.evaluate("()=>document.getElementById('rotate').innerText"))
            graph_frame.locator('#fit').click(timeout=2000); graph_frame.wait_for_timeout(300)
            graph_frame.locator('#reset').click(timeout=2000); graph_frame.wait_for_timeout(300)
            print("FIT_RESET_OK")
        except Exception as e:
            print("BTN_ERR", str(e)[:200])
        # search
        try:
            graph_frame.locator('#search').fill('diabetes')
            graph_frame.locator('#focus').click(timeout=2000)
            graph_frame.wait_for_timeout(800)
            after_s = graph_frame.evaluate("""()=>{const p=document.getElementById('panel'); const d=document.getElementById('details'); return {panelVisible:p.classList.contains('visible'), detail:d.innerText.slice(0,300)};}""")
            print("SEARCH_FOCUS", json.dumps(after_s, ensure_ascii=False)[:600])
        except Exception as e:
            print("SEARCH_ERR", str(e)[:200])
        shot(page, "06_graph_after_interaction.png")
    else:
        print("NO_GRAPH_FRAME_FOUND")

    # full page graph page
    click_radio(page, "Knowledge Graph")
    page.wait_for_timeout(3000)
    shot(page, "07_knowledge_graph_page.png")

    # evaluation
    click_radio(page, "Evaluation Dashboard")
    page.wait_for_timeout(2500)
    shot(page, "08_evaluation_dashboard.png")
    page.mouse.wheel(0, 900)
    page.wait_for_timeout(800)
    shot(page, "09_evaluation_scrolled.png")
    # dataset
    click_radio(page, "Dataset Explorer")
    page.wait_for_timeout(2500)
    shot(page, "10_dataset_explorer.png")
    page.mouse.wheel(0, 700)
    page.wait_for_timeout(800)
    shot(page, "10b_dataset_scrolled.png")
    # system status
    click_radio(page, "System Status")
    page.wait_for_timeout(2500)
    shot(page, "11_system_status.png")
    # settings
    click_radio(page, "Settings")
    page.wait_for_timeout(2500)
    shot(page, "12_settings.png")

    with open(os.path.join(shots, "console_errors.json"), "w", encoding="utf-8") as f:
        json.dump({"page_errors": page_errors[:100], "console": console_errs[:250]}, f, ensure_ascii=False, indent=2)
    print("PAGE_ERRORS", len(page_errors))
    for e in page_errors[:10]: print("  PE:", e[:300])
    seen=set()
    for c in console_errs:
        k=c[:120]
        if k in seen: continue
        seen.add(k)
        if 'error' in c.lower() or 'failed' in c.lower() or 'Uncaught' in c:
            print("  CE:", c[:350])
    context.close(); browser.close()
    print("DONE")
