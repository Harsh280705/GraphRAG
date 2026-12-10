from scripts.prepare_pubmedqa_corpus import normalize_pmid, parse_pubmed_articles


def test_normalize_pmid_rejects_non_numeric_fingerprints():
    assert normalize_pmid("PMID:00123") == "PMID:123"
    assert normalize_pmid("SHA:123") is None
    assert normalize_pmid("0") is None


def test_pubmed_parser_keeps_only_real_ids_with_abstracts():
    xml = b"""<PubmedArticleSet>
      <PubmedArticle>
        <MedlineCitation><PMID>12345</PMID><Article>
          <ArticleTitle>Study title</ArticleTitle>
          <Journal><JournalIssue><PubDate><Year>2020</Year></PubDate></JournalIssue></Journal>
          <Abstract><AbstractText Label="BACKGROUND">Real abstract.</AbstractText></Abstract>
        </Article></MedlineCitation>
      </PubmedArticle>
      <PubmedArticle>
        <MedlineCitation><PMID>67890</PMID><Article>
          <ArticleTitle>No abstract</ArticleTitle>
        </Article></MedlineCitation>
      </PubmedArticle>
    </PubmedArticleSet>"""

    articles = parse_pubmed_articles(xml)

    assert list(articles) == ["PMID:12345"]
    assert articles["PMID:12345"]["abstract"] == "BACKGROUND: Real abstract."
    assert articles["PMID:12345"]["pub_date"] == "2020"
