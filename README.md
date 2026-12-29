# ch23: Drug Interaction Graph Assistant

A research assistant for pharmaceutical researchers. It answers how compounds, targets and pathways connect by
walking a small knowledge graph, and it shows the graph path behind each claim, plus supporting paper passages.
Clinical and dosing questions are refused. A claim with no graph path is marked unsupported rather than guessed.
Every question is logged, including refusals. All data is synthetic.

## Architecture and flow diagrams

### Architecture

Full description: [docs/architecture.md](docs/architecture.md)

```mermaid
flowchart LR
    R["Researcher"] --> API["FastAPI app (app/main.py)"]
    MC["MCP client"] --> MCP["MCP server (app/mcp_server.py)"]
    API --> AG["GraphAgent (app/agent.py)"]
    MCP --> AG
    MCP --> TL["Tools (app/tools.py)"]
    AG --> TL
    AG --> RM["RouterModel (app/llm.py)"]
    RM -.-> BR["BedrockModel, optional Amazon Bedrock Converse"]
    TL --> ST["Store (app/store.py)"]
    ST --> PG[("PostgresStore records table, local stand-in for Neptune Analytics graph")]
    ST -.-> MS["MemoryStore, used by tests"]
```

### Request flow

Full description: [docs/request-flow.md](docs/request-flow.md)

```mermaid
sequenceDiagram
    participant R as Researcher
    participant API as FastAPI (app/main.py)
    participant AG as GraphAgent (app/agent.py)
    participant RM as RouterModel (app/llm.py)
    participant TL as Tools (app/tools.py)
    participant ST as Store (app/store.py)
    R->>API: POST /v1/questions with X-User-Id
    API->>API: current_user checks the header and user record
    API->>AG: ask(question)
    AG->>TL: is_clinical(question)
    alt clinical or dosing question
        AG->>TL: log_query(refused)
        AG-->>API: Result status refused
    else research question
        AG->>RM: route(question) returns one template
        AG->>TL: find_entities(question)
        TL->>ST: list graph node records
        AG->>TL: run_template(entities, max_depth)
        TL->>ST: list graph edge records
        AG->>TL: search_passages(question, entity names)
        AG->>TL: log_query(supported or unsupported)
        AG-->>API: Result with paths and passages
    end
    API-->>R: AnswerOut JSON with status, answer, paths, passages, trace
```

### Agentic flow

Full description: [docs/agentic-flow.md](docs/agentic-flow.md)

```mermaid
stateDiagram-v2
    [*] --> Received
    Received --> Refused: clinical or dosing question
    Received --> Routed: model route picks one template
    Routed --> Searched: find entities, run template, search passages
    Searched --> Supported: graph path found
    Searched --> Unsupported: no graph path
    Refused --> Logged: log_query refused
    Supported --> Logged: log_query supported
    Unsupported --> Logged: log_query unsupported
    Logged --> [*]
```

### MCP and agent invocations

Full description: [docs/mcp-agent-invocations.md](docs/mcp-agent-invocations.md)

```mermaid
sequenceDiagram
    participant C as MCP client
    participant M as MCP server (app/mcp_server.py)
    participant AG as GraphAgent (app/agent.py)
    participant TL as Tools (app/tools.py)
    participant ST as Store (app/store.py)
    C->>M: tool graph.query(question, user_id)
    M->>M: _bind_default builds store and model once
    M->>AG: ask(question)
    AG-->>M: Result with refusal, supported or unsupported
    M-->>C: status, answer, template, paths, passages
    C->>M: tool graph.path(source, target, user_id)
    M->>M: check user_id and refuse clinical text
    M->>TL: find_entities for source and target
    M->>TL: shortest_path up to max_depth
    TL->>ST: list graph records
    M-->>C: list of hops, empty when no path
    C->>M: tool passages.search(query, user_id)
    M->>TL: search_passages(query)
    M-->>C: ranked passages
```

## Architecture

- `app/agent.py`: `GraphAgent`, one plain loop per question (no LangGraph: the flow has no approval gate or branching
  workflow). Steps: refuse dosing or clinical questions, route to one template, run it on the graph, search
  passages, then answer with the graph path, or mark it unsupported when no path exists.
- `app/tools.py`: entity lookup, fixed template queries (`run_template`), shortest path (up to 3 hops),
  passage search and query logging. No free-form query text is ever run against the graph.
- `app/llm.py`: query-routing adapter. The model only picks one template from the fixed library and never writes a
  graph query. `OfflineModel` is deterministic (default). `BedrockModel` calls Amazon Bedrock (Converse) only when
  `DRUG_MODEL_PROVIDER=bedrock`.
