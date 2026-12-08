"""Multi-product extraction. Pure functions, no network."""

from __future__ import annotations

from services.extraction import parse_order


def test_single_tanglish_line_keeps_quantity_and_unit():
    extraction = parse_order("rendu kilo aashirvaad maavu anuppunga")

    assert len(extraction.lines) == 1
    line = extraction.lines[0]
    assert line.quantity == 2
    assert line.unit == "kg"
    assert "aashirvaad" in line.product_phrase.lower()
    assert "anuppunga" not in line.product_phrase.lower()
    assert line.qty_assumed is False


def test_three_products_in_one_message():
    extraction = parse_order("rendu kilo aashirvaad maavu, oru litre sunflower oil, moonu packet parle-g")

    assert len(extraction.lines) == 3
    quantities = [line.quantity for line in extraction.lines]
    assert quantities == [2, 1, 3]
    units = [line.unit for line in extraction.lines]
    assert units == ["kg", "litre", "packet"]


def test_pack_size_is_captured_separately():
    extraction = parse_order("aashirvaad atta 5 kilo")

    line = extraction.lines[0]
    assert line.quantity == 5
    assert line.pack_value == 5
    assert line.pack_unit == "kg"


def test_missing_quantity_is_marked_as_assumed():
    extraction = parse_order("tata salt")

    line = extraction.lines[0]
    assert line.quantity == 1
    assert line.qty_assumed is True


def test_tamil_script_numeral():
    extraction = parse_order("ரெண்டு கிலோ ஆஷிர்வாத் மாவு")

    assert extraction.language == "ta"
    assert extraction.lines[0].quantity == 2


def test_hindi_contextual_numeral_needs_a_unit():
    extraction = parse_order("do kilo cheeni chahiye")
    assert extraction.lines[0].quantity == 2

    # "do" alone must not be read as a quantity.
    other = parse_order("please do the needful")
    assert other.lines[0].qty_assumed is True


def test_newlines_split_lines():
    extraction = parse_order("1 kg sugar\n2 packet parle-g")
    assert len(extraction.lines) == 2
    assert [line.quantity for line in extraction.lines] == [1, 2]
