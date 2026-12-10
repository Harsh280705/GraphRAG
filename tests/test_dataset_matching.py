from scripts.download_data import save_matched


def test_pubmedqa_matching_uses_pubmed_identifiers_only():
    questions = [
        {
            "pubid": 42,
            "question": "Question with a real PubMed identifier?",
            "contexts": ["verified abstract context"],
            "long_answer": "Answer",
        },
        {
            "pubid": 43,
            "question": "Must not match by similar text?",
            "contexts": ["shared abstract context"],
            "long_answer": "Answer",
        },
    ]
    articles = [
        {
            "article_id": "PMID:42",
            "abstract": "verified abstract context",
        },
        {
            "article_id": "SHA:generated-fingerprint",
            "abstract": "shared abstract context",
        },
    ]

    matched = save_matched(questions, articles)

    assert len(matched) == 1
    assert matched[0]["article_id"] == "PMID:42"


def test_pubmedqa_matching_accepts_numeric_pubmed_id_fields():
    matched = save_matched(
        [{"pubid": 123, "question": "Question", "contexts": []}],
        [{"PMID": 123, "abstract": "The PubMed article."}],
    )

    assert len(matched) == 1
    assert matched[0]["article_id"] == "PMID:123"
