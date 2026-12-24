# Research: what exists, and what ChunkTrail can do better

Checked on 2026-12-24. Star counts and versions come from the GitHub API on that day.

## Short answer

"Show whether a bad answer came from retrieval, the context or the model" is **not a new idea**. Langfuse
documents how to do it, Phoenix has an AI agent that attempts it, and RAGLog, an open-source tool published in
November 2026, does it automatically.

One gap is still open. The tools I checked start looking when a question is asked. RAG systems also lose
information earlier, when documents are split and embedded, and nothing in a normal trace shows that.

**Proposed angle: follow the evidence from the source document to the final answer, and show the step where it
was lost. Start at indexing, and prove it with arithmetic before asking a model for an opinion.**

## The four tools you named

| | Langfuse | Arize Phoenix | Helicone | OpenLLMetry |
|---|---|---|---|---|
| Stars | 39,003 | 12,788 | 6,329 | 7,594 |
| Licence | MIT, except `ee/` folders | Elastic License 2.0 (no hosted resale) | Apache-2.0 | Apache-2.0 |
| Status | Owned by ClickHouse since January 2026, very active | Very active | Sold to Mintlify in March 2026 and put in maintenance mode. Later reported sold to Experiential Labs (one source) | Active. Parent company Traceloop reported bought by ServiceNow (not checked at source) |
| Self-hosting | 7 services in its compose file | 1 process, SQLite or PostgreSQL | 5 services, according to its README | A library, not a dashboard |
| Best at | The complete package: traces, prompts, datasets, experiments, evaluations | Fastest start (`uvx arize-phoenix serve`), strong evaluations | One-line setup through a proxy, model fallbacks | Ready-made OpenTelemetry instrumentation for model providers and vector databases |
| RAG debugging today | Retriever steps, relevance and faithfulness scores, and a guide with a table for reading the two scores together | Retrieval relevance evaluator, a guide to comparing document IDs between stages, and PXI, an agent that "walks failing traces and proposes root causes" | General request logging | Records the calls, leaves analysis to you |

**What this means for us**

- We will not beat Langfuse or Phoenix on features. Trying would produce a worse copy.
- We should **use** OpenLLMetry's instrumentation, not compete with it.
- Because we accept standard OpenTelemetry data, people can run ChunkTrail beside Langfuse instead of replacing it.
  That is a much smaller thing to ask of a stranger.

## The closest prior work on failure labels

| Work | What it does | Published result | Gap |
|---|---|---|---|
| [RAGLog](https://arxiv.org/abs/2611.03725) (Nov 2026, Apache-2.0) | Finds the faulty stage without reference answers | F1 0.73 on natural faults, about $0.005 per question | "Covers observable stages after data ingestion". Labels were made by a model; human labels are listed as future work |
| [RAGEC](https://arxiv.org/abs/2510.13975) (Oct 2025) | Names the stage and error type | 57.8% agreement with people on stage, 40.3% on error type | Needs reference answers |
| [TRAIL](https://arxiv.org/abs/2505.08638) (May 2025) | Tests models at debugging agent traces | Best model scored 11% | Shows that "ask a model to read the trace" is weak |
| Databricks Agent Evaluation | Tags failures "Improve Retrieval" or "Improve Generation" | None found | Commercial platform. I saw this in search results only; the current pages I opened no longer showed it |

RAGEC's hand-labelled data also shows why indexing matters. Of 377 confirmed errors, people placed **77 (20%)** at
the chunking stage, before any question was asked (row totals of the paper's Table 1).

## A real example: your own rag-pipeline

I read `satyamshh967/rag-pipeline` and found this kind of failure in it.

- `app/chunking.py` makes chunks of **500 words**.
- `app/embeddings.py` uses `all-MiniLM-L6-v2`. Its model card says "input text longer than 256 word pieces is
  truncated". There is no error or warning in your app.

I ran your extraction and chunking logic on the three Wikipedia pages from `evaluation/evaluate.py` and counted
tokens with that model's own tokenizer:

```text
Machine_learning: words=21017 chunks=47 chunks_over_limit=47 tokens=35275 embedded=11938 (33.8%)
Artificial_intelligence: words=37933 chunks=85 chunks_over_limit=84 tokens=62601 embedded=21509 (34.4%)
Deep_learning: words=21546 chunks=48 chunks_over_limit=48 tokens=40265 embedded=12192 (30.3%)
ALL: chunks=180 over_limit=179 embedded=33.0% never_embedded=67.0%
```

**67% of the text has no effect on search.** A normal trace would show three chunks with reasonable scores and
nothing wrong. The repo's evaluation has three broad questions, so it is unlikely to catch this.

Not measured yet: how many answers this makes wrong. The model still receives the full chunk when its first third
matches the question, so the harm is smaller than 67%.

**Please don't fix this yet.** It is the ideal first demo: ChunkTrail should find it in phase 1.

## What ChunkTrail would do differently

1. **Start at indexing.** Record how much of each chunk was really embedded, by which model, and when.
2. **Proof before opinion.** Some failures can be proved by counting: a chunk cut by the embedding limit, dropped by
   a score threshold, ranked just outside top-k, or left out of the prompt. Report those as facts with the numbers.
   Mark model-judged labels as estimates and publish their accuracy.
3. **Work without prompts.** Those counting checks need only IDs, scores, lengths and hashes, so they still work
   when a team records metadata only.

## Reasons this could be wrong

- **Demand is unproven.** I searched the Langfuse and Phoenix issue trackers and found little demand for this.
- **The indexing bug may be less common than your repo suggests.** Many tutorials split by characters. 1,000
  characters is very roughly 250 tokens, which about fits this model.
- **RAGLog's authors plan to add ingestion stages**, so the gap may close.
- **I can't prove a negative.** I found no tool that reports this. That does not mean none exists.

**Cheap test before we build much:** run the indexing check on 10 public RAG projects. If fewer than 2 lose a
meaningful share of their text, we rethink the angle. Where it does find a real bug, reporting it is also an honest
way to meet the first outside users.

## Sources

- Langfuse: [RAG evaluation guide](https://langfuse.com/resources/engineering/rag-evaluation),
  [self-hosting](https://langfuse.com/self-hosting),
  [compose file](https://github.com/langfuse/langfuse/blob/main/docker-compose.yml),
  [ClickHouse announcement](https://langfuse.com/blog/joining-clickhouse),
  [licence](https://github.com/langfuse/langfuse/blob/main/LICENSE)
- Phoenix: [overview](https://arize.com/phoenix/), [PXI](https://arize.com/docs/phoenix/pxi),
  [staged search guide](https://arize.com/docs/phoenix/integrations/vector-databases/qdrant),
  [architecture](https://arize.com/docs/phoenix/self-hosting/architecture),
  [licence](https://github.com/Arize-ai/phoenix/blob/main/LICENSE)
- Helicone: [Mintlify announcement](https://www.mintlify.com/blog/mintlify-acquires-helicone),
  [Experiential Labs report](https://dealroom.co/news/179168-experiential-labs-acquires-llm-observability-startup-helicone/)
- OpenLLMetry: [repository](https://github.com/traceloop/openllmetry),
  [acquisition overview](https://www.developersdigest.tech/blog/llm-observability-acquisitions-2026)
- OpenTelemetry: [GenAI retrieval span](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/registry/spans/gen_ai.retrieval.md)
- RAGLog: [paper](https://arxiv.org/abs/2611.03725), [repository](https://github.com/hiraa221/raglog)
- Embedding limit: [all-MiniLM-L6-v2 model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
