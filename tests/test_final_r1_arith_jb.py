"""Final r1 (2026-10-31): arithmetic per-layer number keys."""

from wsbench import digest


def test_numbers_union_is_arithmetic_only():
    s = digest.settings(digest._probe({}), "arithmetic_intermediates")
    assert digest.numbers_union("arithmetic_intermediates", s)
    assert not digest.numbers_union("chain_intermediates", s)


def test_union_items_are_not_reranked_across_layers():
    from wsbench.readouts import Cell

    s = digest.settings(digest._probe({}), "arithmetic_intermediates")
    g = digest.Grounded("", "1 sample", "7", digest.Line("7 a"), "7", "numbers")
    col = digest.Collapse()
    col.cells["i"] = Cell("i", digest.SUMMARY_LAYER, 0, ("",), None, None, None)
    col.grounded["i"] = [g]
    # 4 of 4 samples at one activation lead with 9: a joint pass would seat 9 as a key
    cells = [
        Cell("i", 20, 0, ("9 a", "9 b", "9 c", "9 d"), None, None, None),
        Cell("i", 24, 0, ("7 a",), None, None, None),
    ]
    digest._numbers_pass(col, {"i": cells}, s, {"i": []}, True, union=True)
    assert [x.key for x in col.grounded["i"]] == ["7"]


def test_union_keeps_consensus_of_an_empty_layer(tmp_path, monkeypatch):
    """Review of #203: a layer whose numbers digest came back empty still keys its first-number
    consensus, as a single-layer run of that layer would; the merged keys are the union."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parent))
    from test_audit_fixes_digest import Scripted, _collapse, _entry, _prose

    def reply(system, user):
        if "[L52 " in user:  # layer 52: the summarizer keys 300
            line = next(x[2:] for x in user.splitlines() if x.startswith("- 300"))
            return {"items": [_entry(line, "300")], "rare": []}
        return {"items": [], "rare": []}  # layer 56: an empty digest

    Scripted(monkeypatch, reply)
    cells = [
        _prose("i", 52, -7, "300 a", "q", "r", "s"),
        _prose("i", 56, -7, "175 first", "175 again", "175", "175 4"),
    ]
    col = _collapse(
        tmp_path, "arithmetic_intermediates", {"i": cells}, operands={"i": []}, consensus=True
    )
    keys = sorted(x["key"] for x in col.statements["i"])
    assert keys == ["175", "300"] and "i" not in col.empty
