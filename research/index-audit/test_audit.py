"""A checker that never finds loss looks the same as a healthy sample, so these tests make it find some."""

import json

import pytest

import audit

DATA = json.loads((audit.HERE / "projects.json").read_text(encoding="utf-8"))
PROSE = "\n\n".join(f"## Part {n}\n\n" + "The model reads a short sentence about search. " * 60 for n in range(12))
MODELS = {"tiny": {"tokenizer": "tiktoken:cl100k_base", "limit": 100}}


def project(size, **extra):
    settings = {"size": size, "overlap": 0, "encoding": "cl100k_base"}
    return {"repo": "a/b", "model": "tiny", "splitter": "tokens", "settings": settings, **extra}


def test_finds_the_exact_share_that_is_lost():
    text = " word" * 400
    result = audit.measure([text], project(200), MODELS)
    assert (result["chunks"], result["longest_chunk"], result["chunks_over_limit"]) == (2, 200, 2)
    assert result["lost_share"] == 0.5
    assert result["affected"]


def test_a_chunk_exactly_at_the_limit_loses_nothing():
    result = audit.measure([" word" * 100], project(100), MODELS)
    assert result["longest_chunk"] == 100
    assert result["lost_share"] == 0
    assert not result["affected"]


@pytest.mark.parametrize(("limit", "affected"), [(90, True), (91, False)])
def test_pass_mark_is_ten_percent(limit, affected):
    models = {"tiny": {"tokenizer": "tiktoken:cl100k_base", "limit": limit}}
    assert audit.measure([" word" * 100], project(100), models)["affected"] is affected


def test_text_added_before_a_chunk_counts_towards_the_limit():
    assert audit.measure([" word" * 100], project(100, prefix="Title: "), MODELS)["chunks_over_limit"] == 1


def test_an_empty_text_is_an_error_not_zero_loss():
    with pytest.raises(ValueError, match="no chunks"):
        audit.measure([""], project(100), MODELS)


@pytest.mark.parametrize("entry", [*DATA["projects"], *DATA["not_counted"]], ids=lambda p: p["repo"])
def test_splitters_keep_every_word(entry):
    chunks = audit.SPLITTERS[entry["splitter"]](PROSE, **entry["settings"])
    assert len(chunks) > 1
    # Windows may cut a word in half, so compare letters. Adaptive-rag drops heading lines by design.
    source = PROSE if entry["splitter"] != "markdown_windows" else audit.re.sub(r"## Part \d+", "", PROSE)
    kept = "".join("".join(chunks).split())
    assert len(kept) >= len("".join(source.split()))
    assert set(source.split()) <= set(" ".join(chunks).split())


def test_punctuated_tokens_cuts_after_a_sentence_and_merges_a_short_tail():
    chunks = audit.punctuated_tokens("The model reads a sentence. " * 200 + "End", 128, "cl100k_base")
    assert all(chunk.rstrip().endswith(".") for chunk in chunks[:-1])
    assert chunks[-1].endswith("End")
    assert len(chunks[-1]) > 100


@pytest.mark.parametrize("name", DATA["models"])
def test_counting_is_never_cut_short(name):
    assert audit.count_tokens(" word" * 40_000, DATA["models"][name]) >= 40_000


def test_evidence_must_match_one_line():
    source = "a = 1\nchunk_size = 512\nb = 2"
    assert audit.find_line(source, "chunk_size = 512") == 2
    assert audit.find_line("# MODEL=x\nMODEL=x", "MODEL=x") == 2
    with pytest.raises(ValueError, match="found 0"):
        audit.find_line(source, "chunk_size = 256")
    with pytest.raises(ValueError, match="found 3"):
        audit.find_line(source, " = ")


def test_sample_follows_the_published_rule():
    for band, last in (("large", 19), ("small", 22)):
        kept = [p["rank"] for p in DATA["projects"] if p["band"] == band]
        skipped = [s["rank"] for s in DATA["skipped"] if s["band"] == band]
        assert len(kept) == 5
        assert max(kept) == last
        assert sorted(kept + skipped) == list(range(1, last + 1)), "every project up to the fifth must be accounted for"
    assert all(s["reason"] for s in DATA["skipped"])


def test_known_limits_match_the_sources():
    for name, model in DATA["models"].items():
        assert model["limit"] > 0 and model["source"].startswith("https://"), name
