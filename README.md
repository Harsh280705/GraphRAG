# GraphRAG for Scientific Literature

A Python-based scientific research assistant that combines semantic search, Neo4j knowledge graphs and LLMs to retrieve scientific evidence and generate grounded answers from PubMed literature.

## Features

- 5,000 verified PubMed research articles.
- Fixed, sentence-based and semantic chunking.
- MiniLM embeddings (384 dimensions).
- Neo4j knowledge graph and vector search.
- Graph-enhanced retrieval and PageRank reranking.
- Query decomposition and evidence-based answer generation.
- PubMedQA evaluation with Recall@5, Recall@10, MRR, ROUGE-L and BERTScore.
- Interactive Streamlit interface with a 3D knowledge graph.

## Tech Stack

Python · Streamlit · Neo4j · Sentence Transformers · Ollama · Qwen3 · Three.js · PyTorch

## Requirements

- Python 3.11+
- Neo4j 5.26+ with APOC and Graph Data Science plugins
- Ollama with `qwen3:8b`

## Installation

Clone the repository:

```powershell
git clone https://github.com/Harsh280705/GraphRAG.git
cd GraphRAG
```

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Configure environment variables:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and configure your Neo4j connection:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=neo4j

LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen3:8b
```

## Start Services

Start Neo4j with APOC and GDS enabled.

Start Ollama:

```powershell
ollama serve
ollama pull qwen3:8b
```

For a fresh installation, build the knowledge graph using the included verified dataset:

```powershell
python scripts/build_graph.py --articles data/processed/pubmed_5000_verified.json --chunks data/chunks/pubmed_verified_semantic_chunks.jsonl
```

The local Neo4j database is not included in the repository.

## Run the Application

```powershell
streamlit run app.py
```

Open:

http://localhost:8501

## Run Tests

```powershell
python -m pytest -q
```

## Project Structure

```text
GraphRAG/
├── app.py
├── config/
├── src/
│   ├── chunking/
│   ├── graph/
│   ├── retrieval/
│   ├── generation/
│   ├── evaluation/
│   └── visualization/
├── data/
├── scripts/
├── reports/
├── tests/
├── notebooks/
├── requirements.txt
└── README.md
```

## Notes

- The verified PubMed dataset and chunk files are included in the project.
- Neo4j database files, virtual environments and credentials are excluded.
- MiniLM is used to maintain compatibility with the existing 384-dimensional vector index.
- Never commit `.env` or API credentials.

## Author

**Harsh**

GitHub: https://github.com/Harsh280705
