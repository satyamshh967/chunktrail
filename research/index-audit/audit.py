"""Measure how much text each project's default settings keep away from its embedding model.

python audit.py           check the evidence, measure, write results.json
python audit.py --prove   also embed real chunks and show that text past the limit changes nothing

Project code is never run. Splitters here are the same library, or a small copy of the project's own logic.
"""

import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

import requests
import tiktoken
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from tokenizers import Tokenizer
from urllib3.util import Retry

HERE = Path(__file__).parent
AFFECTED_SHARE = 0.10

session = requests.Session()
session.headers["User-Agent"] = "index-audit/1.0"
session.mount("https://", HTTPAdapter(max_retries=Retry(total=4, backoff_factor=0.5, status_forcelist=[429, 502, 503])))


def get(url, **params):
    response = session.get(url, params=params, timeout=(5, 30))
    response.raise_for_status()
    return response


# --- splitters -------------------------------------------------------------------------------------------------------


def words(text, size, overlap):
    """rag-pipeline app/chunking.py"""
    parts, chunks = text.split(), []
    for start in range(0, len(parts), size - overlap):
        chunks.append(" ".join(parts[start : start + size]))
        if start + size >= len(parts):
            break
    return chunks


def tokens(text, size, overlap, encoding):
    """GraphRAG token_chunker.py. Also the largest chunk LightRAG and Carrel allow, since both cap at `size`."""
    encoder = tiktoken.get_encoding(encoding)
    ids, chunks = encoder.encode_ordinary(text), []
    for start in range(0, len(ids), size - overlap):
        chunks.append(encoder.decode(ids[start : start + size]))
        if start + size >= len(ids):
            break
    return chunks


def punctuated_tokens(text, size, encoding, minimum=50, chars_per_token=3):
    """Serviette: Pathway's TokenCountSplitter, cutting at the last punctuation mark in each window."""
    encoder = tiktoken.get_encoding(encoding)
    ids, chunks, start = encoder.encode_ordinary(text), [], 0
    while start < len(ids):
        window = ids[start : start + size]
        chunk = encoder.decode(window)
        cut = max(chunk.rfind(mark) for mark in ".?!\n")
        if cut > chars_per_token * minimum:
            chunk = chunk[: cut + 1]
            window = encoder.encode_ordinary(chunk)
        chunks.append(chunk)
        start += len(window)
    if len(chunks) > 1 and len(chunks[-1]) < 100:
        tail = chunks.pop()
        chunks[-1] = chunks[-1].rstrip() + "\n" + tail
    return chunks


def paragraphs(text, size, overlap):
    """DataMind capabilities/kb/indexer.py: join paragraphs up to `size` characters, hard-split longer ones."""
    chunks, buffer = [], ""
    for part in filter(None, (p.strip() for p in re.split(r"\n\s*\n", text))):
        if len(buffer) + len(part) + 2 <= size:
            buffer = f"{buffer}\n\n{part}" if buffer else part
            continue
        if buffer:
            chunks.append(buffer)
        if len(part) > size:
            chunks += [part[i : i + size] for i in range(0, len(part), size - overlap)]
            buffer = ""
        else:
            buffer = part
    return [c.strip() for c in [*chunks, buffer] if c.strip()]


def markdown_windows(text, size, overlap):
    """Adaptive-rag app/retrieval/chunking.py: split at headings, then into character windows."""
    chunks = []
    for section in re.split(r"^#{1,3}\s+.*$", text, flags=re.MULTILINE):
        section = section.strip()
        for start in range(0, len(section), size - overlap):
            chunks.append(section[start : start + size])
            if start + size >= len(section):
                break
    return chunks


def recursive(text, size, overlap, separators, count="characters"):
    """LangChain's RecursiveCharacterTextSplitter, as used by Khoj (counts words) and LangChain-ReAct-Agent."""
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    length = len if count == "characters" else lambda chunk: len(chunk.split())
    return RecursiveCharacterTextSplitter(
        chunk_size=size, chunk_overlap=overlap, separators=separators, length_function=length, keep_separator=True
    ).split_text(text)


def sentences(text, size, model):
    """Onyx: chonkie's SentenceChunker, counting with the embedding model's own tokenizer."""
    from chonkie import SentenceChunker

    count = lambda chunk: len(tokenizer(model).encode(chunk).ids)  # noqa: E731
    return SentenceChunker(count, chunk_size=size, chunk_overlap=0, return_type="texts").chunk(text)


def hierarchy(text, sizes, overlap):
    """Guaardvark: LlamaIndex's HierarchicalNodeParser. Every tier is measured, not only the small ones it stores."""
    from llama_index.core import Document
    from llama_index.core.node_parser import HierarchicalNodeParser

    parser = HierarchicalNodeParser.from_defaults(chunk_sizes=sizes, chunk_overlap=overlap)
    return [node.get_content() for node in parser.get_nodes_from_documents([Document(text=text)])]


SPLITTERS = {f.__name__: f for f in (
    words, tokens, punctuated_tokens, paragraphs, markdown_windows, recursive, sentences, hierarchy
)}


# --- measuring -------------------------------------------------------------------------------------------------------


@cache
def tokenizer(name):
    loaded = Tokenizer.from_pretrained(name)
    # Tokenizer files can carry their own silent cut (128 tokens for gte-small), which would hide the loss measured here.
    loaded.no_truncation()
    loaded.no_padding()
    return loaded


def count_tokens(chunk, model):
    """Tokens the model receives, including the special ones it adds."""
    if model["tokenizer"].startswith("tiktoken:"):
        return len(tiktoken.get_encoding(model["tokenizer"][9:]).encode_ordinary(chunk))
    return len(tokenizer(model["tokenizer"]).encode(chunk).ids)


