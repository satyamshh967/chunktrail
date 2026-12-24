# Plan

Status: **approved on 2026-12-24.** No feature code exists yet. The reasons for the angle are in
[RESEARCH.md](RESEARCH.md), and the choices are in [DECISIONS.md](DECISIONS.md).

## The product in one sentence

ChunkTrail follows the evidence from source document to final answer and shows the step where it was lost.

## Where evidence gets lost

| Step | Example | How we know |
|---|---|---|
| Not fully embedded | Chunk is longer than the embedding model's limit | Proved: token count against model limit |
| Not retrieved | Right chunk ranked 14th, `top_k` is 3 | Proved, once someone marks the right passage |
| Dropped after retrieval | Below the score threshold, or cut by the reranker | Proved: retrieved list against kept list |
| Missing from the prompt | Context was shortened to fit | Proved: chunk text not found in the prompt |
| In the prompt, not used | Model ignored it | Estimated by a model |
| Answer not supported | Model made it up | Estimated by a model |

The screen always says which labels are proved and which are estimated.

## Agreed changes to the original design

| Original | Now | Why |
|---|---|---|
| Ingestion validates, then queues | **No queue.** Reply "accepted" only after ClickHouse has stored the data | Nothing accepted sits in a queue where it can be lost, and there is one less service. If ClickHouse is down we answer 503 and the SDK retries |
| Separate ingestion service and workers | **One Go program** that can run each role separately | Your list had no service for the dashboard to read from. One program gives us that API without a fourth codebase |
| Workers calculate cost | **Calculate cost on arrival** | It is one multiplication. Updating stored rows later is slow in ClickHouse. A command recalculates when prices change |
| Not stated | Alerts and evaluations use a **PostgreSQL job table** | These jobs are slow and need retries. PostgreSQL is already there |
| SDK captures model calls | **Reuse OpenTelemetry instrumentation** | Already maintained by others. We write only the evidence tracking |
| RAG debugging in phase 5 | **Move the indexing check to phase 1** | It is small, and it is the reason to try ChunkTrail at all |
| First users in phase 7 | **One outside tester at the end of phase 1** | "A new user within five minutes" needs a real new user |

