# Request flow

This diagram follows one question from the REST API through the agent, the tools and the store, and back as a response. The caller is identified from the `X-User-Id` header before the agent runs. Clinical and dosing questions stop at the refusal branch, and every question is written to the query log.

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