def measure(texts, project, models):
    model = models[project["model"]]
    split = SPLITTERS[project["splitter"]]
    chunks = [project.get("prefix", "") + c for text in texts for c in split(text, **project["settings"])]
    counts = [count_tokens(c, model) for c in chunks]
    if not counts:
        raise ValueError(f"{project['repo']}: the splitter returned no chunks")
    lost = sum(max(0, n - model["limit"]) for n in counts)
    share = lost / sum(counts)
    return {
        "repo": project["repo"], "label": project.get("label", project["repo"]), "model": project["model"],
        "limit": model["limit"], "chunks": len(chunks),
        "longest_chunk": max(counts), "chunks_over_limit": sum(n > model["limit"] for n in counts),
        "lost_share": round(share, 4), "approximate": model.get("approximate", False),
        "affected": share >= AFFECTED_SHARE,
    }


# --- inputs and evidence ---------------------------------------------------------------------------------------------


def article(revision):
    """Headings and paragraphs of one Wikipedia revision, as Markdown."""
    page = get("https://en.wikipedia.org/w/api.php", action="parse", oldid=revision, prop="text", format="json")
    soup = BeautifulSoup(page.json()["parse"]["text"]["*"], "html.parser")
    for unwanted in soup.select("style, script, table, sup.reference, .mw-editsection, .navbox, .reflist, math"):
        unwanted.decompose()
    blocks = []
    for element in soup.find_all(["h2", "h3", "h4", "p"]):
        line = re.sub(r"\s+", " ", element.get_text()).strip()
        if line:
            blocks.append(line if element.name == "p" else f"{'#' * int(element.name[1])} {line}")
    return "\n\n".join(blocks)


def find_line(source, wanted):
    """The number of the one line that is exactly `wanted`, or else contains it. Never guesses between two."""
    numbered = list(enumerate(source.splitlines(), 1))
    lines = [n for n, line in numbered if line.strip() == wanted] or [n for n, line in numbered if wanted in line]
    if len(lines) != 1:
        raise ValueError(f"expected one line with {wanted!r}, found {len(lines)}")
    return lines[0]


def check_evidence(project):
    """Confirm each setting in the source at the pinned commit. Returns links to the exact lines."""
    links = []
    for path, wanted in project["evidence"]:
        source = get(f"https://raw.githubusercontent.com/{project['repo']}/{project['commit']}/{path}").text
        try:
            line = find_line(source, wanted)
        except ValueError as error:
            raise ValueError(f"{project['repo']} {path}: {error}") from None
        links.append(f"https://github.com/{project['repo']}/blob/{project['commit']}/{path}#L{line}")
    return links


def prove(texts, project, models):
    """Swap everything past the limit for other words. If the vector is identical, that text was never read."""
    import numpy
    from sentence_transformers import SentenceTransformer

    name, limit = models[project["model"]]["tokenizer"], models[project["model"]]["limit"]
    encoder, embedder = tokenizer(name), SentenceTransformer(name, device="cpu")
    chunks = [c for text in texts for c in SPLITTERS[project["splitter"]](text, **project["settings"])]
    chunk = next(c for c in chunks if len(encoder.encode(c).ids) > limit + 50)
    offsets = encoder.encode(chunk).offsets
    late, early = offsets[limit + 5][0], offsets[20][0]
    original, late_changed, early_changed = embedder.encode(
        [chunk, chunk[:late] + " bananas" * 100, chunk[:early] + " bananas" * 100]
    )
    return {
        "characters_in_chunk": len(chunk), "characters_replaced": len(chunk) - late,
        "vector_identical_when_text_past_limit_changes": bool(numpy.array_equal(original, late_changed)),
        "vector_identical_when_early_text_changes": bool(numpy.array_equal(original, early_changed)),
    }


def main():
    data = json.loads((HERE / "projects.json").read_text(encoding="utf-8"))
    everything = [*data["projects"], *data["not_counted"]]
    with ThreadPoolExecutor(8) as pool:
        texts = list(pool.map(article, data["texts"].values()))
        links = list(pool.map(check_evidence, everything))
    results = [measure(texts, p, data["models"]) | {"evidence": e} for p, e in zip(everything, links)]
    sample, extra = results[: len(data["projects"])], results[len(data["projects"]) :]
    output = {
        "texts": {name: {"revision": revision, "words": len(text.split()),
                         "sha256": hashlib.sha256(text.encode()).hexdigest()}
                  for (name, revision), text in zip(data["texts"].items(), texts)},
        "affected": sum(r["affected"] for r in sample), "measured": len(sample),
        "projects": sample, "not_counted": extra,
    }
    if "--prove" in sys.argv:
        control = next(p for p in data["not_counted"] if p["repo"].endswith("rag-pipeline"))
        output["proof"] = prove(texts, control, data["models"])
    (HERE / "results.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")

    print(f"{'project':38} {'chunks':>6} {'longest':>7} {'limit':>6} {'over':>5} {'lost':>6}")
    for row in results:
        if row is extra[0]:
            print("-- not counted --")
        print(f"{row['label']:38} {row['chunks']:6} {row['longest_chunk']:7} {row['limit']:6} "
              f"{row['chunks_over_limit']:5} {row['lost_share']:6.1%}{' approx.' if row['approximate'] else ''}")
    print(f"\n{output['affected']} of {output['measured']} projects affected")
    if "proof" in output:
        print(json.dumps(output["proof"], indent=2))


if __name__ == "__main__":
    main()
