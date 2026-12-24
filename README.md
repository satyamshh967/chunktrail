# ChunkTrail

An idea for a tool that shows where a RAG app loses the evidence for an answer. I tested its first assumption before
building it, and the assumption failed. This repository holds the test and the plan. There is no product to install.

## The question

An embedding model reads only a fixed number of tokens. Text beyond that limit is stored, but search can't match it.
**Do public RAG projects lose text this way with their default settings?**

## How I tested it

- I published the selection rules and the pass mark before opening the project list: at least 2 of 10 projects losing
  10% or more of their text.
- I took the first 10 qualifying Python projects from GitHub's `rag` topic: five with more than 2,000 stars and five
  with 50 to 500.
- I split three Wikipedia articles with each project's default settings and counted the tokens past its model's limit.
- Each setting links to the exact line in that project's source.

## The result

**0 of 10 projects lost any text.** The closest was Onyx, whose longest chunk used 477 of 544 tokens.

The same check does find the problem in my own `rag-pipeline`, where 60.8% of tokens are past the limit. In one of its
chunks, I replaced the last 1,980 of 3,465 characters and the embedding stayed identical.

[Method, full table and code](research/index-audit)

## Limits

- Ten projects can't give a reliable percentage for all RAG apps. Private and unfinished ones weren't measured.
- Only default settings and English text were measured, not source code or other languages.
- One project's token counts are approximate, because its model's tokenizer isn't public.
- The test covers indexing only. Evidence lost during search, ranking or prompt building wasn't tested.

## Status

**Paused.** I'm talking to 10 RAG developers about how they debug wrong answers before I build anything. Their answers
will go in [docs/INTERVIEWS.md](docs/INTERVIEWS.md). The [plan](docs/PLAN.md) still describes the original idea, and
[docs/DECISIONS.md](docs/DECISIONS.md) records why it stopped.
