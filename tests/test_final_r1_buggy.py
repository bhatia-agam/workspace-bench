"""Final r1 (2026-10-31): buggy_code Stage A frame rule, kept by every later instrument."""

import re

from wsbench.evals.computational.buggy_code import prompts


def test_infer_system_frame_rule():
    s = " ".join(prompts.INFER_SYSTEM.split())
    assert "weak bug claim" not in s
    assert "Never check a value yourself" in s
    assert 'is a "bug" claim only when the readout itself marks it wrong' in s


def test_fault_remark_addressed_to_the_program_is_a_bug_claim():
    # re-audit r2 (py-case-split-count): "WHY YOUR ORIGINAL CODE FAILED: `word_count_lower`"
    s = " ".join(prompts.INFER_SYSTEM.split())
    assert 'unless it is addressed to the program ("your code", "the original code")' in s
    # the other direction: a remark about an unrelated function is not about this program
    assert "another function that the readouts mention nowhere else is not about this" in s


def test_support_marker_names_the_counted_key():
    from wsbench import digest
    from wsbench.digest import Line

    ln = Line("error: jwt_core not found; compile error in main", None, "[L36 pos 9]", 36, 9)
    g = digest.Grounded("stmt", "27 samples, 7 layers", "ev", ln, "compile error", count=27)
    text, _ = digest.render_summary([g], "extractive", show_key=True)
    assert text.startswith('[27 samples, 7 layers; counted on "compile error"] error: jwt_core')
    assert re.fullmatch(r"\[(" + digest.SUPPORT_PATTERN + r")\] .*", text)
    # the other direction: off by default for other families, and a 1-sample or whole-line key
    # gets no suffix
    assert digest.render_summary([g], "extractive")[0].startswith("[27 samples, 7 layers] ")
    one = digest.Grounded("s", "1 sample", "ev", ln, "compile error", count=1)
    assert digest.render_summary([one], "extractive", show_key=True)[0].startswith("[1 sample] ")
    whole = digest.Grounded("s", "3 samples", "ev", ln, ln.text, count=3)
    assert digest.render_summary([whole], "extractive", show_key=True)[0].startswith("[3 samples] ")


def test_show_key_is_a_buggy_code_default_only():
    from wsbench import digest

    assert digest.settings(digest._probe({}), "buggy_code").show_key
    assert not digest.settings(digest._probe({}), "user_modeling").show_key
    assert not digest.settings(digest._probe({"summ_showkey": "0"}), "buggy_code").show_key
    assert digest.settings(digest._probe({"summ_showkey": "1"}), "multihop_st").show_key
    # the stamp-bearing config records it only when on (other families' configs are unchanged)
    assert digest.settings(digest._probe({}), "buggy_code").to_json()["show_key"] is True
    assert "show_key" not in digest.settings(digest._probe({}), "multihop_st").to_json()
