from src.optimization.query_decomposer import QueryDecomposer
from src.rag.rag_pipeline import RAGPipeline


class FakeGenerator:
    def __init__(self, response):
        self.response = response
        self.prompts = []

    def generate_text(self, prompt, system_instruction=None):
        self.prompts.append(prompt)
        return self.response


def test_query_decomposer_uses_decomposition_prompt_and_deduplicates():
    generator = FakeGenerator(
        "1. How does obesity affect insulin resistance?\n"
        "2. What role does inflammation play?\n"
        "3. How does obesity affect insulin resistance?"
    )

    questions = QueryDecomposer(generator).decompose("Complex question")

    assert len(questions) == 2
    assert "Break the following scientific research question" in generator.prompts[0]


def test_query_decomposer_falls_back_to_original_question_only_when_unparseable():
    original = "How is inflammation connected to insulin resistance?"
    questions = QueryDecomposer(FakeGenerator("No list was returned.")).decompose(original)

    assert questions == [original]


def test_pipeline_retrieves_and_deduplicates_evidence_for_subquestions():
    class Retriever:
        def __init__(self):
            self.queries = []

        def retrieve(self, question, top_k, expand_graph):
            self.queries.append(question)
            return [
                {
                    "chunk_id": "shared",
                    "article_id": "PMID:1",
                    "text": "Evidence",
                    "combined_score": 0.8,
                }
            ]

    class PipelineGenerator(FakeGenerator):
        def generate(self, question, chunks):
            return {"answer": "Grounded answer", "sources": chunks}

    generator = PipelineGenerator("1. First subquestion?\n2. Second subquestion?")
    retriever = Retriever()
    result = RAGPipeline(retriever, generator).answer_decomposed("Complex question")

    assert retriever.queries == ["First subquestion?", "Second subquestion?"]
    assert len(result["retrieved"]) == 1
    assert result["answer"] == "Grounded answer"
    assert len(result["evidence_by_subquestion"]) == 2


def test_pipeline_skips_graph_reranking_when_graph_expansion_is_disabled():
    class Retriever:
        def retrieve(self, question, top_k, expand_graph):
            return [{"chunk_id": "vector-result", "combined_score": 0.8}]

    class Reranker:
        calls = 0

        def rerank(self, question, retrieved, top_k):
            self.calls += 1
            return retrieved

    class AnswerGenerator(FakeGenerator):
        def generate(self, question, chunks):
            return {"answer": "Answer", "sources": chunks}

    reranker = Reranker()
    pipeline = RAGPipeline(
        Retriever(), AnswerGenerator(""), graph_reranker=reranker
    )

    result = pipeline.answer("Question", expand_graph=False)

    assert result["retrieved"][0]["chunk_id"] == "vector-result"
    assert reranker.calls == 0
