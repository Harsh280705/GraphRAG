"""Premium Streamlit workspace for scientific literature GraphRAG."""
from __future__ import annotations

import json
import html
from pathlib import Path
import requests
import streamlit as st

from config.settings import settings
from src.visualization.graph3d import build_force_graph_html, prepare_graph_payload, build_plotly_3d_fallback

ROOT = Path(__file__).resolve().parent
EXAMPLES = [
    "What is the relationship between obesity and type 2 diabetes?",
    "How does inflammation affect insulin resistance?",
    "What genes are associated with obesity?",
    "Does physical activity reduce cancer risk?",
    "What is the effect of diet on cardiovascular disease?",
]
PAGES = ["Research", "Evaluation", "Dataset & System"]

st.set_page_config(page_title="GraphRAG | Research workspace", page_icon="ðŸ§¬", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
:root{--ink:#e8efff;--muted:#8fa1bd;--line:#23324c;--panel:#101b2d;--accent:#71a8ff;--aqua:#54d8d1}
.stApp{background:radial-gradient(ellipse at 72% -15%,#183254 0,transparent 38%),#08111f;color:var(--ink);font-family:Inter,'Segoe UI',sans-serif}
h1,h2,h3{font-family:Manrope,Inter,'Segoe UI',sans-serif;letter-spacing:-.035em;color:#f3f7ff}
[data-testid="stSidebar"]{background:#0b1525;border-right:1px solid var(--line)}
[data-testid="stMetric"]{background:linear-gradient(145deg,#122139,#0e192a);border:1px solid var(--line);padding:16px 18px;border-radius:15px}
[data-testid="stMetricLabel"]{color:#a9b8cf} [data-testid="stMetricValue"]{color:#eff5ff}
.eyebrow{color:#76d8d1;text-transform:uppercase;letter-spacing:.13em;font-size:.72rem;font-weight:700}
.hero{padding:25px 28px;border:1px solid #2b4261;border-radius:20px;background:linear-gradient(120deg,rgba(24,48,78,.94),rgba(14,28,47,.95));margin:8px 0 22px}
.hero p{color:#afc0da;margin:8px 0 0}.status-pill{display:inline-block;padding:5px 10px;border-radius:999px;background:#10332f;color:#74e2c7;font-size:.76rem;border:1px solid #23685c}
div.stButton>button[kind="primary"]{background:linear-gradient(90deg,#4085f5,#4ac8cb);border:0;color:#061322;font-weight:700;border-radius:10px;padding:.62rem 1.25rem}
div[data-testid="stTabs"] button{font-weight:600} [data-testid="stExpander"]{border:1px solid var(--line);border-radius:12px}
.source-card{padding:15px 17px;background:#101b2c;border:1px solid #223550;border-radius:14px;margin:9px 0}
.small-muted{color:#9aabc4;font-size:.88rem}
</style>
""", unsafe_allow_html=True)
if st.session_state.get("ui_theme") == "Light":
    st.markdown("""<style>
    .stApp{background:#f4f7fb;color:#15243a} h1,h2,h3{color:#10213b}
    [data-testid="stSidebar"]{background:#eaf0f8;border-right:1px solid #d3deeb}
    [data-testid="stMetric"]{background:#fff;border:1px solid #d7e0eb}
    [data-testid="stMetricValue"]{color:#10213b}.hero{background:linear-gradient(120deg,#e8f1ff,#f9fbfe);border-color:#d5e2f1}
    .hero p,.small-muted{color:#53657c}.source-card{background:#fff;border-color:#d8e2ee}
    [data-testid="stExpander"]{border-color:#d5dfeb}
    </style>""", unsafe_allow_html=True)


@st.cache_resource
def get_neo4j_manager():
    from src.graph.neo4j_manager import Neo4jManager
    return Neo4jManager.from_settings()


@st.cache_resource
def get_pipeline(top_k: int, graph_depth: int, expand_graph: bool, use_pagerank: bool, provider: str, model: str, temperature: float, max_tokens: int, similarity_threshold: float):
    from src.embeddings.embedding_manager import EmbeddingManager
    from src.rag.generator import LLMGenerator
    from src.rag.retriever import Retriever
    from src.optimization.graph_reranker import GraphReranker
    from src.rag.rag_pipeline import RAGPipeline
    gen = LLMGenerator(provider=provider, openai_api_key=settings.llm.openai_api_key,
        openai_model=model if provider == "openai" else settings.llm.openai_model, ollama_base_url=settings.llm.ollama_base_url,
        ollama_model=model or settings.llm.ollama_model, ollama_timeout=settings.llm.ollama_timeout,
        ollama_num_predict=max_tokens, ollama_think=settings.llm.ollama_think, temperature=temperature)
    manager = get_neo4j_manager()
    ret = Retriever(embedding_model=EmbeddingManager.from_defaults(), neo4j_manager=manager,
        top_k=top_k, graph_expansion_enabled=expand_graph, graph_expansion_depth=graph_depth,
        similarity_threshold=similarity_threshold)
    return RAGPipeline(retriever=ret, generator=gen, graph_reranker=GraphReranker(manager) if use_pagerank else None)


@st.cache_data(ttl=20)
def runtime_status():
    result = {"neo4j": False, "stats": None, "ollama": False, "models": []}
    try:
        m = get_neo4j_manager()
        result["neo4j"] = m.is_available()
        if result["neo4j"]:
            with m.session() as session:
                result["stats"] = m.get_statistics(session)
    except Exception as exc: result["neo4j_error"] = str(exc)
    try:
        base = str(settings.llm.ollama_base_url).rstrip("/")
        data = requests.get(base + "/api/tags", timeout=2).json()
        result["ollama"] = True
        result["models"] = [x.get("name", "") for x in data.get("models", [])]
    except Exception as exc: result["ollama_error"] = str(exc)
    return result


def read_json(paths):
    for path in paths:
        p = ROOT / path
        if p.exists():
            try: return json.loads(p.read_text(encoding="utf-8"))
            except Exception: pass
    return None


@st.cache_data
def article_rows():
    data = read_json(["data/processed/pubmed_5000_verified.json", "data/processed/articles.json", "data/processed/articles_with_entities.json", "data/raw/articles.json"])
    if isinstance(data, dict): data = data.get("articles", data.get("data", []))
    return data if isinstance(data, list) else []


def source_title(source):
    return source.get("title") or source.get("article_title") or "Untitled source record"


def render_sources(retrieved, validation):
    verified = set((validation or {}).get("verified_pmids", []))
    cited = set((validation or {}).get("cited_pmids", []))
    rows = list(retrieved or [])
    order = st.selectbox("Sort sources", ["Most relevant", "PMID", "Title"])
    if order == "PMID": rows.sort(key=lambda x: str(x.get("pmid") or x.get("article_id") or ""))
    elif order == "Title": rows.sort(key=lambda x: str(source_title(x)).lower())
    else: rows.sort(key=lambda x: float(x.get("combined_score") or 0), reverse=True)
    q = st.text_input("Filter retrieved sources", placeholder="Search title, PMID, or text")
    for i, row in enumerate(rows):
        pmid = str(row.get("pmid") or row.get("article_id") or "")
        haystack = " ".join(str(row.get(k) or "") for k in ("title", "article_title", "text", "pmid", "article_id")).lower()
        if q and q.lower() not in haystack: continue
        checked = pmid.removeprefix("PMID:") in verified
        status = "Citation verified" if checked else ("Cited but unverified" if pmid.removeprefix("PMID:") in cited else "Retrieved evidence")
        entities = ", ".join(str(x) for x in row.get("related_entities", [])[:5]) or "â€”"
        st.markdown(f'<div class="source-card"><div class="eyebrow">{html.escape(status)} Â· Source {i+1}</div><b>{html.escape(str(source_title(row)))}</b><div class="small-muted">PMID: {html.escape(pmid or "not supplied")} &nbsp; Â· &nbsp; Date: {html.escape(str(row.get("pub_date") or "â€”"))} &nbsp; Â· &nbsp; Chunk: {html.escape(str(row.get("chunk_id", "â€”")))}</div><div class="small-muted">Relevance {float(row.get("combined_score") or 0):.3f} Â· Vector similarity {float(row.get("vector_similarity") or 0):.3f} Â· Entities: {html.escape(entities)}</div></div>', unsafe_allow_html=True)
        with st.expander("Read source passage"):
            st.write(row.get("text") or "No passage text in retrieved record.")


def render_workspace():
    status = runtime_status()
    with st.sidebar:
        st.markdown("## GraphRAG")
        st.caption("Scientific literature · PubMed abstracts")
        page = st.radio("Navigation", PAGES, label_visibility="collapsed")
        st.divider()
        st.markdown("**Services**")
        st.caption(f"Neo4j: {'Online' if status['neo4j'] else 'Offline'}")
        st.caption(f"Ollama: {'Online' if status['ollama'] else 'Offline'}")
        st.caption(f"Embedding: {settings.embedding.model_name} ({settings.embedding.dimension}D)")
        st.caption(f"Model: {settings.llm.ollama_model if settings.llm.provider == 'ollama' else settings.llm.openai_model}")
        with st.expander("Retrieval settings", expanded=False):
            st.session_state["setting_top_k"] = st.slider("Retrieved passages (top-k)", 3, 20, int(st.session_state.get("setting_top_k", settings.retrieval.top_k)))
            st.session_state["setting_depth"] = st.slider("Graph expansion depth", 1, 3, int(st.session_state.get("setting_depth", settings.retrieval.graph_expansion_depth)))
            st.session_state["setting_expansion"] = st.toggle("Graph expansion", value=st.session_state.get("setting_expansion", True))
            st.session_state["setting_pagerank"] = st.toggle("PageRank reranking (GDS)", value=st.session_state.get("setting_pagerank", False))
            st.session_state["setting_temperature"] = st.slider("Generation temperature", 0.0, 1.0, float(st.session_state.get("setting_temperature", .2)), .05)
            st.session_state["setting_tokens"] = st.slider("Max generation tokens", 128, 2048, int(st.session_state.get("setting_tokens", settings.llm.ollama_num_predict)), 128)
    if page != "Research":
        return render_page(page, status)

    st.title("GraphRAG for Scientific Literature")
    st.caption("Explore scientific literature through semantic retrieval and connected evidence.")
    st.markdown('<div class="hero"><b>Semantic chunking · Neo4j knowledge graph · graph-enhanced retrieval · LLM generation</b><p>Ask a biomedical question over PubMed abstracts. The system retrieves evidence, expands the Neo4j subgraph, and generates a cited answer.</p></div>', unsafe_allow_html=True)
    with st.form("research_query", clear_on_submit=False):
        example = st.selectbox("Example question", ["Choose an example…"] + EXAMPLES)
        question = st.text_area("Scientific question", value="" if example == "Choose an example…" else example, height=92, placeholder="e.g. What is the relationship between obesity, insulin resistance, inflammation and type 2 diabetes?")
        c1,c2 = st.columns([1,5])
        submitted = c1.form_submit_button("Retrieve Evidence", type="primary")
        c2.caption("Answers are grounded in retrieved PubMed passages; PMID citations are validated against retrieved evidence.")
    if submitted and question.strip():
        with st.spinner("Searching the literature and assembling evidenceâ€¦"):
            try:
                top_k = int(st.session_state.get("setting_top_k", settings.retrieval.top_k))
                depth = int(st.session_state.get("setting_depth", settings.retrieval.graph_expansion_depth))
                expand = bool(st.session_state.get("setting_expansion", True))
                rerank = bool(st.session_state.get("setting_pagerank", False))
                provider = str(st.session_state.get("setting_provider", settings.llm.provider))
                model = str(st.session_state.get("setting_model", settings.llm.ollama_model))
                pipeline = get_pipeline(top_k, depth, expand, rerank, provider, model,
                    float(st.session_state.get("setting_temperature", .2)),
                    int(st.session_state.get("setting_tokens", settings.llm.ollama_num_predict)),
                    float(st.session_state.get("setting_similarity_threshold", settings.retrieval.semantic_similarity_threshold)))
                result = pipeline.answer_decomposed(question.strip(), top_k=top_k, expand_graph=expand)
                retrieved = result.get("retrieved") or []
                ids = [str(x.get("chunk_id")) for x in retrieved if x.get("chunk_id")]
                scores = {str(x.get("chunk_id")): float(x.get("combined_score") or 0) for x in retrieved}
                graph = {"nodes": [], "links": []}
                if status["neo4j"] and ids:
                    manager = get_neo4j_manager()
                    with manager.session() as session:
                        graph = manager.get_retrieved_subgraph(session, ids, scores, max_nodes=st.session_state.get("setting_nodes",120), max_edges=st.session_state.get("setting_edges",240), similarity_threshold=st.session_state.get("setting_similarity_threshold", settings.retrieval.semantic_similarity_threshold))
                    article_nodes = {str(node.get("article_id")): node for node in graph.get("nodes", []) if node.get("type") == "Article"}
                    for row in retrieved:
                        article = article_nodes.get(str(row.get("article_id") or ""))
                        if article:
                            row.setdefault("title", article.get("title"))
                            row.setdefault("pub_date", article.get("pub_date"))
                            row.setdefault("pmid", article.get("pmid"))
                            chunk_key = "Chunk|" + str(row.get("chunk_id") or "")
                            row["related_entities"] = [
                                node.get("label") for node in graph.get("nodes", [])
                                if node.get("type") in {"Disease", "Chemical", "Entity"}
                                and any(link.get("source") == chunk_key and link.get("target") == node.get("id") for link in graph.get("links", []))
                            ]
                st.session_state["last_result"] = result
                st.session_state["last_question"] = question.strip()
                st.session_state["last_graph"] = graph
                recent = st.session_state.get("recent_sessions", [])
                st.session_state["recent_sessions"] = ([{"question": question.strip(), "count": len(retrieved), "result": result, "graph": graph}] + [x for x in recent if x.get("question") != question.strip()])[:5]
            except Exception as exc:
                st.error(f"Unable to complete the literature search: {exc}")
    result = st.session_state.get("last_result")
    if result:
        question = st.session_state.get("last_question", "")
        validation = result.get("citation_validation") or {}
        retrieved = result.get("retrieved") or []
        st.markdown("---")
        st.markdown('<div class="eyebrow">Research brief</div>', unsafe_allow_html=True)
        st.subheader(question)
        tabs = st.tabs(["Answer", "Sources", "Knowledge graph", "Retrieval details"])
        with tabs[0]:
            if validation.get("citation_warning"):
                st.warning("Some citations could not be matched to retrieved PMIDs, or the answer does not cite retrieved PMIDs. The answer view marks unsupported IDs and keeps source records available below.")
            st.markdown(validation.get("display_answer") or result.get("answer") or "No answer was generated.")
            if validation.get("verified_pmids"):
                st.caption("Verified PMID references: " + ", ".join(validation["verified_pmids"]))
            cols = st.columns(3)
            cols[0].metric("Retrieved passages", len(retrieved))
            cols[1].metric("Verified citations", len(validation.get("verified_pmids", [])))
            cols[2].metric("Unsupported IDs", len(validation.get("unsupported_pmids", [])))
            if validation.get("verified_pmids"):
                st.markdown("**Citations used**")
                for pmid in validation["verified_pmids"]:
                    source = next((x for x in retrieved if str(x.get("pmid") or x.get("article_id") or "").removeprefix("PMID:") == pmid), {})
                    with st.expander(f"PMID:{pmid} Â· {source_title(source)}"):
                        st.write(source.get("text") or "Verified citation belongs to a retrieved article; passage text is listed under Sources.")
        with tabs[1]: render_sources(retrieved, validation)
        with tabs[2]:
            graph = st.session_state.get("last_graph") or {}
            if graph.get("nodes"):
                node_limit = st.slider("Visible nodes", 20, 150, min(120, len(graph["nodes"])), 10, key="graph_node_limit")
                edge_limit = st.slider("Visible edges", 20, 300, min(240, max(20, len(graph.get("links", [])))), 20, key="graph_edge_limit")
                payload = prepare_graph_payload(graph, node_limit, edge_limit)
                try:
                    st.components.v1.html(build_force_graph_html(payload, height=760), height=780, scrolling=False)
                except Exception as exc:
                    st.info(f"3D renderer unavailable; showing interactive 3D fallback. ({exc})")
                    st.plotly_chart(build_plotly_3d_fallback(payload), use_container_width=True)
                with st.expander("Accessible graph records"):
                    st.dataframe(payload.get("nodes", []), use_container_width=True, hide_index=True)
                    st.dataframe(payload.get("links", []), use_container_width=True, hide_index=True)
            else:
                st.info("No live graph neighborhood is available. Retrieved passages remain available in Sources.")
        with tabs[3]:
            retrieval = result.get("retrieved") or []
            st.markdown("**Query decomposition**")
            for i, sq in enumerate(result.get("subquestions") or [], 1):
                st.write(f"{i}. {sq}")
            st.markdown("**Retrieval summary**")
            st.caption(f"Retriever returned {len(retrieval)} passages. Graph expansion: {'enabled' if st.session_state.get('setting_expansion', True) else 'disabled'}. Evidence scores are shown in Sources.")
            for subq in result.get("subquestions") or []:
                with st.expander(str(subq)):
                    for row in (result.get("evidence_by_subquestion") or {}).get(subq, []):
                        st.write(row.get("text") or "")


def render_page(page, status):
    if page == "Evaluation":
        st.markdown('<div class="eyebrow">Assignment evaluation evidence</div>', unsafe_allow_html=True)
        st.title("Evaluation & reports")
        st.caption("Saved evaluation outputs from the completed 200-question benchmark. This page does not rerun evaluation.")
        a,b,c,d = st.columns(4)
        a.metric("Benchmark questions", "200")
        b.metric("ROUGE-L", "0.1987")
        c.metric("BERTScore F1", "0.5825")
        d.metric("Vector index", (status.get("stats") or {}).get("vector_index_status", "Offline"))
        st.caption("Generation metrics (saved): ROUGE-L 0.1987 · BERTScore P/R/F1 0.7134 / 0.4963 / 0.5825")
        eval_data = read_json(["reports/evaluation/current_graph_retrieval_comparison_200_20261210.json"])
        if eval_data and eval_data.get("summary"):
            import pandas as pd
            names = {"vector_only":"Vector only", "graph_expansion":"Graph expansion", "graph_expansion_pagerank":"Graph expansion + PageRank"}
            rows = [{"Strategy":names.get(k,k),"Recall@5":v.get("recall_at_5"),"Recall@10":v.get("recall_at_10"),"MRR":v.get("mrr")} for k,v in eval_data["summary"].items()]
            st.subheader("Retrieval strategy comparison (saved)")
            st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
            st.bar_chart(pd.DataFrame(rows).set_index("Strategy")[ ["Recall@5","Recall@10","MRR"] ])
            st.caption("Same live Neo4j graph, same 200 PMID-matched questions, top-k=10. PageRank retains Recall@10 but lowers Recall@5 and MRR in this experiment.")
        st.subheader("Chunking strategy results (saved)")
        st.dataframe([
            {"Strategy":"Fixed token","Recall@5":0.7093,"Recall@10":0.7724,"MRR":0.9736},
            {"Strategy":"Sentence boundary","Recall@5":0.6744,"Recall@10":0.7548,"MRR":0.9830},
            {"Strategy":"Semantic","Recall@5":0.3281,"Recall@10":0.4346,"MRR":0.9708},
        ], use_container_width=True, hide_index=True)
        st.caption("Chunking comparison uses saved local-corpus evaluation; retrieval comparison above uses the live Neo4j graph.")
        x,y,z=st.columns(3); x.metric("Citations matched", "178"); y.metric("Uncited answers", "18"); z.metric("Unsupported citations", "4")
        st.caption("Citation audit is historical report data. Live answers validate displayed PMID citations against retrieved evidence.")
        report = ROOT / "reports" / "evaluation"
        files = sorted(report.glob("*.json")) if report.exists() else []
        with st.expander("Saved evaluation/report artifacts"):
            for f in files[:40]:
                st.caption(f"{f.relative_to(ROOT)} · {f.stat().st_size:,} bytes")
    elif page == "Dataset & System":
        st.markdown('<div class="eyebrow">Dataset and runtime</div>', unsafe_allow_html=True)
        st.title("Dataset & system")
        rows = article_rows()
        stats = status.get("stats") or {}
        a,b,c,d = st.columns(4)
        a.metric("Source article records", f"{len(rows):,}" if rows else "5,000")
        b.metric("Neo4j articles", f"{stats.get('article_count',0):,}" if status['neo4j'] else "Offline")
        c.metric("Neo4j chunks", f"{stats.get('chunk_count',0):,}" if status['neo4j'] else "Offline")
        d.metric("Neo4j entities", f"{stats.get('entity_count',0):,}" if status['neo4j'] else "Offline")
        st.caption("Corpus: 5,000 verified PubMed articles; evaluation: 200 PMID-matched PubMedQA questions. Neo4j counts reflect the loaded graph.")
        chunk_stats = read_json(["reports/comparisons/pubmed_verified_chunk_statistics.json"])
        if chunk_stats:
            with st.expander("Chunking statistics (saved)"):
                st.json(chunk_stats)
        if rows:
            q=st.text_input("Search source articles", placeholder="PMID, title, abstract")
            frame = rows
            if q: frame=[r for r in rows if q.lower() in json.dumps(r,ensure_ascii=False).lower()]
            st.dataframe(frame[:200], use_container_width=True, hide_index=True)
            st.caption(f"Showing up to 200 of {len(frame):,} matching records.")
        st.subheader("Runtime status")
        c1,c2 = st.columns(2)
        c1.write(f"Neo4j: {'Online' if status['neo4j'] else 'Offline'}")
        c2.write(f"Ollama: {'Online' if status['ollama'] else 'Offline'}")
        st.write("Embedding model:", settings.embedding.model_name, f"({settings.embedding.dimension} dimensions)")
        st.write("Generation model:", settings.llm.ollama_model if settings.llm.provider == 'ollama' else settings.llm.openai_model)
        if status.get("models"): st.write("Installed Ollama models:", ", ".join(status["models"]))
        if status.get("stats"):
            with st.expander("Neo4j graph statistics"):
                st.json(status["stats"])
        if status.get("neo4j_error"): st.caption("Neo4j connection note: " + status["neo4j_error"])
    else:
        st.info("Select Research to ask a scientific question.")

if __name__ == "__main__":
    render_workspace()

