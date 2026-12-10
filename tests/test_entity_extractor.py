from types import SimpleNamespace

from src.graph.entity_extractor import EntityExtractor


class FakePipeline:
    def __init__(self):
        self.batch_size = None

    def pipe(self, texts, batch_size):
        self.batch_size = batch_size
        for text in texts:
            yield SimpleNamespace(
                ents=[
                    SimpleNamespace(text=" Obesity ", label_="ENTITY"),
                    SimpleNamespace(text="obesity", label_="ENTITY"),
                    SimpleNamespace(text="diabetes", label_="ENTITY"),
                ]
            )


def test_extract_from_chunks_batches_model_inference_and_normalizes_mentions():
    extractor = EntityExtractor.__new__(EntityExtractor)
    extractor.nlp = FakePipeline()

    mentions = extractor.extract_from_chunks(
        [
            {"chunk_id": "c1", "text": "first passage"},
            {"chunk_id": "empty", "text": " "},
            {"chunk_id": "c2", "text": "second passage"},
        ]
    )

    assert extractor.nlp.batch_size == 128
    assert [row["chunk_id"] for row in mentions] == ["c1", "c1", "c2", "c2"]
    assert [row["normalized_name"] for row in mentions] == [
        "obesity",
        "diabetes",
        "obesity",
        "diabetes",
    ]


def test_supported_biomedical_labels_override_generic_entity_without_invention():
    generic_doc = SimpleNamespace(
        ents=[
            SimpleNamespace(text="diabetes", label_="ENTITY"),
            SimpleNamespace(text="untyped concept", label_="ENTITY"),
        ]
    )
    typed_doc = SimpleNamespace(
        ents=[
            SimpleNamespace(text="diabetes", label_="DISEASE"),
            SimpleNamespace(text="aspirin", label_="CHEMICAL"),
        ]
    )

    entities = EntityExtractor._extract_from_doc(generic_doc, typed_doc)
    by_name = {entity["normalized_name"]: entity["type"] for entity in entities}

    assert by_name == {
        "diabetes": "DISEASE",
        "untyped concept": "ENTITY",
        "aspirin": "CHEMICAL",
    }
