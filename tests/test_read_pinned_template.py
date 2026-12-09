"""The read path renders a subject on the chat template its Subject pins (a per-model set of
Inkling-2-Mini, GLM-5.3, DeepSeek-V4 or Muse was gated and planned on a pinned template, not
on the hub tokenizer's own). A subject that pins none, and any other model, is unchanged."""

import types
from pathlib import Path

from wsbench.adapt import subjects
from wsbench.produce import backend


def test_pinned_template_only_for_a_subject_that_pins_one(monkeypatch):
    monkeypatch.delenv("WSB_BANK_ROOT", raising=False)
    tok = types.SimpleNamespace(chat_template="hub")
    assert backend.pinned_template(tok, "Qwen/Qwen3.5-9B").chat_template == "hub"
    assert backend.pinned_template(tok, "/some/snapshot/dir").chat_template == "hub"
    inkling = subjects.SUBJECTS["inkling-2-mini"]
    pinned = Path(inkling.chat_template).read_text(encoding="utf-8")
    tok = types.SimpleNamespace(chat_template="hub")
    assert backend.pinned_template(tok, inkling.hf_id, inkling.revision).chat_template == pinned
    # a local snapshot path names no subject; the per-model set does
    tok = types.SimpleNamespace(chat_template="hub")
    monkeypatch.setenv("WSB_BANK_ROOT", "adapted/inkling-2-mini")
    assert backend.pinned_template(tok, "/some/snapshot/dir").chat_template == pinned
    tok = types.SimpleNamespace(chat_template="hub")
    monkeypatch.setenv("WSB_BANK_ROOT", "adapted/qwen3.5-9b")  # a set whose subject pins none
    assert backend.pinned_template(tok, "/some/snapshot/dir").chat_template == "hub"
