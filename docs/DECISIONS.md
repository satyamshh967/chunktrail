# Decisions

Each entry: the choice, the alternatives, why, and what would break at 100x the load.

The "at 100x" parts are reasoning, not measurements. Nothing has been load tested yet.

## Phase 0, agreed on 2026-12-24

### 1. Follow the evidence, starting at indexing

- **Choice:** show the step where the evidence for an answer was lost, from source document to final answer. Report
  failures we can prove by counting as facts. Mark model-judged labels as estimates.
- **Alternatives:** a general monitoring tool like Langfuse; "retrieval, context or model" labels made only by a model.
- **Why:** the general tools are far ahead of us. RAGLog already labels stages, but only after indexing. In our own test
  repo, 67% of the text never reaches search, and a normal trace would not show it.
- **At 100x:** one row per chunk per step grows much faster than one row per request. We would have to sample or
  shorten retention for chunk rows first.
- **We change course if** any of these happens:
  1. Fewer than 2 of 10 public RAG projects lose a meaningful share of their text.
  2. Fewer than 3 of 10 RAG developers we talk to have had this kind of problem recently.
  3. On 100 hand-labelled failures, our labels are not clearly better than always guessing the most common cause. For
     scale, in RAGEC's data that guess is right 42.7% of the time and their tool 57.8%.
  4. Developers find the cause just as quickly in Langfuse.
- **Fallback:** if the diagnosis works but nobody wants another tool, turn it into a plugin for Langfuse.
- **Result of test 1, 2026-12-24: failed.** 0 of 10 projects lose text during indexing with default settings
  ([method and results](../research/index-audit/README.md)). Building is paused until a new direction is agreed.

### 2. No queue between ingestion and ClickHouse

- **Choice:** answer "accepted" only after ClickHouse has stored the data. If it can't, answer 503 and let the SDK retry.
- **Alternatives:** Redis, NATS or Kafka in between. Langfuse stores raw events in S3 and queues references in Redis.
- **Why:** accepted data is never waiting somewhere it can be lost, and there is one less service to run.
- **Cost:** outages lose data sooner than we first assumed. With OpenTelemetry Python 1.44 defaults, a batch is given up
  after about 7 seconds of retries (10-second limit). The buffer holds 2,048 spans and drops the oldest when full. So
  almost everything from a 10-minute outage is lost. A queue would have kept it.
- **To settle in phase 2:** choose the retry time and buffer size on purpose, then publish how long an outage we survive.
  The same exporter does not retry a 429 reply, so project limits need care or they silently drop data.
- **At 100x:** this breaks first. Requests stay open while they wait for storage, and short ClickHouse pauses turn
  into dropped data. That is the point to add a durable queue.

### 3. One Go program with separate roles

- **Choice:** ingestion, dashboard API and background jobs are one program. Each role can also run alone.
- **Alternatives:** three services from the start.
- **Why:** one image to build, ship and debug.
- **At 100x:** a heavy dashboard query could slow ingestion. We would run the roles separately, which needs a
  settings change and not a rewrite.

### 4. ClickHouse for traces, PostgreSQL for everything else

- **Choice:** keep both databases.
- **Alternatives:** PostgreSQL only, which would be enough for the first users.
- **Why:** cost totals and text search read many large rows, and old days must be cheap to delete.
- **Cost:** memory. ClickHouse recommends 32 GB and we will run it with far less, so it needs tuning and measuring.
- **At 100x:** a single ClickHouse server is also a single point of failure. We would need replicas.

### 5. Sort spans by project, hour, trace, span

- **Choice:** `ORDER BY (project_id, toStartOfHour(start_time), trace_id, span_id)`, plus an index on trace ID.
- **Alternatives:** project and trace first.
- **Why:** lists, filters and cost charts all ask for one project over a time range. ClickHouse can't change this order
  later without copying the table.
- **Measured** with 10 million made-up spans over 30 days, 9 million of them in one project. All queries use `FINAL`.
  Median of 5 runs:

  | Query | Current order | Trace first |
  |---|---|---|
  | A. Cost, last 24 hours | 9.6 ms, 0.38M rows read | 199.8 ms, 10.8M rows read |
  | B. One trace by ID | 6.7 ms, 0.20M rows | 5.3 ms, 0.02M rows |
  | B. Same, without the trace index | 145.0 ms, 8.9M rows | 18.7 ms, 0.25M rows |
  | B. Same, when the hour is known | 3.6 ms, 0.01M rows | 5.0 ms, 0.02M rows |
  | C. One user's errors, 30 days | 94.8 ms, 10.0M rows | 203.9 ms, 10.8M rows |

  Setup: ClickHouse 26.3.84.3 in Docker on WSL2, i9-14900HX, limited to 8 CPUs and 4 GB. Data was fully merged and
  prompts were tiny, so real traces will be slower to open.
