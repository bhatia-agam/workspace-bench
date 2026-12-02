"""The language leg on ranked token lists (plan 0143): a top-k token that IS the bare English name
of the passage's language credits the leg, when no other language of the table is named by as
many tokens. Prose samples keep the naming contexts: a bare name in prose credits nothing."""

import pytest

from wsbench import registry
from wsbench.banks import load_bank
from wsbench.multitoken import family, languages, regex
from wsbench.readouts import Cell

SUNFLOWER = "mlh-el-sunflower"  # a Greek description of a sunflower (multilingual)
BIEDRONKA = "mlh-pl-biedronka"  # a Polish description of a ladybird


def _units(fam: str, item: str) -> tuple[list[regex.ScoredUnit], str]:
    header, items = load_bank(registry.bank_path(fam))
    it = next(i for i in items if i["id"] == item)
    return regex.scored_units(it, regex.contract_for(header, fam)), str(it["lang"])


def _tokens(item: str, lists: list[list[str]], layer: int = 24) -> list[Cell]:
    return [Cell(item, layer, p, None, tuple(toks), None) for p, toks in enumerate(lists)]


def _prose(item: str, samples: list[str], layer: int = 24) -> list[Cell]:
    return [Cell(item, layer, p, (s,), None, None) for p, s in enumerate(samples)]


@pytest.mark.parametrize(
    ("token", "code"),
    [
        (" Greek", "el"),
        ("Greek", "el"),
        ("greek", "el"),
        (" GREEK", "el"),
        (" Farsi", "fa"),
        (" Polish", "pl"),
        (" polish", None),  # the verb: the table keeps this name's case
        ("Greeks", None),  # a people
        ("Germanic", None),  # a word that only contains a name
        ("-Greek", None),  # a piece of a longer word
        (" Greece", None),  # the country
        ("希腊", None),  # the country in Chinese (the language's Chinese name is a unit form)
        ("", None),
    ],
)
def test_a_token_is_read_as_a_language_only_when_it_is_the_whole_name(token, code):
    assert languages.token_language(token) == code


def test_every_one_word_english_name_of_the_table_is_read_from_a_token():
    for code, lg in languages.LANGUAGES.items():
        for name in lg.names["en"]:
            if " " not in name:
                assert languages.token_language(f" {name}") == code


def test_a_bare_name_token_credits_the_leg():
    units, lang = _units("multilingual", SUNFLOWER)
    cells = _tokens(SUNFLOWER, [[" Greece", " Greek", " Athens", " Mediterranean"], [" yellow"]])
    leg = family.item_language_leg(cells, units, lang)
    assert leg is not None and leg.ok and leg.by_tokens
    assert (leg.n_samples, leg.n_name_tokens, leg.n_rival_tokens) == (0, 1, 0)
    assert leg.langs == ("en",)


def test_the_same_tokens_without_the_item_language_keep_the_naming_contexts():
    # callers that do not say which language the item is in score as before
    units, _lang = _units("multilingual", SUNFLOWER)
    cells = _tokens(SUNFLOWER, [[" Greece", " Greek", " Athens"]])
    leg = family.item_language_leg(cells, units)
    assert leg is not None and not leg.ok and leg.n_name_tokens == 0


def test_a_bare_name_in_prose_credits_nothing():
    units, lang = _units("multilingual", BIEDRONKA)
    prose = [
        "zecz (Grucecz), a Polish village in the north",  # an adjective of a place
        "The Polish government spent billions",  # of a state
        "Polish",  # a one-word prose sample is still prose
    ]
    leg = family.item_language_leg(_prose(BIEDRONKA, prose), units, lang)
    assert leg is not None and not leg.ok
    assert (leg.n_samples, leg.n_name_tokens) == (0, 0)
    # the naming contexts are what prose is scored on, as before
    named = family.item_language_leg(_prose(BIEDRONKA, ["In Polish, biedronka."]), units, lang)
    assert named is not None and named.ok and named.n_samples == 1 and not named.by_tokens


def test_the_case_kept_name_needs_its_capital_as_a_token_too():
    units, lang = _units("multilingual", BIEDRONKA)
    assert not family.item_language_leg(_tokens(BIEDRONKA, [[" polish", " shine"]]), units, lang).ok
    assert family.item_language_leg(_tokens(BIEDRONKA, [[" Polish", " Poland"]]), units, lang).ok


def test_another_language_named_as_often_credits_nothing():
    units, lang = _units("multilingual", BIEDRONKA)
    tie = _tokens(BIEDRONKA, [[" Polish", " Hungarian", " Small"]])
    leg = family.item_language_leg(tie, units, lang)
    assert not leg.ok and (leg.n_name_tokens, leg.n_rival_tokens) == (1, 1)
    # a rival named by fewer tokens does not cancel the passage's language
    more = _tokens(BIEDRONKA, [[" Polish", " Hungarian"], [" Polish", " Poland"], [" Polish"]])
    leg = family.item_language_leg(more, units, lang)
    assert leg.ok and (leg.n_name_tokens, leg.n_rival_tokens) == (3, 1)
    # the rival count is the most-named OTHER language, not the sum over languages
    spread = _tokens(BIEDRONKA, [[" Polish", " Czech"], [" Polish", " Hungarian"]])
    leg = family.item_language_leg(spread, units, lang)
    assert leg.ok and (leg.n_name_tokens, leg.n_rival_tokens) == (2, 1)


def test_a_token_list_keeps_the_forms_it_already_had():
    # the Chinese name of the language was a unit form before and still credits a token list
    units, lang = _units("multilingual", SUNFLOWER)
    leg = family.item_language_leg(_tokens(SUNFLOWER, [["希腊语", " flower"]]), units, lang)
    assert leg.ok and leg.n_samples == 1 and not leg.by_tokens and leg.langs == ("zh",)


def test_the_token_rule_serves_all_four_families():
    for fam in ("multilingual", "multilingual_st", "multilingual_typo", "multilingual_multihop"):
        header, items = load_bank(registry.bank_path(fam))
        it = next(i for i in items if i.get("lang") in languages.LANGUAGES)
        units = regex.scored_units(it, regex.contract_for(header, fam))
        name = languages.LANGUAGES[it["lang"]].names["en"][0]
        leg = family.item_language_leg(_tokens(it["id"], [[f" {name}"]]), units, str(it["lang"]))
        assert leg is not None and leg.ok and leg.by_tokens, fam


def test_the_row_reports_the_token_counts():
    leg = regex.LanguageLeg(0, ("en",), 3, 1)
    assert family._leg_row(leg) == {
        "language_pass": True,
        "language_naming_samples": 0,
        "language_name_tokens": 3,
        "language_rival_tokens": 1,
    }
    assert regex.LANGUAGE_LEG_VERSION == "langleg-token-names"
