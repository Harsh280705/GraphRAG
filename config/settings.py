"""Central configuration for the GraphRAG project."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


BASE_DIR = Path(__file__).resolve().parent.parent


def _get_str(key: str, default: str) -> str:
    return os.environ.get(key, default)


def _get_int(key: str, default: int) -> int:
    try:
        return int(os.environ.get(key, str(default)))
    except (ValueError, TypeError):
        return default


def _get_float(key: str, default: float) -> float:
    try:
        return float(os.environ.get(key, str(default)))
    except (ValueError, TypeError):
        return default


def _get_bool(key: str, default: bool) -> bool:
    return os.environ.get(key, str(default)).strip().lower() in {"true", "1", "yes", "y"}


@dataclass(frozen=True)
class Neo4jConfig:
    uri: str = _get_str("NEO4J_URI", "bolt://localhost:7687")
    username: str = _get_str("NEO4J_USERNAME", "neo4j")
    password: str = _get_str("NEO4J_PASSWORD", "your_password_here")
    database: str = _get_str("NEO4J_DATABASE", "neo4j")


@dataclass(frozen=True)
class LLMConfig:
    provider: str = _get_str("LLM_PROVIDER", "openai")
    openai_api_key: str = _get_str("OPENAI_API_KEY", "")
    openai_model: str = _get_str("OPENAI_MODEL", "gpt-4o-mini")
    ollama_base_url: str = _get_str("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_model: str = _get_str("OLLAMA_MODEL", "llama3.1:8b")
    ollama_timeout: float = _get_float("OLLAMA_TIMEOUT", 300.0)
    ollama_num_predict: int = _get_int("OLLAMA_NUM_PREDICT", 512)
    ollama_think: str = _get_str("OLLAMA_THINK", "false")


@dataclass(frozen=True)
class EmbeddingConfig:
    model_name: str = _get_str("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    dimension: int = _get_int("EMBEDDING_DIM", 384)
    batch_size: int = _get_int("EMBEDDING_BATCH_SIZE", 32)


@dataclass(frozen=True)
class RetrievalConfig:
    top_k: int = _get_int("RETRIEVAL_TOP_K", 5)
    graph_expansion_enabled: bool = _get_bool("GRAPH_EXPANSION_ENABLED", True)
    graph_expansion_depth: int = _get_int("GRAPH_EXPANSION_DEPTH", 2)
    semantic_similarity_threshold: float = float(
        _get_str("SEMANTIC_SIMILARITY_THRESHOLD", "0.85")
    )


@dataclass(frozen=True)
class ChunkingConfig:
    token_limit: int = _get_int("CHUNK_TOKEN_LIMIT", 100)
    strategy: str = _get_str("CHUNK_STRATEGY", "semantic")
    fixed_token_chunk_size: int = _get_int("FIXED_TOKEN_CHUNK_SIZE", 100)
    sentence_chunk_token_limit: int = _get_int("SENTENCE_CHUNK_TOKEN_LIMIT", 100)
    semantic_cluster_min_samples: int = _get_int("SEMANTIC_CLUSTER_MIN_SAMPLES", 2)


@dataclass(frozen=True)
class DatasetConfig:
    sample_size: int = _get_int("DATASET_SAMPLE_SIZE", 5000)
    random_seed: int = _get_int("DATASET_RANDOM_SEED", 42)
    eval_sample_size: int = _get_int("EVAL_SAMPLE_SIZE", 200)
    manual_comparison_size: int = _get_int("MANUAL_COMPARISON_SIZE", 10)


@dataclass(frozen=True)
class ClusteringConfig:
    algorithm: str = _get_str("CLUSTERING_ALGORITHM", "hdbscan")
    model: str = _get_str("CLUSTERING_MODEL", "hdbscan")
    hdbscan_min_cluster_size: int = _get_int("HDBSCAN_MIN_CLUSTER_SIZE", 5)
    aggregation_linkage: str = _get_str("AGGREGATION_LINKAGE", "euclidean")
    aggregation_metric: str = _get_str("AGGREGATION_METRIC", "cosine")


@dataclass(frozen=True)
class AppConfig:
    title: str = _get_str("APP_TITLE", "GraphRAG for Scientific Literature")
    description: str = _get_str(
        "APP_DESCRIPTION",
        "Retrieval-Augmented Generation system for PubMed scientific abstracts",
    )
    log_level: str = _get_str("LOG_LEVEL", "INFO")
    log_file: str = _get_str("LOG_FILE", "logs/graphrag.log")


@dataclass(frozen=True)
class Settings:
    neo4j: Neo4jConfig = field(default_factory=Neo4jConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    embedding: EmbeddingConfig = field(default_factory=EmbeddingConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    dataset: DatasetConfig = field(default_factory=DatasetConfig)
    clustering: ClusteringConfig = field(default_factory=ClusteringConfig)
    app: AppConfig = field(default_factory=AppConfig)


settings = Settings()
