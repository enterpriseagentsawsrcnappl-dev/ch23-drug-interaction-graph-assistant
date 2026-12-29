# MCP agent invocations

This sequence diagram shows how an MCP client calls the three tools in `app/mcp_server.py`. Every tool takes a `user_id` that must name a known user, the same rule as the `X-User-Id` header on the REST API. Every tool that takes text refuses dosing or clinical text before it runs. `graph.query` runs the full agent, which also refuses such questions and marks unsupported ones.

```mermaid
sequenceDiagram
    participant C as MCP client
    participant M as MCP server (app/mcp_server.py)
    participant AG as GraphAgent (app/agent.py)
    participant TL as Tools (app/tools.py)
    participant ST as Store (app/store.py)
    C->>M: tool graph.query(question, user_id)
    M->>M: _identify checks user_id is a known user
    M->>AG: ask(question)
    AG-->>M: Result with refusal, supported or unsupported
    M-->>C: status, answer, template, paths, passages
    C->>M: tool graph.path(source, target, user_id)
    M->>M: _identify, then _refuse_clinical on source and target
    M->>TL: find_entities for source and target
    M->>TL: shortest_path up to max_depth
    TL->>ST: list graph records
    M-->>C: list of hops, empty when no path
    C->>M: tool passages.search(query, user_id)
    M->>M: _identify, then _refuse_clinical on query
    M->>TL: search_passages(query)
    M-->>C: ranked passages
```
