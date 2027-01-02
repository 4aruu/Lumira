"""US1 (T005): a PDF becomes titled, sectioned passages whose every line knows its page."""

import pytest

from tests.pdf_maker import filler, make_pdf


def _parse(tmp_path, pages, name="Guard.pdf"):
    from rag.parse import parse_pdf

    return parse_pdf(make_pdf(tmp_path / name, pages))


def test_sections_come_from_headings(tmp_path):
    parsed = _parse(
        tmp_path,
        [
            ["GUARD Acoustic Monitor", "1. Introduction", *filler("forest", 3)],
            ["2. Hardware", "It runs on an ESP32 board.", *filler("board", 2)],
        ],
    )
    sections = [passage.section for passage in parsed.passages]
    assert "1. Introduction" in sections
    assert "2. Hardware" in sections
    hardware = next(p for p in parsed.passages if p.section == "2. Hardware")
    assert any("ESP32" in text for _, text in hardware.lines)


def test_every_line_keeps_its_page(tmp_path):
    parsed = _parse(
        tmp_path,
        [
            ["1. Start", "Alpha fact is on page one.", *filler("first", 2)],
            ["2. Later", "Beta fact is on page two.", *filler("second", 2)],
        ],
    )
    pages = {text: page for passage in parsed.passages for page, text in passage.lines}
    assert pages["Alpha fact is on page one."] == 1
    assert pages["Beta fact is on page two."] == 2
    later = next(p for p in parsed.passages if p.section == "2. Later")
    assert (later.page_start, later.page_end) == (2, 2)
    assert parsed.page_count == 2


def test_passages_are_about_a_thousand_characters_and_never_split_a_line(tmp_path):
    lines = filler("sensor", 60)
    parsed = _parse(tmp_path, [["1. Sensors", *lines[:30]], lines[30:]])
    assert len(parsed.passages) > 2
    for passage in parsed.passages:
        assert len(passage.text) <= 1000 + 80  # one line may carry it past the target
    kept = {text for passage in parsed.passages for _, text in passage.lines}
    assert set(lines) <= kept  # whole lines, none cut


def test_consecutive_passages_overlap_by_one_line(tmp_path):
    parsed = _parse(tmp_path, [["1. Sensors", *filler("sensor", 50)]])
    first, second = parsed.passages[0], parsed.passages[1]
    assert first.lines[-1] == second.lines[0]


def test_repeated_header_and_footer_lines_are_dropped(tmp_path):
    words = ["alpha", "beta", "gamma", "delta"]
    pages = [
        ["Lumira Booth Pack", f"The {word} fact stands alone.", *filler(word, 2), f"Page {n}"]
        for n, word in enumerate(words, 1)
    ]
    parsed = _parse(tmp_path, pages)
    texts = [text for passage in parsed.passages for _, text in passage.lines]
    assert not any(text.startswith("Page ") for text in texts)
    assert "Lumira Booth Pack" not in texts
    assert "The gamma fact stands alone." in texts


def test_title_is_the_first_heading(tmp_path):
    parsed = _parse(tmp_path, [["GUARD Acoustic Monitor", "1. Introduction", *filler("x", 3)]])
    assert parsed.title == "GUARD Acoustic Monitor"


def test_title_falls_back_to_the_file_name(tmp_path):
    parsed = _parse(
        tmp_path, [[*filler("plain", 6)]], name="AgriChain.pdf"
    )  # sentences only, no heading
    assert parsed.title == "AgriChain"


def test_context_header_names_title_and_section(tmp_path):
    parsed = _parse(tmp_path, [["GUARD Acoustic Monitor", "1. Introduction", *filler("x", 3)]])
    intro = next(p for p in parsed.passages if p.section == "1. Introduction")
    assert intro.context_header == "GUARD Acoustic Monitor › 1. Introduction"


@pytest.mark.parametrize("pages", [[[]], [["Hi."]], [["A short line.", "Another one."]]])
def test_a_pdf_without_enough_text_is_unreadable(tmp_path, pages):
    from rag.parse import Unreadable

    with pytest.raises(Unreadable, match="no readable text"):
        _parse(tmp_path, pages)


def test_a_file_that_is_not_a_pdf_is_unreadable(tmp_path):
    from rag.parse import Unreadable, parse_pdf

    path = tmp_path / "Fake.pdf"
    path.write_bytes(b"not a pdf at all")
    with pytest.raises(Unreadable):
        parse_pdf(path)
