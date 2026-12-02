# DecisionGraph

## Description

Decision-graph workspace that detects conflicts, supersession, dependencies and staleness across decisions.

**Organizations forget what they decided, and why. DecisionGraph captures decisions from the places work already happens, links them into a graph with rationale and assumptions, and warns when new work contradicts, repeats, or silently invalidates an earlier decision.**

## The unique problem: decision amnesia
- Decisions are made in meetings, chats, PRs and docs, then scattered and never indexed.
- Teams re-debate settled questions, or worse, quietly contradict them (database choice, rate limits, deploy rules).
- The *reasons* and *assumptions* behind a decision vanish, so nobody knows when it is safe to revisit it.
- Search tools find documents, not decisions; wikis go stale; ADR files cover only a tiny, engineering-only slice.

## Why it is different
Not a note-taker and not a wiki. The unit of value is the **decision** (what, who, when, why, assumptions, status), and the product acts on relationships between decisions: **conflict, supersession, dependency, staleness**.

## Version map
| File | Theme | Headline capability |
|---|---|---|
| V1.md | Capture | Local CLI: extract, search, detect conflicts (working code in `v1_impl/`) |
| V2.md | Understand | LLM-assisted extraction, embeddings, review queue |
| V3.md | Connect | Slack, GitHub, Docs, Jira connectors, incremental sync |
| V4.md | Guard | Real-time conflict warnings in PRs, chat and docs |
| V5.md | Collaborate | Web app, teams, decision lifecycle, review dates |
| V6.md | Reason | Rationale and assumption graph, invalidation alerts |
| V7.md | Measure | Decision analytics and org health scores |
| V8.md | Ask | Cited Q&A agent and what-if impact simulation |
| V9.md | Enterprise | Multi-tenant, SSO, audit, redaction, on-prem |
| V10.md | Ecosystem | Open Decision Record standard, plugins, decision steward agent |

## Run V1
Implementation lives in `v1_impl/`. Docker is the supported test environment.

```bash
docker compose run --rm test
```

Local equivalent commands (stdlib only, Python 3.11+):

```bash
PYTHONPATH=v1_impl python v1_impl/decisiongraph.py ingest v1_impl/sample_notes
PYTHONPATH=v1_impl python v1_impl/decisiongraph.py conflicts
PYTHONPATH=v1_impl python v1_impl/decisiongraph.py search "database"
PYTHONPATH=v1_impl python v1_impl/decisiongraph.py report --out report.md
PYTHONPATH=v1_impl python -m unittest discover -s v1_impl -t v1_impl -p "test_*.py" -v
```

## Run V1 + V2
`docker compose run --rm test` discovers tests from every implementation package.

```bash
docker compose run --rm test
```

V2 is offline by default: the LLM parser falls back to V1 regex when no loopback endpoint is
configured. A remote endpoint is rejected. Model artefacts must be `.onnx`/`.safetensors` with a
matching SHA-256; the ONNX adapter stays disabled until an approved runtime is supplied.

## Run V1 + V2 + V3
```bash
docker compose run --rm test
```

V3 uses recorded fixtures only: no OAuth token, live API, webhook receiver or external network is
contacted. The connector SDK emits `Document(text, author, ts, url, thread_id, acl)` records; sync
cursors are incremental and idempotent; ACLs are enforced before decisions are returned.

## Run V1 + V2 + V3 + V4
```bash
docker compose run --rm test
docker compose run --rm test python -m v4_impl.ci --guards v4_impl/fixtures/guards.yml --dry-run v1_impl/decisiongraph.py
```

V4 adds guard rules (`.decisionguard.yml` style), a scoped retrieval/conflict scorer, severity policy
with quiet hours and feedback suppression, notifier sinks, and a loopback-only webhook/hint server.
Webhook signatures use HMAC-SHA256; restricted decisions are redacted before notification.

## Run V1 + V2 + V3 + V4 + V5
```bash
docker compose run --rm test
docker compose run --rm web
```

The `web` service serves a local single-page app and REST API bound to `127.0.0.1` inside the
container; no host ports are published. V5 adds workspaces, OIDC-style local auth headers,
RBAC, the decision lifecycle with guarded transitions and audit events, saved views,
subscriptions, digests and a supersession workflow.

## Run V6
```bash
docker compose run --rm test
```

V6 adds assumption extraction with evidence-span validation, typed graph edges, pluggable
recorded/SQLite signal monitors, invalidation evaluation, weighted blast-radius traversal,
staleness scoring and a historical reversal backtest. HTTP monitors are deliberately disabled
and monitor configs reject plaintext credential keys.

## Run V7
```bash
docker compose run --rm test
```

V7 adds versioned metric definitions, synthetic-org metric tests, daily snapshots, stable topic
clusters and heatmaps, outcome tagging, an aggregate-only privacy manifest, dashboard/report
generation and an executive digest. Reports stay under the 5-second target on fixture data.

## Run V8
```bash
docker compose run --rm test
docker compose run --rm web
docker compose run --rm web python -m v8_impl.api --db /tmp/demo.db --seed-demo --serve
```

V8 adds the Ask surface: intent routing (lookup/timeline/impact/draft), BM25 + cosine hybrid
retrieval with graph expansion, pre-retrieval ACL filtering, mandatory claim-to-evidence
verification, refusal when evidence is missing, impact reports, draft prior-art suggestions,
an evaluation harness, answer logging and an `X-User`-scoped loopback API. Generated answers are
labelled as AI-assisted and must be checked against their cited decisions.

Example API calls (inside the compose network, no host ports published):
```bash
curl -s -X POST http://127.0.0.1:8080/ask -H 'X-User: alice' \
  -H 'Content-Type: application/json' \
  -d '{"workspace_id":"demo","question":"why did we choose PostgreSQL?"}'
```

