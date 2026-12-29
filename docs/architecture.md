# Architecture

This diagram shows the components of the drug interaction graph assistant and how they relate. The FastAPI app and the MCP server both call the same `GraphAgent`, which uses the tools, the query router and the store. The graph lives in PostgreSQL records, a local stand-in for Amazon Neptune Analytics.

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