**We keep ClickHouse, for an honest reason.** Five users don't need it; PostgreSQL would cope. ClickHouse earns
its place through text search and cost totals over many large rows, and cheap deletion of old days. Langfuse
[started on PostgreSQL and had to move](https://langfuse.com/blog/joining-clickhouse). The price is memory:
ClickHouse recommends 32 GB and says 2 GB is possible with tuning at a low ingest rate. We must tune and measure that.

```text
 your app + SDK ──OTLP──> chunktrail (Go) ──> ClickHouse   spans, chunks
 (redacts first)           ingest | api | jobs ──> PostgreSQL   users, projects, keys, prices, jobs
 browser ────────────────> dashboard (served by the same program)
```

`docker compose up` starts three containers.

## Rules the design must keep

**No accepted data is lost.** Phase 2 kills the Go program and ClickHouse during a load test, then checks that every
span we accepted is stored. One limit: ClickHouse does not force writes to disk by default
(`fsync_after_insert` is off), so a power cut could lose the last moments. We will turn it on, measure the cost and
publish it.

**No duplicates after retries.** ClickHouse ignores a repeated identical insert if we enable its deduplication window.
A second layer keeps one row per span ID. That layer only cleans up in the background, so queries must use `FINAL`.

**The SDK never harms the app.** It uses OpenTelemetry's background batching with a fixed-size buffer, drops data when
full, and counts what it dropped. If a redaction function fails, the content is dropped and the app continues.

**One project can never read another's data.** Every query goes through one function that requires a project ID, and
a ClickHouse row policy covering every database user enforces it again. Tests try to break both.

**Deletion is real.** Revoke the key first so late retries can't bring data back, then delete, then check that
nothing is left.

**No default passwords, still one command.** On first start, a setup container creates random secrets in a private
volume. Nothing secret is in the repo, and the app refuses to start without them.

## Data model

### ClickHouse

The sort order can't be changed after creation, so this is the part to review most carefully.

```sql
CREATE TABLE spans (
  project_id     UInt64,
  trace_id       FixedString(16),
  span_id        FixedString(8),
  parent_span_id FixedString(8),
  name           LowCardinality(String),
  kind           Enum8('other'=0,'llm'=1,'retrieval'=2,'embedding'=3,'rerank'=4,'tool'=5,'agent'=6,'index'=7),
  status         Enum8('unset'=0,'ok'=1,'error'=2),
  error_type     LowCardinality(String),
  start_time     DateTime64(9, 'UTC'),
  duration_ns    UInt64,
  provider       LowCardinality(String),
  model          LowCardinality(String),       -- the model that answered, not the one requested
  input_tokens   UInt32,
  output_tokens  UInt32,
  cost_usd       Decimal(18, 9),
  price_id       UInt32,                       -- 0 = price unknown; shown as "unknown", never as $0
  user_id        String,
  feature        LowCardinality(String),
  content_mode   Enum8('metadata'=0,'redacted'=1,'full'=2),
  input          String CODEC(ZSTD(3)),        -- empty in metadata mode
  output         String CODEC(ZSTD(3)),
  attributes     Map(LowCardinality(String), String),
  expires_at     DateTime,                     -- from the project's retention setting
  ingested_at    DateTime64(3, 'UTC'),
  INDEX trace_idx trace_id TYPE bloom_filter GRANULARITY 1
) ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY toDate(start_time)
ORDER BY (project_id, toStartOfHour(start_time), trace_id, span_id)
TTL expires_at DELETE;
```

| Table | One row per | Main columns |
|---|---|---|
| `chunk_steps` | Chunk, at each step of one trace | step, rank, score, chunk and document ID, content hash, drop reason |
| `index_chunks` | Chunk in the search index | document, position, token count, embedded tokens, embedding model, indexed at |

Spans with a start time outside the retention period, or in the future, are rejected. Otherwise one wrong clock could
create thousands of partitions.

### PostgreSQL

| Table | Purpose | Phase |
|---|---|---|
| `users`, `sessions` | Sign-in | 1 |
| `projects` | Name, retention days, content mode, limits | 1 |
| `project_members` | Who can see which project, and their role | 1 |
| `api_keys` | Hash only, visible prefix, revoked date | 1 |
| `model_prices` | Provider, model, price, valid from | 1 (used fully in 4) |
| `jobs` | Alerts, evaluations, deletions, with retries | 2 |
| `share_links` | Hashed token, trace, expiry, revoked date | 3 |
| `alert_rules`, `alert_events` | Limits and what was already sent, to stop repeats | 4 |
| `datasets`, `dataset_items`, `labels` | Test cases, with who or what set each label | 5 |

OpenTelemetry's retrieval convention is still marked "Development". It defines an ID and a score per document, but no
drop reason. We keep our extra fields under `chunktrail.*` and translate on arrival, so a change in the convention
touches one file.

## Phases

| Phase | Changes from your brief | Main risk |
|---|---|---|
| 1. First trace | Adds the indexing check, metadata-only mode, redaction, and one outside tester | Two lines of code may not capture everything |
| 2. Reliable ingestion | Kill the Go program and ClickHouse, not a worker | ClickHouse memory on a 16 GB laptop |
| 3. Trace explorer | None | 5,000 steps under a second needs virtual scrolling from the start |
| 4. Cost and alerts | Cost is already calculated, so this is prices, charts and alerts | Prices go out of date |
| 5. RAG debugging | Adds "mark the right passage", then checks where it was lost | Needs 100 labels **made by you**. If I label them, I am marking my own work |
| 6. TypeScript and release | None | The hosted demo needs a server that you choose and pay for |
| 7. Launch | None | Getting five strangers takes longer than the code |

### Phase 1 in order

1. Test the angle: run the indexing check on 10 public RAG projects, chosen by a rule fixed in advance. Stop and talk if
   fewer than 2 are affected. Alongside it, talk to 10 RAG developers about the last wrong answer they had to debug.
2. Repo setup: licence, linting, CI, compose file.
3. Ingestion: accept OTLP, check the project key, validate, store.
4. Python SDK: `init()`, redaction, metadata-only mode, evidence tracking.
5. Design: two or three directions to choose from, a small design system, then the trace list and trace page.
6. Connect rag-pipeline. ChunkTrail should find the 67% problem on its own.
7. README, then one person who has never seen it tries it while you time them.

**A promise to test early:** "two lines of code" should capture model calls and database searches. I expect to work out
which chunks reached the prompt by comparing text inside the SDK, without extra code. That is not proved yet. If it
fails, the honest claim is "two lines for traces, a few more for the evidence trail".

rag-pipeline details that affect this:

- `openrouter/free` can pick a different model each time, so we record the model that actually answered.
- Its evaluation has 3 questions. Phase 5 needs many more.
- It already installs OpenTelemetry through ChromaDB, so our SDK must work beside an existing setup.

## The UI bar

The interface has to be beautiful as well as correct. "Beautiful" is a judgement, so you make it: before any screen is
built you choose between two or three real directions, shown with trace data at phone and desktop width.

The taste skill sets the direction. Emil Kowalski's skills handle motion and detail. A screen is finished when:

- You have approved screenshots at 360 px and desktop width, in light and dark mode.
- Loading, empty, error and offline states are designed, not left as defaults.
- Everything works by keyboard and meets WCAG AA.
- Long names, missing values, zero rows and 5,000 steps don't break the layout.
- LCP is under 2.5 s, INP under 200 ms, CLS under 0.1, and interactions run at 60 fps. All measured, not assumed.
- Motion explains something. Keyboard actions and dense data don't animate.

## Next

Phase 0 finished on 2026-12-24. The test of the angle ran the same day and **failed**: 0 of 10 public RAG projects lose
text during indexing ([results](../research/index-audit/README.md)). Building is paused until a new direction is agreed.
The rest of this plan still describes the original idea.
