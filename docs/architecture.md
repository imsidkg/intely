# Intely Agent - Architecture

## System Architecture (Mermaid)

```mermaid
graph TB
    subgraph "User Interface"
        UI[Intely Visual Builder]
        NL[Natural Language Input]
        DASH[Monitoring Dashboard]
    end

    subgraph "API Layer"
        GW[FastAPI Gateway<br/>/api/v2/agentic/*]
        AUTH[Auth + Tenant Isolation]
        AUDIT[Audit Logger]
    end

    subgraph "Orchestrator (LangGraph)"
        ORCH[Orchestrator Graph]
        HITL[Human-in-the-Loop<br/>Approval Gates]
        STATE[State Manager<br/>+ Checkpointing]
    end

    subgraph "Agents"
        DA[Discovery Agent<br/>API/FHIR Introspection]
        SMA[Semantic Mapping Agent<br/>Field Mapping + Transform]
        WA[Workflow Agent<br/>JSON Builder + Code Gen]
        GA[Guardian Agent<br/>Schema Drift + Self-Heal]
    end

    subgraph "Knowledge Layer"
        RAG[RAG Pipeline]
        VDB[(pgvector<br/>Vector Store)]
        KB[Knowledge Base<br/>FHIR Specs, HL7, Templates]
        EMB[Embedding Service]
    end

    subgraph "LLM Providers"
        CLAUDE[Claude 3.5/4]
        GPT[GPT-4o Fallback]
    end

    subgraph "Existing Intely Platform"
        CONN[Connector Library]
        BUILDER[Workflow Builder Engine]
        EXEC[Execution Engine<br/>2B+ txn/month]
        STORE[(Integration Store)]
    end

    subgraph "External Systems"
        EHR[EHR Systems<br/>Epic, Cerner, etc.]
        FHIR_SRV[FHIR Servers]
        HL7[HL7 v2 Endpoints]
    end

    NL --> GW
    UI --> GW
    DASH --> GW
    GW --> AUTH --> ORCH
    GW --> AUDIT

    ORCH --> DA
    ORCH --> SMA
    ORCH --> WA
    ORCH --> GA
    ORCH --> HITL
    ORCH --> STATE

    DA --> RAG
    SMA --> RAG
    WA --> RAG
    GA --> RAG

    RAG --> VDB
    RAG --> KB
    RAG --> EMB

    DA --> CLAUDE
    SMA --> CLAUDE
    WA --> CLAUDE
    GA --> CLAUDE
    CLAUDE -.fallback.-> GPT

    DA --> EHR
    DA --> FHIR_SRV
    DA --> HL7
    GA --> FHIR_SRV

    WA --> BUILDER
    WA --> CONN
    ORCH --> EXEC
    ORCH --> STORE

    GA --> EXEC
```

## Agent Communication Flow

```mermaid
sequenceDiagram
    participant U as User
    participant O as Orchestrator
    participant D as Discovery Agent
    participant S as Semantic Mapping Agent
    participant W as Workflow Agent
    participant G as Guardian Agent
    participant H as Human Approval

    U->>O: "Connect scheduling app to Epic<br/>for appointment sync"
    O->>D: Discover endpoints & schemas
    D->>D: Introspect FHIR metadata
    D-->>O: Integration brief + confidence

    O->>S: Map fields between systems
    S->>S: RAG lookup + LLM mapping
    S-->>O: Field mappings + transforms

    O->>W: Generate workflow
    W->>W: Build visual JSON + code
    W-->>O: Complete workflow definition

    O->>H: Request approval
    H-->>O: Approved (with optional edits)

    O->>O: Deploy workflow
    O-->>U: Integration live!

    loop Every polling interval
        G->>G: Check for schema drift
        G-->>O: Drift detected!
        O->>S: Re-map affected fields
        S-->>O: Updated mappings
        O->>H: Approve auto-fix?
        H-->>O: Approved
        O-->>U: Self-healed notification
    end
```

## Tech Stack

| Layer | Technology | Version | Rationale |
|-------|-----------|---------|-----------|
| Agent Orchestration | LangGraph | 0.3.x | First-class state machines, checkpointing, human-in-the-loop |
| LLM (Primary) | Claude 3.5 Sonnet / Claude 4 | latest | Best structured output, strong medical domain knowledge |
| LLM (Fallback) | GPT-4o | latest | Redundancy for availability |
| Vector Store | pgvector on PostgreSQL | 0.3.x | Already in Intely stack, no new infra, good enough for MVP |
| Embeddings | text-embedding-3-large | latest | Best price/performance for domain-specific retrieval |
| API Framework | FastAPI | 0.115.x | Async, OpenAPI docs, existing team familiarity |
| Validation | Pydantic v2 | 2.7.x | Native to LangChain + FastAPI, structured LLM output |
| FHIR Parsing | fhir.resources | 7.x | Official FHIR resource models in Pydantic |
| Schema Diffing | DeepDiff | 8.x | Robust nested object comparison for drift detection |
| Logging | structlog | 24.x | Structured JSON logs, audit-friendly |
| Observability | OpenTelemetry | 1.28.x | Distributed tracing across agents |
| Tenant Isolation | Row-Level Security + namespace | - | PostgreSQL RLS + Kubernetes namespaces |
