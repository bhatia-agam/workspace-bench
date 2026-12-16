"""The transformers model-continuation engine's end tokens: one token (main's behaviour) or a
comma list (`WSB_HF_END_OF_TEXT`), for a subject that ends a chat turn with a role marker."""

import pytest

from wsbench.produce.served import hf_engine
from wsbench.produce.served.continuation import cut

IDS = {"<|endoftext|>": 7, "<|user|>": 8, "<|observation|>": 9, "</s>": 2}


class Tok:
    unk_token_id = 0

    def convert_tokens_to_ids(self, name):
        return IDS.get(name, 0)


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setattr(hf_engine, "load_tokenizer", lambda model: Tok())
    monkeypatch.delenv("WSB_HF_END_OF_TEXT", raising=False)
    return lambda **kw: hf_engine.TransformersContinuation("m", batch=1, **kw)


def test_default_is_end_of_text_alone(engine):
    assert engine().stop_ids == [7]


def test_one_token_from_env_as_before(engine, monkeypatch):
    monkeypatch.setenv("WSB_HF_END_OF_TEXT", "</s>")
    assert engine().stop_ids == [2]


def test_comma_list_keeps_order_and_cuts_at_the_first_hit(engine, monkeypatch):
    monkeypatch.setenv("WSB_HF_END_OF_TEXT", "<|endoftext|>,<|user|>,<|observation|>")
    e = engine()
    assert e.stop_ids == [7, 8, 9]  # the first is the end-of-text token and the pad id
    assert cut([5, 6, 8, 5, 7], e.stop_ids) == [5, 6]
    assert cut([5, 6], e.stop_ids) == [5, 6]


def test_argument_wins_over_env(engine, monkeypatch):
    monkeypatch.setenv("WSB_HF_END_OF_TEXT", "</s>")
    assert engine(end_of_text="<|endoftext|>,<|user|>").stop_ids == [7, 8]


def test_unknown_token_in_the_list_is_an_error(engine, monkeypatch):
    monkeypatch.setenv("WSB_HF_END_OF_TEXT", "<|endoftext|>,<|nope|>")
    with pytest.raises(ValueError, match="nope"):
        engine()
