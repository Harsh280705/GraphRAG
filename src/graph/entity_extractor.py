"""Scientific entity extraction using spaCy en_core_sci_sm."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


class EntityExtractor:
    """Extracts biomedical entities from chunk text using spaCy."""

    DEFAULT_ALLOWED_TYPES = [
        "DISEASE",
        "CONDITION",
        "CHEMICAL",
        "PROCESS",
        "GENE",
        "PROTEIN",
        "TREATMENT",
        "THERAPY",
        "IMMUNE",
        "CELL",
    ]

    def __init__(self, model_name: str = "en_core_sci_sm") -> None:
        import spacy

        self.model_name = model_name
        self.nlp = spacy.load(model_name)
        self.biomedical_nlp = None
        configured_path = os.environ.get("BIOMEDICAL_NER_MODEL_PATH", "").strip()
        local_path = Path(configured_path) if configured_path else (
            Path(__file__).resolve().parents[2]
            / "models"
            / "en_ner_bc5cdr_md-0.5.4"
            / "en_ner_bc5cdr_md"
            / "en_ner_bc5cdr_md-0.5.4"
        )
        if local_path.is_dir():
            self.biomedical_nlp = spacy.load(str(local_path))
        else:
            try:
                self.biomedical_nlp = spacy.load("en_ner_bc5cdr_md")
            except OSError:
                # Keep SciSpacy predictions as generic ENTITY when the optional
                # disease/chemical model has not been downloaded.
                pass

    def extract(self, text: str) -> list[dict]:
        """Return normalized entities found in the given text."""
        if not text or not str(text).strip():
            return []
        doc = self.nlp(str(text))
        biomedical_nlp = getattr(self, "biomedical_nlp", None)
        typed_doc = biomedical_nlp(str(text)) if biomedical_nlp else None
        return self._extract_from_doc(doc, typed_doc)

    @staticmethod
    def _extract_from_doc(doc, biomedical_doc=None) -> list[dict]:
        entities: dict[str, dict] = {}
        predictions = [(ent, (ent.label_ or "").upper()) for ent in doc.ents]
        for ent in getattr(biomedical_doc, "ents", ()):
            label = (ent.label_ or "").upper()
            if label in {"DISEASE", "CHEMICAL"}:
                predictions.append((ent, label))
        for ent, label in predictions:
            if not label or label == "O":
                continue
            name = str(ent.text).strip()
            norm = " ".join(name.casefold().split())
            if not norm:
                continue
            value = {"name": name, "normalized_name": norm, "type": label}
            current = entities.get(norm)
            if current is None or (
                current["type"] == "ENTITY" and label in {"DISEASE", "CHEMICAL"}
            ):
                entities[norm] = value
        return list(entities.values())

    def extract_from_chunks(self, chunks: list) -> list[dict]:
        """Return mention rows linking chunk_id to extracted entities."""
        valid_chunks = [
            (chunk, str(chunk.get("text") or ""))
            for chunk in chunks or []
            if str(chunk.get("text") or "").strip()
        ]
        mentions = []
        texts = [text for _, text in valid_chunks]
        basic_docs = self.nlp.pipe(iter(texts), batch_size=128)
        biomedical_nlp = getattr(self, "biomedical_nlp", None)
        if biomedical_nlp is not None:
            typed_docs = biomedical_nlp.pipe(iter(texts), batch_size=128)
            docs = zip(basic_docs, typed_docs)
        else:
            docs = ((doc, None) for doc in basic_docs)
        for (chunk, _), (doc, typed_doc) in zip(valid_chunks, docs):
            chunk_id = str(chunk.get("chunk_id") or "")
            for entity in self._extract_from_doc(doc, typed_doc):
                mentions.append(
                    {
                        "chunk_id": chunk_id,
                        "entity_name": entity["name"],
                        "normalized_name": entity["normalized_name"],
                        "entity_type": entity["type"],
                    }
                )
        return mentions
