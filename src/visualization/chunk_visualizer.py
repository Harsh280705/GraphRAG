"""Chunk embedding visualization using t-SNE."""

from __future__ import annotations

from pathlib import Path


class ChunkVisualizer:
    """Visualizes sentence/chunk embeddings with t-SNE."""

    def __init__(self) -> None:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from sklearn.manifold import TSNE

        self.plt = plt
        self.TSne = TSNE

    def plot_t_sne(
        self,
        embeddings: list,
        cluster_labels: list,
        output_path: Path,
        perplexity: int = 5,
        random_state: int = 42,
    ) -> str:
        import matplotlib.pyplot as plt
        from sklearn.manifold import TSNE

        if not embeddings:
            return ""
        import numpy as np

        matrix = np.asarray(embeddings, dtype=float)
        if matrix.ndim != 2 or matrix.shape[0] < 3:
            raise ValueError("t-SNE requires at least three embedding vectors")
        tsne = TSNE(
            n_components=2,
            perplexity=min(max(2, int(perplexity)), matrix.shape[0] - 1),
            random_state=random_state,
        )
        coords = tsne.fit_transform(matrix)
        labels = list(cluster_labels or [0] * len(embeddings))
        plt.figure(figsize=(10, 8))
        scatter = plt.scatter(coords[:, 0], coords[:, 1], c=list(map(int, labels)), cmap="viridis")
        plt.colorbar(scatter)
        plt.xlabel("t-SNE dimension 1")
        plt.ylabel("t-SNE dimension 2")
        plt.title("Semantic chunk embeddings")
        plt.tight_layout()
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        plt.savefig(str(output_path), dpi=150)
        plt.close()
        return str(output_path)
