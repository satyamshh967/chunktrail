# Do public RAG projects lose text during indexing?

An embedding model reads only a fixed number of tokens. If a chunk is longer, many tools cut the rest without an error.
That text is stored, but search can never match it.

This check asks how common that is with **default settings**. The rules below were published before any project was
looked at. The commit history shows the order.

## The rule for choosing projects

Search GitHub for: topic `rag`, main language Python, not archived, not a fork, pushed after 2026-06-24.

Take two groups, because large projects and small ones may behave differently:

- **Large:** more than 2,000 stars.
- **Small:** 50 to 500 stars.

Sort each group by stars, highest first. Walk down the list and take the **first 5** in each group that meet all of these:

1. It indexes documents with default settings, without the user writing code to choose them. This leaves out plain
   libraries, papers, courses, lists and benchmarks.
2. The default embedding model can be read from the code or the shipped configuration.
3. The default chunk size can be read there too, and it has a fixed limit.
4. The embedding model has a published input limit.

Every project that is skipped is listed with the reason. Where several setups exist, use the one a fresh install gets
without changes.

## How loss is measured

- **Text:** three Wikipedia articles at fixed revisions (Machine learning, Artificial intelligence, Deep learning), using
  headings and paragraphs only. Reference lists and menus are left out, because they contain more tokens per word and
  would exaggerate the loss.
- **Splitting:** the same library and settings the project uses, or a small copy of its logic if it wrote its own.
- **Counting:** the model's own tokenizer. If that isn't public, a stand-in is used and the result is marked approximate.
- **Lost share:** tokens beyond the model's limit, divided by all tokens.
- **Proof:** for each affected project, change only the text beyond the limit and embed the chunk again with the real
  library. If the two vectors are identical, that text has no effect on search.

Nothing from the projects is run. Their code is only read.

## The pass mark

- **Affected** means a lost share of **10% or more**, with no error shown to the user.
- **Fewer than 2 of 10 affected:** stop and rethink the idea.

The owner's own `rag-pipeline` is measured as a known example and is **not** counted in the 10.

## Known limits, before starting

- Ten projects can show that a problem exists. They can't give a reliable percentage for all RAG projects.
- Projects without the `rag` topic, or not in Python, are missed.
- Defaults are measured, not what each user has configured.
- The text is English prose. Other languages and source code split into tokens differently.

Everything above was published before the list was opened (commit `500318c`). Everything below was added afterwards.

## Result, 2026-12-24

**0 of 10 projects are affected.** The pass mark was 2, so the idea fails this test.

| Project | Group | Longest chunk (tokens) | Model limit | Lost |
|---|---|---:|---:|---:|
| pathwaycom/serviette | large | 512 | 8,192 | 0% |
| HKUDS/LightRAG | large | 1,215 | 8,192 | 0% |
| khoj-ai/khoj | large | 377 | 512 | 0% |
| microsoft/graphrag | large | 1,215 | 8,192 | 0% |
| onyx-dot-app/onyx | large | 477 | 544 | 0% |
| OpenDCAI/DataMind | small | 128 | 8,192 | 0% |
| FengZhenfei/carrel | small | 443 | 32,768 | 0% |
| guaardvark/guaardvark | small | 1,044 | 2,048 | 0% |
| lhh737/LangChain-ReAct-Agent | small | 65 (approximate) | 8,192 | 0% |
| JEen-wang/Adaptive-rag | small | 179 | 512 | 0% |

Not counted in the 10:

| Setup | Longest chunk (tokens) | Model limit | Lost |
|---|---:|---:|---:|
| satyamshh967/rag-pipeline, the known example | 757 | 256 | 60.8% |
| Serviette with its first local model instead of the default | 571 | 256 | 49.6% |

Serviette's setup wizard tells the user that this local model "reads the first 256 tokens of each chunk".

**The checker can find loss.** In one rag-pipeline chunk of 3,465 characters, replacing the last 1,980 left the vector
identical. Replacing text near the start changed it. A second run in a separate install gave the same numbers.

The known example was 67% in an earlier test. That test used whole pages with their reference lists. This one leaves
them out, as the rules say.

## What it means

- Default settings in established projects avoid this problem. Several handle it on purpose: Carrel limits chunks to
  80% of the model's input, and Onyx leaves 32 spare tokens.
- The problem is real when someone picks a small model and a large chunk themselves. A single check of the settings
  finds it. That doesn't need a monitoring product.
- This says nothing about evidence lost later, during search, ranking or when the prompt is built.

## Limits of this result

- Most of these projects are well maintained. Private and unfinished projects may differ, and weren't measured.
- LightRAG and Carrel are measured with the largest chunk they allow, not with their full splitting code. Guaardvark is
  measured at every chunk size it creates, including larger ones it doesn't store.
- Guaardvark's setting for source code is 8,000 tokens, above its model's limit. The rules cover prose, so this wasn't
  checked.
- `nextcloud-mcp-server` was the closest call among the skipped projects. Counting it wouldn't change the result: its
  chunks have at most 2,048 characters, and its suggested model reads 2,048 tokens.

## Run it

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python audit.py     # checks every setting against the source, measures, writes results.json
python -m pytest
```

`projects.json` holds the 10 projects with their exact versions, and all 31 skipped projects with reasons. `results.json`
links every setting to its line in the source.