- **The margin is smaller than it looks.** `FINAL` skips daily partition pruning when the time is not in the sort order,
  which is why "trace first" read everything for query A. With `do_not_merge_across_partitions_select_final=1` it read
  only the days it needed: 100,000 rows against 83,616 for the current order, in a 2 million span test. That setting is
  safe for us because a span's start time never changes.
- **Why we still keep the current order:** it is fast without depending on a setting someone can forget, and it can
  narrow to an hour where the other order can only narrow to a day.
- **At 100x:** query C hurts first, because it reads the whole time range. Opening a trace would check the index in every
  day of data. A small table that maps a trace ID to its time would fix that, but at 6.7 ms we don't need it yet.

### 6. Calculate cost on arrival

- **Choice:** multiply tokens by price when a span arrives, and store which price was used.
- **Alternatives:** a worker that updates rows later; calculating at read time.
- **Why:** changing stored rows is slow in ClickHouse. An unknown price is shown as unknown, never as $0.
- **At 100x:** this still works. Recalculating history after a price mistake becomes the slow part.

### 7. Reuse OpenTelemetry instrumentation

- **Choice:** use existing packages to capture model and database calls. We write only the evidence tracking.
- **Alternatives:** our own wrappers for each provider.
- **Why:** others already keep them up to date. It also lets people run ChunkTrail beside another tool.
- **Risk:** the OpenTelemetry AI conventions are still marked "Development". Names are translated in one place.
- **At 100x:** nothing changes on the server. In the app, the fixed buffer drops more, and we count it.

### 8. Name, location and design

- **Name:** ChunkTrail, package name `chunktrail`. `tracelens` was taken on PyPI and npm.
- **Location:** `~/code/chunktrail` in WSL `Ubuntu-24.04`, not OneDrive, because syncing can interfere with Git and
  containers read Windows files slowly.
- **Design:** the taste skill sets the visual direction and Emil Kowalski's skills handle motion and detail. Using more
  design skills would mix styles.

### 9. Remove duplicates when reading, not only when storing

- **Choice:** every cost and count query uses `FINAL`, or takes one row per span first. As a second layer, the
  deduplication window is switched on so ClickHouse ignores an identical retry.
- **Alternatives:** trust background merges, or trust the deduplication window alone.
- **Why:** merges happen at an unknown time, and the window only catches an exact repeat of the same batch.
- **Tested on ClickHouse 26.3.84.3** with the planned `spans` table and a $10 batch inserted twice:

  | Check | Result |
  |---|---|
  | Plain `SUM` after the retry | $20 |
  | `SUM` with `FINAL` | $10 |
  | One row per span, then `SUM` | $10 |
  | Plain `SUM` after a merge | $10 |
  | Hourly summary view, even after a merge | **$20** |
  | Same deduplication token twice, default settings | **20 rows** |
  | Same token twice, window switched on | 10 rows |

- **Two traps:** the window is off by default for this kind of table. A summary view that adds up costs as data arrives
  keeps the wrong total permanently.
- **At 100x:** `FINAL` gets slower as data grows, and the usual fix is a summary view. Because of the second trap, that
  view must be rebuilt from deduplicated data and not updated on every insert.

### 10. Two layers keep projects apart

- **Choice:** the project is part of the URL and is checked against the user's membership on every request. All trace
  queries go through one function that needs that project ID. A ClickHouse row policy limits every query again.
- **Alternatives:** filters in the code only; a separate database per project, which is stronger but heavy to run.
- **Why:** one forgotten filter should not expose another customer's prompts.
- **Response:** 404 for a trace in another project, identical to a trace that doesn't exist. The real reason is logged.
- **Tested on ClickHouse 26.3.84.3** with the planned `spans` table and two projects:

  | Check | Result |
  |---|---|
  | Project 1, filter forgotten | Sees project 1 only |
  | Project 1, asks for project 2's trace ID | No rows |
  | Project never set | Query refused |
  | Another database user, not named in the policy | **Sees both projects** |
  | Same user, once the policy covers everyone | Query refused until a project is set |
  | SQL injection that changes the project setting | **Reads project 2** |

- **Two traps:** the policy must cover every database user, not only the API's. And it protects against forgotten
  filters, not against SQL injection, so all values are passed as query parameters and never joined into the SQL text.
- **At 100x:** isolation still holds, but projects share one server, so one heavy project can slow the others. We would
  add limits per project, then separate servers for the largest.
