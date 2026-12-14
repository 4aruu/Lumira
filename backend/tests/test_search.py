"""US2 (T020): hybrid keyword + meaning search, project routing and the relevance gate."""

import pytest

from tests.pdf_maker import filler, make_pdf

GUARD = [
    [
        "GUARD: Gunshot Recognition Device",
        "1. Power",
        "The node runs from a lithium battery charged by a small panel.",
        *filler("power", 3),
        "2. Radio",
        "Alerts travel over LoRaWAN to the gateway at the ranger station.",
        *filler("radio", 3),
        "3. Detection",
        "A TinyML model hears gunshots and ignores thunder.",
        *filler("detection", 3),
    ]
]
FOOD = [
    [
        "NutriSwap: Sustainable Food Discovery",
        "1. Swaps",
        "NutriSwap suggests a greener food when you scan a barcode.",
        *filler("swap", 4),
    ]
]


@pytest.fixture
def booth(migrated_db, tmp_path):
    from rag import index

    folder = tmp_path / "Dataset"
    folder.mkdir(exist_ok=True)  # isolated_storage may have made it
    index.index_pdf(make_pdf(folder / "GUARDdataset.pdf", GUARD))
    index.index_pdf(make_pdf(folder / "NutriSwapDataset.pdf", FOOD))
    return folder


def _texts(hits):
    from rag import store

    return [row.text for row in store.passages([hit.passage_id for hit in hits])]


def test_an_exact_word_ranks_the_keyword_passage_first(booth):
    from rag.search import search

    hits = search("LoRaWAN", ["GUARDdataset.pdf"])
    assert hits[0].keyword
    assert "LoRaWAN" in _texts(hits)[0]


def test_meaning_finds_a_passage_without_the_words(booth, fake_embedder, monkeypatch):
    from rag.search import search

    # The fake embedder is bag-of-words, so make "solar" mean the same as "panel".
    original = fake_embedder._vector
    monkeypatch.setattr(
        fake_embedder, "_vector", lambda text: original(text.replace("solar", "panel"))
    )
    hits = search("is it solar", ["GUARDdataset.pdf"])
    assert any("panel" in text for text in _texts(hits[:4]))


def test_reciprocal_rank_fusion_with_k_60():
    from rag.search import fuse

    fused = fuse([[1, 2, 3], [3, 1]])
    expected = {1: 1 / 61 + 1 / 62, 2: 1 / 62, 3: 1 / 63 + 1 / 61}
    assert [passage_id for passage_id, _ in fused] == sorted(expected, key=lambda i: -expected[i])
    assert dict(fused) == pytest.approx(expected)


@pytest.mark.parametrize(
    "question",
    ['say "hi', "gun*", "thunder NEAR gunshot", "-gunshot", "AND OR NOT", "(", "", "   ", "^"],
)
def test_search_operators_typed_by_a_visitor_never_break_it(booth, question):
    from rag.search import search

    search(question, ["GUARDdataset.pdf"])  # must not raise


def test_only_the_given_projects_are_searched(booth):
    from rag.search import search

    hits = search("greener food barcode", ["GUARDdataset.pdf"])
    assert {hit.project for hit in hits} == {"GUARDdataset.pdf"}
    assert search("anything", []) == []


def test_only_active_versions_are_searched(booth):
    from rag import index
    from rag.search import search

    make_pdf(
        booth / "GUARDdataset.pdf",
        [["GUARD", "1. New", "Now it hears chainsaws.", *filler("v2", 4)]],
    )
    index.index_pdf(booth / "GUARDdataset.pdf")
    assert not any("LoRaWAN" in text for text in _texts(search("LoRaWAN", ["GUARDdataset.pdf"])))


def test_hits_report_their_scores(booth):
    from rag.search import search

    hits = search("LoRaWAN gateway", ["GUARDdataset.pdf"], k=3)
    assert len(hits) <= 3
    assert all(hit.score > 0 for hit in hits)
    assert [hit.score for hit in hits] == sorted((hit.score for hit in hits), reverse=True)
    assert all(-1.0 <= hit.cosine <= 1.0 for hit in hits)


# --- routing ------------------------------------------------------------------------------


def test_a_named_project_is_added_when_allowed(booth):
    from rag.search import route_projects

    projects = route_projects("how is this like nutriswap", "GUARDdataset.pdf", lambda p: True)
    assert projects == ["GUARDdataset.pdf", "NutriSwapDataset.pdf"]


def test_a_named_project_is_not_added_when_not_allowed(booth):
    from rag.search import route_projects

    projects = route_projects("how is this like nutriswap", "GUARDdataset.pdf", lambda p: False)
    assert projects == ["GUARDdataset.pdf"]


def test_an_unnamed_project_is_not_added(booth):
    from rag.search import route_projects

    assert route_projects("how does it work", "GUARDdataset.pdf", lambda p: True) == [
        "GUARDdataset.pdf"
    ]


def test_the_title_names_a_project_too(booth):
    from rag import index
    from rag.search import route_projects

    # The file name says nothing; the title's name ("AgriChain") does.
    index.index_pdf(
        make_pdf(booth / "Project7.pdf", [["AgriChain: Farm to Market", *filler("farm", 6)]])
    )
    projects = route_projects("and agrichain?", "GUARDdataset.pdf", lambda p: True)
    assert projects == ["GUARDdataset.pdf", "Project7.pdf"]


def test_a_common_word_in_a_long_title_does_not_route(booth):
    from rag.search import route_projects

    # Only a title's short name routes, never a word from its description.
    assert route_projects("does it use a device", "NutriSwapDataset.pdf", lambda p: True) == [
        "NutriSwapDataset.pdf"
    ]


def test_all_projects_chat_searches_every_allowed_project(booth):
    from rag.search import route_projects

    allowed = {"NutriSwapDataset.pdf"}
    assert route_projects("what is this", None, allowed.__contains__) == ["NutriSwapDataset.pdf"]


# --- the relevance gate -------------------------------------------------------------------


@pytest.fixture
def relevance_min(monkeypatch, settings_env):
    from core.config import get_settings

    def set_min(value: str) -> None:
        monkeypatch.setenv("RAG_RELEVANCE_MIN", value)
        get_settings.cache_clear()

    yield set_min
    get_settings.cache_clear()


def _hit(keyword, cosine):
    from rag.search import Hit

    return Hit(passage_id=1, project="A.pdf", score=0.01, keyword=keyword, cosine=cosine)


def test_nothing_found_is_not_relevant():
    from rag.search import relevant

    assert not relevant([])


def test_a_keyword_hit_is_relevant(relevance_min):
    from rag.search import relevant

    relevance_min("0.9")
    assert relevant([_hit(keyword=True, cosine=0.1)])


def test_a_close_meaning_is_relevant(relevance_min):
    from rag.search import relevant

    relevance_min("0.5")
    assert relevant([_hit(keyword=False, cosine=0.6)])


def test_neither_keyword_nor_close_meaning_is_not_relevant(relevance_min):
    from rag.search import relevant

    relevance_min("0.5")
    assert not relevant([_hit(keyword=False, cosine=0.4), _hit(keyword=True, cosine=0.9)])
