# Agentic flow

This state diagram shows the loop that `GraphAgent.ask` runs for each question. It is a plain sequence of steps with no LangGraph and no approval gate. Refused and unsupported answers still reach the query log, so every question leaves a record.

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
