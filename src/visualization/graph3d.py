"""Bounded, evidence-backed 3D force graph for Streamlit."""

from __future__ import annotations

import json
import math
from pathlib import Path


NODE_COLORS = {
    "Article": "#4f8cff",
    "Chunk": "#37c9e8",
    "Disease": "#fb7185",
    "Chemical": "#a78bfa",
    "Entity": "#94a3b8",
}
LINK_COLORS = {
    "HAS_CHUNK": "#4f8cff",
    "MENTIONS": "#37c9e8",
    "SEMANTIC_SIMILAR": "#a78bfa",
}


def prepare_graph_payload(graph: dict, node_limit: int = 150, edge_limit: int = 300) -> dict:
    """Bound, rank and give real graph nodes stable 3D starting coordinates."""
    import networkx as nx

    max_nodes = max(1, min(int(node_limit), 150))
    max_edges = max(0, min(int(edge_limit), 300))
    candidates = list((graph or {}).get("nodes") or [])
    priority = lambda node: (
        bool(node.get("retrieved")),
        node.get("type") in {"Disease", "Chemical"},
        float(node.get("relevance") or 0),
        int(node.get("degree") or 0),
        str(node.get("id") or ""),
    )
    candidates.sort(key=priority, reverse=True)
    candidates = candidates[:max_nodes]
    node_ids = {str(node.get("id")) for node in candidates if node.get("id")}
    candidates = [node for node in candidates if str(node.get("id") or "") in node_ids]

    links = []
    seen = set()
    for link in (graph or {}).get("links") or []:
        if max_edges == 0:
            break
        source = str(link.get("source") or "")
        target = str(link.get("target") or "")
        edge_type = str(link.get("type") or "")
        key = (source, target, edge_type)
        if (
            source in node_ids
            and target in node_ids
            and key not in seen
            and edge_type in LINK_COLORS
        ):
            links.append({**link, "source": source, "target": target, "type": edge_type})
            seen.add(key)
            if len(links) >= max_edges:
                break

    layout_graph = nx.Graph()
    layout_graph.add_nodes_from(node_ids)
    for link in links:
        if link["source"] != link["target"]:
            layout_graph.add_edge(
                link["source"], link["target"], weight=max(0.1, float(link.get("similarity") or 1.0))
            )
    if len(node_ids) > 1:
        positions = nx.spring_layout(
            layout_graph,
            dim=3,
            seed=41,
            iterations=100,
            weight="weight",
            scale=180,
        )
    else:
        positions = {node_id: (0.0, 0.0, 0.0) for node_id in node_ids}

    degree = dict(layout_graph.degree())
    node_rows = []
    for node in candidates:
        node_id = str(node["id"])
        x, y, z = positions.get(node_id, (0.0, 0.0, 0.0))
        node_type = str(node.get("type") or "Entity")
        node_rows.append(
            {
                **node,
                "id": node_id,
                "name": str(node.get("label") or node_id),
                "type": node_type if node_type in NODE_COLORS else "Entity",
                "color": NODE_COLORS.get(node_type, NODE_COLORS["Entity"]),
                "degree": int(node.get("degree") or degree.get(node_id, 0)),
                "val": 3.0
                + min(8.0, degree.get(node_id, 0) * 0.7)
                + min(8.0, float(node.get("relevance") or 0) * 6),
                "x": float(x),
                "y": float(y),
                "z": float(z),
            }
        )
    return {
        "nodes": node_rows,
        "links": links,
        "node_count": len(node_rows),
        "edge_count": len(links),
        "node_limit": max_nodes,
        "edge_limit": max_edges,
        "legend": {
            "nodes": NODE_COLORS,
            "relationships": LINK_COLORS,
        },
    }


