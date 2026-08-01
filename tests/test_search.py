from app.services.search import BM25, tokenize


def test_bm25_ranks_relevant_document_first() -> None:
    documents = [
        tokenize("create user account service"),
        tokenize("delete invoice payment"),
        tokenize("user profile settings"),
    ]
    bm25 = BM25(documents)
    scores = [bm25.score(tokenize("create user"), index) for index in range(len(documents))]
    assert scores[0] == max(scores)
    assert scores[0] > scores[1]