- `app/store.py`: `MemoryStore` for tests, `PostgresStore` (one `records` table, JSONB) for compose. The graph
  (nodes and edges), papers, users and the query log are record kinds in that table.
- `app/mcp_server.py`: MCP server (FastMCP) over the same functions as the REST API.
- `app/main.py`: FastAPI app. The caller comes from the `X-User-Id` header (401 without it or for an unknown user;
  403 when the role is not allowed).

```
researcher -> FastAPI (X-User-Id) -> GraphAgent -> refuse? | RouterModel -> template -> graph (Postgres records)
                                                          -> passages -> answer (path or unsupported)
                                                          -> query log (every question)
MCP client -> mcp_server -> same tools (graph_query, graph_path, passages_search)
```

## Endpoints

| Method | Path | Role | Purpose |
|---|---|---|---|
| GET | `/health/live` | none | Liveness |
| GET | `/health/ready` | none | Readiness, model provider and store in use |
| POST | `/v1/questions` | any known user | Ask a research question; returns `supported`, `unsupported` or `refused` with paths and passages |
| GET | `/v1/paths` | any known user | Shortest graph path between two named entities (up to 3 hops); dosing or clinical text is refused (422) |
| GET | `/v1/entities` | any known user | Find graph nodes named in a text; dosing or clinical text is refused (422) |
| GET | `/v1/passages` | any known user | Supporting papers that match a query; dosing or clinical text is refused (422) |
| POST | `/v1/papers` | data curators | Add a paper to the passage index (201); papers with dosing content are rejected |
| GET | `/v1/query-log` | medical reviewers, curators | Every query and its result |

Swagger UI: `/docs`. OpenAPI: `/openapi.json`. Errors use `{"code", "message"}`.

## MCP tools

Every MCP tool takes `user_id`, which must name a known user (the same rule as `X-User-Id` on the REST API).
Tools that take text refuse dosing or clinical text with an error.

- `graph.query(question, user_id)`: template-routed query; returns a path or a refusal.
- `graph.path(source, target, user_id)`: shortest graph path between two entities.
- `passages.search(query, user_id)`: ranked supporting passages.

## Run with Docker Compose

```
docker compose up --build
curl http://localhost:19023/health/live
open http://localhost:19023/docs
```

Ports: API `19023`, Postgres (pgvector) `25023`. The demo database password is local-only.

## Tests

```
python -m pytest -q tests/unit --cov=app --cov-report=term
```

Measured in this pass: **46 passed**, line coverage **95%** of `app/` (373 statements, 17 missed). The Bedrock
branch is excluded from the coverage target by a `pragma`; the PostgresStore branch is exercised only by the
compose check.

Tests cover: clinical and dosing questions refused (agent and API); the supported answer shows the graph path;
no path gives unsupported; unrelated questions are unsupported rather than guessed; every query is logged; the
template library is the only query path; entity aliases, template behaviour, path depth limits and passage
ranking; log masking of email addresses; the API (401, 403, path, entities, passages, curator-only paper
upload, reviewer-only query log, OpenAPI); and the MCP tool list and calls.

Acceptance criteria covered offline (on the in-repo synthetic set only):
- `test_fifty_test_questions_get_a_correct_graph_path_for_at_least_80_percent`
- `test_query_latency_p95_is_under_five_seconds` (in-process, on synthetic data)
- `test_every_claim_has_a_graph_path_or_is_unsupported`
- `test_clinical_and_dosing_questions_are_refused`

## Not exercised

- No test calls AWS. `BedrockModel` runs only with `DRUG_MODEL_PROVIDER=bedrock` and AWS credentials.
- The AWS services of the target design are not called. Amazon Neptune Analytics is stood in for by the graph in PostgreSQL
  records. Amazon S3 (paper sources), Amazon Bedrock Knowledge Bases, Amazon CloudWatch and AWS Lambda are not used.
- Not measured against AWS: query p95 on a deployed stack (the latency test is in-process only), and the 50-question
  correctness result on an external question set.
- Load and scale behaviour, AWS deployment (infrastructure as code) and dashboards are not part of this project.

## Docker check (recorded)

Run on this machine, one stack at a time, with `docker compose up -d --build`, then `docker compose down`:

- `GET /health/live` returned `{"status":"ok"}` (HTTP 200).
- `GET /health/ready` returned `{"status":"ok","store":"postgres"}` (HTTP 200).
- `POST /v1/questions` as `u-scientist` ("Which pathways does Veloxan affect?") returned `supported` (HTTP 200)
  with two graph paths (Veloxan -binds-> KinaseR1 -part_of-> MAPK signalling, and Veloxan -binds-> EnzymeC3 -part_of->
  Coagulation cascade) and two synthetic passages.
- `docker compose down` exited 0.
