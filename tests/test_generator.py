from types import SimpleNamespace

from src.rag.generator import LLMGenerator


class FakeOllamaClient:
    def __init__(self, response):
        self.response = response

    def chat(self, **kwargs):
        return self.response


def make_ollama_generator(response):
    generator = LLMGenerator.__new__(LLMGenerator)
    generator.provider = "ollama"
    generator.client = FakeOllamaClient(response)
    generator.ollama_model = "test-model"
    return generator


def test_ollama_generator_reads_dictionary_response():
    generator = make_ollama_generator(
        {"message": {"role": "assistant", "content": "Verified answer"}}
    )

    assert generator.generate_text("question") == "Verified answer"


def test_ollama_generator_reads_object_response():
    generator = make_ollama_generator(
        SimpleNamespace(message=SimpleNamespace(content="Verified answer"))
    )

    assert generator.generate_text("question") == "Verified answer"


def test_ollama_generator_rejects_malformed_response():
    generator = make_ollama_generator({"message": {"content": None}})

    try:
        generator.generate_text("question")
    except TypeError as exc:
        assert str(exc) == "Ollama response did not contain message content"
    else:
        raise AssertionError("Malformed Ollama response was silently accepted")
