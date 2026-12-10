import os, sys, json, time, traceback
from playwright.sync_api import sync_playwright

root = r"D:\Yantra3loka LLP\Training\Week 5 (1 December to 5 December)\GraphRAG"
shots = os.path.join(root, "reports", "compliance", "screenshots")
os.makedirs(shots, exist_ok=True)
base = "http://127.0.0.1:8501"
results = []

def shot(page, name):
    path = os.path.join(shots, name)
    page.screenshot(path=path, full_page=False)
    results.append(("screenshot", name, "ok"))
    print("SHOT", name)

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", headless=True)
    context = browser.new_context(viewport={"width": 1600, "height": 1000})
    page = context.new_page()
    page_errors = []
    console_errs = []
    page.on("pageerror", lambda e: page_errors.append(str(e)[:500]))
    page.on("console", lambda m: console_errs.append(f"[{m.type}]{m.text[:300]}") if m.type in ("error","warning") else None)
    page.on("requestfailed", lambda r: console_errs.append(f"[requestfailed]{r.url[:200]}::{r.failure}"))

    def goto_home():
        page.goto(base, timeout=30000, wait_until="domcontentloaded")
        page.wait_for_timeout(4000)

    goto_home()
    shot(page, "01_main_dashboard.png")
    print("TITLE", page.title())
    body = page.inner_text("body")
    print("BODY_HAS", "Ask the literature" in body, "GraphRAG" in body)

    pages = ["Research Workspace","Knowledge Graph","Evaluation Dashboard","Dataset Explorer","System Status","Settings","New Research"]
    for name in pages:
        try:
            page.get_by_role("radio", name=name).click(timeout=5000)
            page.wait_for_timeout(2500)
            safe = name.lower().replace(' ','_')
            shot(page, f"page_{safe}.png")
            txt = page.inner_text("body")
            print("PAGE", name, "len", len(txt))
        except Exception as e:
            print("PAGE_ERR", name, str(e)[:200])

    page.get_by_role("radio", name="New Research").click(timeout=5000)
    page.wait_for_timeout(1500)
    q = "What is the relationship between obesity, insulin resistance, inflammation and type 2 diabetes?"
    try:
        ta = page.locator('textarea').first
        ta.fill(q)
        page.wait_for_timeout(500)
    except Exception as e:
        print("TEXTAREA_ERR", e)
    try:
        page.get_by_role("button", name="Retrieve evidence").click(timeout=5000)
    except Exception as e:
        print("SUBMIT_ERR", e)
        page.locator('button:has-text("Retrieve evidence")').first.click(timeout=5000)

    done = False
    for i in range(60):
        page.wait_for_timeout(3000)
        body = page.inner_text("body")
        if "Research brief" in body or "Retrieved passages" in body or "Unable to complete" in body:
            done = True
            print("RESULT_READY", i*3, "s")
            break
        if i % 5 == 0:
            print("waiting...", i*3)
    shot(page, "02_research_result_answer.png")
    body = page.inner_text("body")
    print("HAS_RESEARCH_BRIEF", "Research brief" in body)
    print("HAS_RETRIEVED_PASSAGES", "Retrieved passages" in body)
    print("HAS_SOURCES_TAB", "Sources" in body)
    print("HAS_GRAPH_TAB", "Knowledge graph" in body)
    print("HAS_CITATION", "PMID" in body)
    print("HAS_ERROR", "Unable to complete" in body)

    try:
        page.get_by_role("tab", name="Sources").click(timeout=5000)
        page.wait_for_timeout(2000)
        shot(page, "03_sources_tab.png")
    except Exception as e:
        print("SOURCES_TAB_ERR", str(e)[:200])

    try:
        page.get_by_role("tab", name="Knowledge graph").click(timeout=5000)
        page.wait_for_timeout(4000)
        shot(page, "04_knowledge_graph_tab.png")
    except Exception as e:
        print("GRAPH_TAB_ERR", str(e)[:200])

    frames = page.frames
    print("FRAMES", len(frames))
    graph_frame = None
    for f in frames:
        try:
            if f.locator('#graph').count() > 0:
                graph_frame = f
                print("GRAPH_FRAME", f.url[:120])
                break
        except Exception:
            pass

    graph_info = {}
    if graph_frame:
        try:
            graph_frame.wait_for_timeout(3000)
            graph_info = graph_frame.evaluate("""() => {
                const g = document.getElementById('graph');
                const canvas = g ? g.querySelector('canvas') : null;
                const legend = document.getElementById('legend');
                const count = document.getElementById('count');
                const panel = document.getElementById('panel');
                const status = document.getElementById('status');
                const err = document.getElementById('webglError');
                let webgl = false;
                if (canvas) { try { webgl = !!(canvas.getContext('webgl2') || canvas.getContext('webgl')); } catch(e) {} }
                return {hasCanvas:!!canvas, webgl, legend: legend?legend.innerText:'', count: count?count.innerText:'', status: status?status.innerText:'', webglErrorVisible: err?err.classList.contains('visible'):null, panelVisible: panel?panel.classList.contains('visible'):null, canvasW: canvas?canvas.width:0, canvasH: canvas?canvas.height:0};
            }""")
            print("GRAPH_INFO", json.dumps(graph_info, ensure_ascii=False)[:1500])
            data_info = graph_frame.evaluate("""() => {
                const labels = Array.from(document.querySelectorAll('.caption')).map(e=>e.textContent).slice(0,12);
                const btns = Array.from(document.querySelectorAll('button')).map(b=>b.textContent.trim());
                const selects = Array.from(document.querySelectorAll('select')).map(s=>({id:s.id, options:Array.from(s.options).map(o=>o.value)}));
                return {labels, btns, selects, shellH: document.getElementById('shell')?.offsetHeight};
            }""")
            print("GRAPH_UI", json.dumps(data_info, ensure_ascii=False)[:1500])

            box = graph_frame.locator('#graph canvas').bounding_box()
            if box:
                print("CANVAS_BOX", box)
                graph_frame.locator('#graph canvas').click(position={"x": box['width']/2, "y": box['height']/2})
                graph_frame.wait_for_timeout(1500)
                after = graph_frame.evaluate("""() => {
                    const panel = document.getElementById('panel');
                    const details = document.getElementById('details');
                    return {panelVisible: panel?panel.classList.contains('visible'):false, details: details?details.innerText.slice(0,600):''};
                }""")
                print("AFTER_CLICK", json.dumps(after, ensure_ascii=False)[:1000])
                shot(page, "05_graph_node_selected.png")
                graph_frame.locator('#graph canvas').click(position={"x": box['width']*0.35, "y": box['height']*0.4})
                graph_frame.wait_for_timeout(1000)
                after2 = graph_frame.evaluate("""() => { const panel=document.getElementById('panel'); const details=document.getElementById('details'); return {panelVisible: panel?panel.classList.contains('visible'):false, details: details?details.innerText.slice(0,500):''}; }""")
                print("AFTER_CLICK2", json.dumps(after2, ensure_ascii=False)[:800])
            try:
                graph_frame.locator('#nodeFilter').select_option('Disease')
                graph_frame.wait_for_timeout(1000)
                info2 = graph_frame.evaluate("()=>document.getElementById('count').innerText")
                print("FILTER_DISEASE_COUNT", info2)
                graph_frame.locator('#nodeFilter').select_option('All')
                graph_frame.wait_for_timeout(500)
            except Exception as e:
                print("FILTER_ERR", str(e)[:200])
            try:
                graph_frame.locator('#rotate').click(timeout=3000)
                graph_frame.wait_for_timeout(500)
                rt = graph_frame.evaluate("()=>document.getElementById('rotate').innerText")
                print("ROTATE_BTN", rt)
                graph_frame.locator('#fit').click(timeout=2000); graph_frame.wait_for_timeout(500)
                graph_frame.locator('#reset').click(timeout=2000); graph_frame.wait_for_timeout(500)
                print("FIT_RESET_OK")
            except Exception as e:
                print("GRAPH_BTN_ERR", str(e)[:200])
            shot(page, "06_graph_after_interaction.png")
        except Exception as e:
            print("GRAPH_INTERACT_ERR", str(e)[:500])
            traceback.print_exc()
    else:
        print("NO_GRAPH_FRAME_FOUND")

    page.get_by_role("radio", name="Evaluation Dashboard").click(timeout=5000)
    page.wait_for_timeout(2500)
    shot(page, "07_evaluation_dashboard.png")
    page.mouse.wheel(0, 800)
    page.wait_for_timeout(1000)
    shot(page, "08_evaluation_dashboard_scrolled.png")
    page.get_by_role("radio", name="Dataset Explorer").click(timeout=5000)
    page.wait_for_timeout(2500)
    shot(page, "09_dataset_explorer.png")
    page.get_by_role("radio", name="System Status").click(timeout=5000)
    page.wait_for_timeout(2500)
    shot(page, "10_system_status.png")
    page.get_by_role("radio", name="Settings").click(timeout=5000)
    page.wait_for_timeout(2500)
    shot(page, "11_settings.png")

    with open(os.path.join(shots, "console_errors.json"), "w", encoding="utf-8") as f:
        json.dump({"page_errors": page_errors[:100], "console": console_errs[:200]}, f, ensure_ascii=False, indent=2)
    print("PAGE_ERRORS", len(page_errors))
    print("CONSOLE_ERRS", len(console_errs))
    for e in page_errors[:10]: print("  PE:", e[:300])
    seen=set()
    for c in console_errs:
        k=c[:120]
        if k in seen: continue
        seen.add(k)
        if 'error' in c.lower() or 'failed' in c.lower() or 'warning' in c.lower():
            print("  CE:", c[:300])

    context.close()
    browser.close()
    print("DONE")
