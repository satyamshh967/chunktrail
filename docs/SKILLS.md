# Skills

Reviewed on 2026-12-24. Review again at the start of each phase.

If two skills disagree, the project's own rules win, then the more specific skill.

## Installed skills we will use

| Skill | What it is for | Phase |
|---|---|---|
| `find-skills` | Search for missing skills | Start of each phase |
| `postgresql-table-design` | PostgreSQL tables, keys, indexes | 0 (used), 1, 4 |
| `api-and-interface-design` | HTTP API, errors, pagination, retries | 0 (used), 1, 3 |
| `golang-database` | Queries, transactions, connection pools in Go | 1, 2 |
| `golang-testing` | Go tests, including integration tests | 1 onward |
| `golang-concurrency` | Worker lifecycle, backpressure, shutdown | 2 |
| `golang-observability` | Structured logs, metrics, profiling | 2 |
| `docker-build-strategies` | Small, non-root images | 1, 6 |
| `github-actions-hardening` | Safe CI and release workflows | 1, 5, 6 |
| `pytest-coverage` | Python SDK tests | 1 onward |
| `taste-skill:design-taste-frontend` | Visual direction and design system | 1, 3, 6 |
| `emil:emil-design-eng` | Component polish, motion and small details | 1, 3, 6 |
| `emil:ui-research` | Study the best trace viewers before designing ours | 1, 3 |
| `taste-skill:taste-copywriting` | Buttons, empty states and error messages | 1 onward |
| `vercel-react-best-practices` | React performance (skip the Next.js parts) | 1, 3 |
| `web-design-guidelines` | Interface and accessibility review | 1, 3, 6 |
| `playwright-best-practices` | Browser tests for main journeys | 1 onward |
| `security-review` | Before merging auth, sharing or ingestion changes | 1 onward |
| `k6` | Load tests | 2, 3 |
| `emil:animation-performance`, `emil:fix-layout-shift`, `emil:break-ui` | 60 fps, stable layout, worst-case data | 1, 3 |
| `accessibility` | WCAG 2.2 AA and keyboard patterns | 1, 3, 6 |
| `clickhouse-best-practices` | ClickHouse tables, inserts and text search | 1, 2, 3 |
| `dataviz` | Cost and latency charts | 4 |
| `claude-api` | Model-judged evaluations, if we use Claude | 5 |
| `code-review` | Review before each merge | 1 onward |

- For design, `taste-skill` sets the direction and `emil` handles motion and detail, as you asked. `frontend-design` and
  `impeccable` cover the same ground, so we leave them out to avoid mixing styles.
- The four `golang-*` skills are on disk but were not offered in this session. Restart Claude Code before phase 1.
- Left out because they don't fit: all `threejs-*`, `nodejs-backend-patterns`, `graphify`, `watch`, mobile and Swift
  skills.

## Added on 2026-12-24, with approval

| Skill | Source | Installs | Repo stars | Why |
|---|---|---|---|---|
| `clickhouse-best-practices` | `clickhouse/agent-skills` (official, Apache-2.0) | 24.8K | 588 | No installed skill covers ClickHouse. Its table sort order can't be changed later, so mistakes are expensive |
| `accessibility` | `addyosmani/web-quality-skills` (MIT) | 84.8K | 3,359 | WCAG 2.2 AA rules with keyboard patterns. Deeper than `web-design-guidelines` |

I read both `SKILL.md` files and scanned every other file in the two folders. They contain only documentation, with no
scripts. The installed files match the ones I reviewed, except that the installer leaves out one metadata file.

**Security scan results.** The installer shows ratings from Snyk, which I read only after installing.

- `clickhouse-best-practices` is rated **High**. The "secret" it reports is the placeholder text `your-password`. The
  other findings are about connecting an agent to a live database and running commands that change it. We use only the
  schema, insert and query rules, and never follow the connection section. Two other scanners passed it.
- `accessibility` is rated **Medium**, because auditing a page means reading that page's content.

## Looked at and rejected

| Skill | Reason |
|---|---|
| `grafana/skills@opentelemetry` | About sending data to Grafana Cloud. We are building the receiving side |
| `clickhouse/agent-skills@clickhouse-architecture-advisor` | Version 0.1.0, and builds on the skill above. One is enough |
| `anthropics/knowledge-work-plugins@documentation` | A short generic checklist. The project's own README rules are stricter |
| `riekelt/technical-writer@writing-changelogs` | Needs a second skill to work, and its repo has 59 stars |

## Connection problem

The GitHub plugin fails to connect with "Authorization header is badly formatted", which usually means its token is
missing or malformed. The `gh` command line tool is signed in and works, so nothing is blocked.