def build_force_graph_html(graph_payload: dict, height: int = 760) -> str:
    """Render a locally bundled Three.js/WebGL ForceGraph with safe JSON data."""
    vendor_path = Path(__file__).parent / "vendor" / "3d-force-graph-1.80.3.min.js"
    vendor_js = vendor_path.read_text(encoding="utf-8")
    data_json = json.dumps(graph_payload, ensure_ascii=False, separators=(",", ":"))
    data_json = (
        data_json.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    library = vendor_js.replace("</script", "<\\/script")
    height = max(560, min(int(height), 900))
    template = r"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
*{box-sizing:border-box}html,body{margin:0;background:#0b1018;color:#e6edf7;font:13px Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
.shell{height:__HEIGHT__px;min-height:560px;border:1px solid #233044;border-radius:18px;overflow:hidden;background:radial-gradient(ellipse at 48% 42%,#121c2a 0,#0b1018 66%);position:relative}
.top{height:54px;display:flex;align-items:center;gap:9px;padding:0 14px;border-bottom:1px solid #223044;background:#0d1420;position:absolute;z-index:5;inset:0 0 auto}
.brand{font-weight:700;letter-spacing:.02em;margin-right:auto;color:#eaf1fb}.count{color:#8fa1b8;font-size:11px;margin-right:10px}.control{border:1px solid #30415a;background:#111b29;color:#dbe7f7;border-radius:8px;height:31px;padding:0 10px;font:inherit;outline:none}.control:focus{border-color:#568efa}.btn{cursor:pointer;transition:background .18s,border .18s}.btn:hover{background:#1a2940;border-color:#46658c}.search{width:190px}.filter{max-width:155px}
.canvas{position:absolute;inset:54px 0 0}.labels{position:absolute;inset:54px 0 0;pointer-events:none;overflow:hidden}.caption{position:absolute;transform:translate(-50%,-50%);max-width:155px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;background:#0b1018d9;border:1px solid #2b3b51;border-radius:6px;padding:3px 6px;color:#dce8f8;font-size:10px;box-shadow:0 2px 9px #0006}
.panel{position:absolute;z-index:4;right:14px;top:68px;width:255px;max-height:calc(100% - 82px);overflow:auto;background:#0b111de8;border:1px solid #30415a;border-radius:12px;padding:13px;backdrop-filter:blur(12px);box-shadow:0 16px 44px #0007;display:none}.panel.visible{display:block}.panel h3{font-size:14px;margin:0 0 9px}.kind{font-size:10px;color:#94a8c2;text-transform:uppercase;letter-spacing:.12em}.prop{padding:6px 0;border-top:1px solid #1e2b3c;overflow-wrap:anywhere}.prop b{color:#8ca2bf;font-weight:500;display:block;font-size:10px;margin-bottom:2px}.prop span{color:#e7edf6}.close{position:absolute;right:10px;top:8px;background:transparent;color:#9aabc0;border:0;cursor:pointer;font-size:18px}
.legend{position:absolute;z-index:3;left:14px;bottom:14px;display:flex;flex-wrap:wrap;gap:7px;background:#0b111ddb;border:1px solid #25354a;border-radius:10px;padding:8px 10px;max-width:calc(100% - 28px)}.legend span{display:flex;align-items:center;gap:5px;color:#a8b8cd;font-size:10px}.dot{width:8px;height:8px;border-radius:50%;display:inline-block}.status{position:absolute;z-index:3;left:14px;top:66px;color:#8fa1b8;font-size:11px}.webgl-error{position:absolute;inset:54px 0 0;display:none;align-items:center;justify-content:center;text-align:center;color:#aebed2;padding:32px;background:#0b1018}.webgl-error.visible{display:flex}
@media(max-width:800px){.shell{height:700px}.search{width:128px}.filter{max-width:105px}.count{display:none}.panel{top:106px;width:min(230px,60%)}.top{gap:5px;padding:0 7px}.control{padding:0 6px}}
</style></head><body><div class="shell" id="shell">
<div class="top"><div class="brand">Knowledge Graph</div><span class="count" id="count"></span><input id="search" class="control search" placeholder="Search entity or PMID" aria-label="Search entity or PMID"><button id="focus" class="control btn" title="Focus result">Find</button><select id="nodeFilter" class="control filter" aria-label="Filter nodes"><option value="All">All nodes</option><option value="Article">Articles</option><option value="Chunk">Chunks</option><option value="Disease">Diseases</option><option value="Chemical">Chemicals</option><option value="Entity">Other entities</option></select><select id="edgeFilter" class="control filter" aria-label="Filter relationships"><option value="All">All relationships</option><option value="HAS_CHUNK">Article–chunk</option><option value="MENTIONS">Chunk–entity</option><option value="SEMANTIC_SIMILAR">Semantic similarity</option></select><button id="fit" class="control btn" title="Fit graph to view">Fit</button><button id="reset" class="control btn" title="Reset camera">Reset</button><button id="rotate" class="control btn" title="Toggle auto-rotate">Rotate off</button><button id="full" class="control btn" title="Toggle full screen">⛶</button></div>
  <div id="graph" class="canvas"></div><div id="labels" class="labels"></div><div id="status" class="status">Preparing the evidence subgraph…</div><div id="webglError" class="webgl-error">WebGL is unavailable in this browser. Use the accessible node and relationship tables below the graph.</div>
  <div id="panel" class="panel"><button class="close" id="close" aria-label="Close detail">×</button><div id="details"></div></div>
  <div class="legend" id="legend"></div></div><script>__LIBRARY__</script><script>
 (()=>{const BASE=__DATA__;const root=document.getElementById('graph');const shell=document.getElementById('shell');const status=document.getElementById('status');const panel=document.getElementById('panel');const details=document.getElementById('details');const labelLayer=document.getElementById('labels');const colors={Article:'#4f8cff',Chunk:'#37c9e8',Disease:'#fb7185',Chemical:'#a78bfa',Entity:'#94a3b8'};const edgeColors={HAS_CHUNK:'#4f8cff',MENTIONS:'#37c9e8',SEMANTIC_SIMILAR:'#a78bfa'};
 const legend=document.getElementById('legend');Object.entries(colors).forEach(([key,value])=>legend.insertAdjacentHTML('beforeend','<span><i class="dot" style="background:'+value+'"></i>'+key+'</span>'));Object.entries(edgeColors).forEach(([key,value])=>legend.insertAdjacentHTML('beforeend','<span><i style="width:14px;border-top:2px solid '+value+'"></i>'+key.replaceAll('_',' ')+'</span>'));
 document.getElementById('count').textContent=BASE.node_count+' nodes · '+BASE.edge_count+' relationships';
 const testCanvas=document.createElement('canvas');let gl=null;try{gl=testCanvas.getContext('webgl2')||testCanvas.getContext('webgl')}catch(e){}if(!gl||typeof ForceGraph3D!=='function'){document.getElementById('webglError').classList.add('visible');status.textContent='3D renderer unavailable';return;}
 function sizeGraph(g){const r=root.getBoundingClientRect(); const sr=shell.getBoundingClientRect(); const w=Math.max(320, Math.floor(r.width||sr.width||window.innerWidth||1200)); const h=Math.max(420, Math.floor(r.height||(sr.height-54)|| (window.innerHeight-70)||700)); g.width(w).height(h); return {w,h};}
 let graph;try{graph=ForceGraph3D()(root).backgroundColor('#0b1018').graphData(JSON.parse(JSON.stringify(BASE))).nodeLabel(n=>esc(n.name)+' · '+esc(n.type)).nodeColor(n=>colors[n.type]||colors.Entity).nodeVal(n=>n.val||4).nodeRelSize(3.6).nodeOpacity(.96).linkColor(l=>edgeColors[l.type]||'#64748b').linkOpacity(.55).linkWidth(l=>l.type==='SEMANTIC_SIMILAR'?0.8:1.35).linkLabel(l=>esc(l.type.replaceAll('_',' '))+(l.similarity?' · sim '+Number(l.similarity).toFixed(3):'')).enableNodeDrag(true).showNavInfo(false).warmupTicks(90).cooldownTicks(180).cooldownTime(10000).d3VelocityDecay(.34).onNodeHover(node=>{root.style.cursor=node?'pointer':'default';}).onNodeClick(selectNode).onEngineStop(()=>{status.textContent='Layout settled · drag to explore · click a node for evidence';});sizeGraph(graph);graph.d3Force('charge').strength(-120);graph.d3Force('link').distance(l=>l.type==='HAS_CHUNK'?58:l.type==='MENTIONS'?74:96).strength(.7);graph.d3Force('center').strength(.08);graph.cameraPosition({x:0,y:40,z:460},{x:0,y:0,z:0},0);requestAnimationFrame(()=>{sizeGraph(graph);graph.zoomToFit(500,70);});setTimeout(()=>{sizeGraph(graph);graph.zoomToFit(700,70);},450);setTimeout(()=>{sizeGraph(graph);graph.zoomToFit(700,70);},1400);window.addEventListener('resize',()=>{sizeGraph(graph);});new ResizeObserver(()=>sizeGraph(graph)).observe(root);}catch(e){console.error(e);document.getElementById('webglError').classList.add('visible');status.textContent='Unable to initialize 3D renderer';return;}
function esc(value){return String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function showProps(node){details.textContent='';const title=document.createElement('h3');title.textContent=node.name||node.id;details.appendChild(title);const kind=document.createElement('div');kind.className='kind';kind.textContent=node.entity_type||node.type||'Node';details.appendChild(kind);const fields=[['PMID',node.pmid],['Title',node.title],['Publication date',node.pub_date],['Article ID',node.article_id],['Chunk ID',node.chunk_id],['Connected articles',node.connected_articles],['Connected chunks',node.connected_chunks],['Entity type',node.entity_type],['Relevance',node.relevance!=null?Number(node.relevance).toFixed(4):null],['Similarity',node.similarity!=null?Number(node.similarity).toFixed(4):null],['Graph distance',node.graph_distance],['Degree',node.degree],['Normalized name',node.normalized_name],['Source',node.source],['Evidence text',node.text]];fields.forEach(([name,value])=>{if(value===undefined||value===null||value==='')return;const row=document.createElement('div');row.className='prop';const b=document.createElement('b');b.textContent=name;const span=document.createElement('span');span.textContent=Array.isArray(value)?value.join(', '):String(value);row.append(b,span);details.appendChild(row)});panel.classList.add('visible');}
function selectNode(node){if(!node)return;showProps(node);const p={x:node.x,y:node.y,z:node.z};const offset=70;graph.cameraPosition({x:p.x+offset,y:p.y+offset,z:p.z+offset},p,850);}
document.getElementById('close').onclick=()=>panel.classList.remove('visible');document.getElementById('fit').onclick=()=>graph.zoomToFit(800,50);document.getElementById('reset').onclick=()=>{graph.cameraPosition({x:0,y:0,z:430},{x:0,y:0,z:0},650);graph.zoomToFit(1000,50)};document.getElementById('full').onclick=()=>{if(!document.fullscreenElement)shell.requestFullscreen?.();else document.exitFullscreen?.()};document.getElementById('rotate').onclick=e=>{const controls=graph.controls();controls.autoRotate=!controls.autoRotate;controls.autoRotateSpeed=.35;e.currentTarget.textContent=controls.autoRotate?'Rotate on':'Rotate off'};
function focusSearch(){const value=document.getElementById('search').value.trim().toLowerCase();if(!value)return;const found=BASE.nodes.find(n=>String(n.pmid||'').toLowerCase()===value.replace(/^pmid:/,'')||String(n.name||'').toLowerCase().includes(value)||String(n.id||'').toLowerCase().includes(value));if(found)selectNode(found);else status.textContent='No node found in this retrieved subgraph';}document.getElementById('focus').onclick=focusSearch;document.getElementById('search').addEventListener('keydown',e=>{if(e.key==='Enter')focusSearch()});
function applyFilters(){const type=document.getElementById('nodeFilter').value;const edge=document.getElementById('edgeFilter').value;const selected=BASE.nodes.filter(n=>type==='All'||n.type===type);const ids=new Set(selected.map(n=>n.id));const links=BASE.links.filter(l=>ids.has(l.source)&&ids.has(l.target)&&(edge==='All'||l.type===edge));graph.graphData({nodes:selected.map(n=>({...n})),links:links.map(l=>({...l}))});document.getElementById('count').textContent=selected.length+' nodes · '+links.length+' relationships';panel.classList.remove('visible');setTimeout(()=>graph.zoomToFit(650,45),120);}document.getElementById('nodeFilter').onchange=applyFilters;document.getElementById('edgeFilter').onchange=applyFilters;
function drawCaptions(){if(!graph||!graph.graphData().nodes.length)return;const candidates=graph.graphData().nodes.slice().sort((a,b)=>(Number(b.retrieved)-Number(a.retrieved))+(Number(b.degree||0)-Number(a.degree||0))).slice(0,20);labelLayer.textContent='';for(const n of candidates){if(n.x==null)continue;const p=graph.graph2ScreenCoords(n.x,n.y,n.z);if(!p||p.x<15||p.y<65||p.x>root.clientWidth-15||p.y>root.clientHeight-10)continue;const tag=document.createElement('div');tag.className='caption';tag.style.left=p.x+'px';tag.style.top=p.y+'px';tag.textContent=String(n.name||n.id).slice(0,36);labelLayer.appendChild(tag)}}setInterval(drawCaptions,100);
})();</script></body></html>"""
    return (
        template.replace("__HEIGHT__", str(height))
        .replace("__LIBRARY__", library)
        .replace("__DATA__", data_json)
    )


def build_plotly_3d_fallback(graph_payload: dict):
    """Create an accessible data fallback when WebGL cannot initialize."""
    import plotly.graph_objects as go

    nodes = list((graph_payload or {}).get("nodes") or [])
    links = list((graph_payload or {}).get("links") or [])
    lookup = {node["id"]: node for node in nodes}
    figure = go.Figure()
    for kind, color in NODE_COLORS.items():
        group = [node for node in nodes if node.get("type") == kind]
        if not group:
            continue
        figure.add_trace(
            go.Scatter3d(
                x=[node.get("x", 0) for node in group],
                y=[node.get("y", 0) for node in group],
                z=[node.get("z", 0) for node in group],
                mode="markers+text",
                text=[str(node.get("label") or node.get("name") or "")[:24] for node in group],
                textposition="top center",
                marker={
                    "size": [max(4, min(15, int(node.get("val", 4)))) for node in group],
                    "color": color,
                    "opacity": 0.92,
                },
                customdata=[str(node.get("id")) for node in group],
                hovertemplate="%{customdata}<extra>" + kind + "</extra>",
                name=kind,
            )
        )
    for kind, color in LINK_COLORS.items():
        points = []
        for link in links:
            if link.get("type") != kind:
                continue
            source, target = lookup.get(link.get("source")), lookup.get(link.get("target"))
            if source and target:
                points.extend([(source["x"], source["y"], source["z"]), (target["x"], target["y"], target["z"]), (None, None, None)])
        if points:
            figure.add_trace(
                go.Scatter3d(
                    x=[point[0] for point in points],
                    y=[point[1] for point in points],
                    z=[point[2] for point in points],
                    mode="lines",
                    line={"color": color, "width": 2},
                    hoverinfo="skip",
                    name=kind.replace("_", " "),
                )
            )
    figure.update_layout(
        height=620,
        margin={"l": 0, "r": 0, "t": 20, "b": 0},
        paper_bgcolor="#0b1018",
        font={"color": "#dbe7f7"},
        scene={
            "bgcolor": "#0b1018",
            "xaxis": {"visible": False},
            "yaxis": {"visible": False},
            "zaxis": {"visible": False},
            "aspectmode": "data",
        },
        legend={"orientation": "h", "y": -0.02},
    )
    return figure
