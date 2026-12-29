# MCP agent invocations

This sequence diagram shows how an MCP client calls the three tools in `app/mcp_server.py`. The `graph.query` tool runs the full agent, including the clinical refusal check. The `graph.path` and `passages.search` tools call the tool functions directly, and they do not run the refusal check or the X-User-Id check used by the REST API.

```mermaid
sequenceDiagram
    participant C as MCP client
    participant M as MCP server (app/mcp_server.py)
    participant AG as GraphAgent (app/agent.py)
    participant TL as Tools (app/tools.py)
    participant ST as Store (app/store.py)
    C->>M: tool graph.query(question)
    M->>M: _bind_default builds store and model once
    M->>AG: ask(question)
    AG-->>M: Result with refusal, supported or unsupported
    M-->>C: status, answer, template, paths, passages
    C->>M: tool graph.path(source, target)
    M->>TL: find_entities for source and target
    M->>TL: shortest_path up to max_depth
    TL->>ST: list graph records
    M-->>C: list of hops, empty when no path
    C->>M: tool passages.search(query)
    M->>TL: search_passages(query)
    M-->>C: ranked passages
```
