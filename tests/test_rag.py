from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from rag.documents import Passage, load, split_text
from rag.graph import NO_ANSWER, build_graph
from rag.store import PolicyStore


def test_sections_and_relative_paths(tmp_path):
    folder = tmp_path / "HR"
    folder.mkdir()
    (folder / "rules.md").write_text(
        "# Leave (v2)\n## Limit\nFive days.\n## Request\nOpen the\nportal."
    )
    (tmp_path / "archive.csv").write_text("ignored")
    limit, request = load(tmp_path)
    assert limit.source == "HR/rules.md / Leave (v2) / Limit"
    assert request.section == "Request"
    assert request.text == "Open the portal."


def test_pdf_page_citations(tmp_path, monkeypatch):
    (tmp_path / "info.pdf").touch()
    reader = Mock()
    reader.pages = [Mock(), Mock()]
    for page, text in zip(reader.pages, ["One", "Two"]):
        page.extract_text.return_value = text
    monkeypatch.setattr("rag.documents.PdfReader", lambda path: reader)
    assert load(tmp_path)[1].source == "info.pdf / info / p. 2"
    reader.pages[1].extract_text.return_value = ""
    with pytest.raises(ValueError, match="page 2"):
        load(tmp_path)


def test_no_silent_empty_index(tmp_path):
    with pytest.raises(ValueError, match="No readable"):
        load(tmp_path)
    (tmp_path / "empty.txt").write_text("  ")
    with pytest.raises(ValueError, match="empty.txt"):
        load(tmp_path)


def test_chunk_boundaries():
    text = "aa " + ("b" * 30) + "  ccc"
    chunks = list(split_text(text, limit=10))
    assert max(map(len, chunks)) <= 10
    assert "".join(chunks) == text.replace(" ", "")


def test_embedding_prefixes_and_missing_vectors():
    client = Mock()
    store = PolicyStore("unused", client, "nomic-embed-text")
    client.embed.return_value.embeddings = [[1, 2]]
    store.embed(["Policy"])
    assert client.embed.call_args.kwargs["input"] == ["search_document: Policy"]
    store.embed(["Question"], query=True)
    assert client.embed.call_args.kwargs["input"] == ["search_query: Question"]
    with pytest.raises(ValueError, match="incomplete"):
        store.embed(["First", "Second"])


def run_graph(response):
    store = Mock()
    store.search.return_value = [
        Passage("a.txt", "A", "", None, "Irrelevant."),
        Passage("b.md", "B", "Leave", None, "Five days."),
    ]
    client = Mock()
    client.chat.return_value = SimpleNamespace(
        message=SimpleNamespace(content=response)
    )
    result = build_graph(store, client, "test").invoke({"question": "How many days?"})
    store.search.assert_called_once_with("How many days?")
    return result["answer"]


def test_quotes_only_selected_evidence():
    assert (
        run_graph('{"ids":[2,2]}') == "[1] Five days.\n\nSources\n[1] b.md / B / Leave"
    )


@pytest.mark.parametrize(
    "response",
    [
        "not JSON",
        None,
        '{"ids":[]}',
        '{"ids":[0]}',
        '{"ids":[1,5]}',
        '{"ids":[true]}',
        '{"ids":["2"]}',
        '{"ids":[1],"answer":"invented"}',
    ],
)
def test_abstain_on_missing_or_invalid_evidence(response):
    assert run_graph(response) == NO_ANSWER
