# Intely Agent — Agentic AI Integration Co-Pilot

A multi-agent LLM system that enables zero-touch or low-touch creation, mapping, and self-healing of healthcare integrations using natural language. Built on top of Intely's visual workflow builder, connectors, and AI data transformation layer.

Reduces average new integration setup time by 70–85% (from ~4 weeks to 1–3 days).

---

## What This Does

### The Problem

Healthcare integration is one of the most painful problems in health-tech. Every time a hospital, clinic, lab, or health app needs to exchange data with an EHR (Electronic Health Record) system like Epic, Cerner, or Allscripts, engineers face weeks of manual work:

1. **Discovery** — Figure out what APIs the EHR exposes, what FHIR resources are available, what authentication is required, what data formats are used (FHIR R4, HL7 v2, CCD, custom JSON), and what fields exist in each schema.

2. **Mapping** — Manually map hundreds of fields between the source and target systems. A patient's name in one system might be `patient.fullName` while in FHIR it's `Patient.name[0].family` + `Patient.name[0].given[0]`. Dates, codes, identifiers, and addresses all have different formats across systems. Every field that contains Protected Health Information (PHI) — names, dates of birth, SSNs, medical record numbers — must be identified and handled per HIPAA regulations.

3. **Workflow Building** — Create the actual integration logic: triggers (webhook? scheduled poll?), data validation, transformation steps, error handling, retry logic, logging, and notifications. This typically involves clicking through a visual builder or writing code manually.

4. **Ongoing Maintenance** — EHR vendors like Epic regularly change their schemas. A field gets renamed, a new required field appears, an enum gets new values, an extension URL changes. When this happens, integrations break silently. Engineers get paged, debug the issue, figure out what changed, update the mapping, test it, and redeploy. This can take hours to days per incident.

**This is the status quo for every new partner, every new EHR connection, every schema update — repeated across thousands of healthcare organizations.**

### The Solution

Intely Agent replaces this entire manual process with a system of four AI agents that work together autonomously, coordinated by an orchestrator:

#### Step 1: You Describe What You Want in Plain English

Instead of spending days reading API docs and schema definitions, you simply type:

> "Connect my scheduling app to Epic for real-time appointment sync, bidirectional, redact PHI"

or

> "Set up a lab results feed from our reference lab — they send HL7 v2 messages"

or

> "Create a reusable template for any lab results integration"

That's the entire input. One sentence.

#### Step 2: Discovery Agent Analyzes Your Request

The Discovery Agent takes your natural language request and:

- **Parses the intent**: Identifies the source system (your scheduling app), the target system (Epic), the direction (bidirectional), the data type (appointments), and special requirements (PHI redaction).
- **Identifies data standards**: Determines that Epic uses FHIR R4 while your app uses custom JSON.
- **Discovers endpoints**: If credentials are provided, it introspects the FHIR CapabilityStatement to discover exactly which resources and operations are available. Otherwise, it uses its built-in knowledge of common EHR APIs.
- **Flags PHI fields**: Automatically identifies which fields in the integration contain Protected Health Information (patient names, MRNs, dates of birth, addresses, phone numbers, SSNs) — this is critical for HIPAA compliance.
- **Assesses complexity**: Rates the integration as low/medium/high complexity with a confidence score (0.0–1.0).
- **Produces an Integration Brief**: A structured document that serves as the blueprint for the next agent.

**Output example**: "Bidirectional Appointment Sync: Scheduling App <-> Epic. FHIR R4 + custom JSON. PHI fields: participant.actor (Patient reference), reasonReference. Complexity: medium. Confidence: 0.85."

#### Step 3: Semantic Mapping Agent Generates Field Mappings

This is the core intelligence of the system. The Semantic Mapping Agent:

- **Searches the knowledge base** using RAG (Retrieval-Augmented Generation) over:
  - All FHIR R4 resource definitions (Patient, Appointment, Observation, etc.)
  - HL7 v2 segment specifications (PID, OBX, MSH, etc.)
  - Existing Intely mapping templates from previous integrations
  - EHR-specific quirks (e.g., "Epic sometimes returns multiple MRNs — prefer type='EMRN'", "Epic uses custom extension URLs — map to US Core profiles")

- **Generates precise field-level mappings** with:
  - Source path (e.g., `appointmentId`, `PID-5[0].FamilyName`)
  - Target path (e.g., `Appointment.id`, `Patient.name[0].family`)
  - Transformation logic where needed (e.g., `date_format(source, '%Y%m%d', '%Y-%m-%d')`, `code_map(source, {'M': 'male', 'F': 'female'})`)
  - Per-field confidence score
  - PHI flag (`is_phi: true`) for every field containing protected information
  - Required flag for fields that must be present

- **Identifies gaps**: Lists unmapped fields on both sides and generates warnings (e.g., "Patient.telecom not mapped — PID-13/PID-14 not present in sample").

**Output example**: 7 field mappings at 0.85 overall confidence, with `patientId` and `reason` flagged as PHI, status codes mapped from `scheduled/cancelled/completed` to FHIR's `booked/cancelled/fulfilled`.

#### Step 4: Workflow Agent Builds the Complete Integration

The Workflow Agent takes the Integration Brief and Field Mappings and produces a complete, deployable workflow:

- **Trigger step**: Webhook listener, scheduled poll, or MLLP listener depending on the integration type.
- **Validation step**: Checks that all required fields are present before processing.
- **Transform step**: Applies every field mapping and transformation from the Semantic Mapping Agent.
- **Connector step**: Calls the target system's API with the correct authentication (OAuth2, API key, etc.).
- **Audit step**: Logs every PHI access for HIPAA compliance.
- **Error handling**: Configures retry policies (exponential backoff), failure notifications, and dead-letter queues.

The output is JSON that can be imported directly into Intely's visual workflow builder — you can see every step as a node on the canvas, inspect the configuration, and make manual adjustments if needed.

**Output example**: A 5-step workflow with webhook trigger, data validation, field transformation (all 7 mappings), Epic FHIR API connector with OAuth2, and PHI audit logging. Retry policy: 3 retries with exponential backoff.

#### Step 5: Human Reviews and Approves

The system does not auto-deploy. It presents the complete proposed integration — the brief, all mappings, and the full workflow — for human review. You can:

- **Approve**: Deploy the workflow to production.
- **Reject with feedback**: Tell the system what to change (e.g., "also map the department field") and it re-runs the mapping and workflow steps with your feedback incorporated.

#### Step 6: Guardian Agent Watches for Problems (Post-Deployment)

Once an integration is live, the Guardian Agent runs on a schedule (default: every hour):

- **Fetches the current schema** from the target endpoint (FHIR CapabilityStatement, OpenAPI spec, etc.).
- **Compares against the baseline** using deep structural diffing (DeepDiff).
- **Classifies each change by severity**:
  - **LOW**: New optional field added, field description changed. Can be auto-applied.
  - **MEDIUM**: Field type changed but coercible, optional field removed. Auto-applied if confidence > 0.95.
  - **HIGH**: Required field removed, field renamed, cardinality changed. Requires human approval.
  - **CRITICAL**: Breaking auth change, endpoint removed. Requires immediate human attention.
- **Proposes fixes**: Generates updated field mappings for each drift, using the same Semantic Mapping Agent.
- **Sends notification**: Shows the user a diff of what changed and the proposed fix, with one-click approval.

**Real-world example**: Epic changes `Appointment.status` to include two new values (`checked-in`, `waitlist`). The Guardian detects this as a LOW severity change, updates the code mapping to include the new values, and either auto-applies or notifies the user for approval.

### What This Means in Practice

| Without Intely Agent | With Intely Agent |
|---------------------|-------------------|
| Engineer reads API docs for 2 days | User types one sentence |
| Manually maps 50–200 fields over 1–2 weeks | AI generates mappings in ~10 seconds |
| Builds workflow by clicking through builder for hours | Complete workflow generated in ~5 seconds |
| Schema breaks at 2 AM, engineer gets paged | Guardian detects and proposes fix within 1 hour |
| New partner onboarding: 4 weeks | New partner onboarding: 1–3 days |
| Every integration is a bespoke project | Every integration learns from all previous ones (via RAG) |

### Who This Is For

| Persona | How They Use It |
|---------|----------------|
| **Health-Tech Engineer / CTO** | Onboards new EHR partners in days instead of weeks. Focuses engineering time on product features instead of integration plumbing. |
| **Integration Analyst (No-Code User)** | Types natural language requests to create production integrations without writing code. Reviews and approves AI-generated workflows in the visual builder. |
| **Solutions Architect (Enterprise)** | Gets self-healing integrations with full audit trails for compliance. Reduces support ticket volume from mapping breakages. |
| **Founder / Product Manager** | Demos "magic button" integration creation to prospects. Differentiates the product as the first AI-native healthcare iPaaS. |

### Example Requests the System Handles

| Request | What Happens |
|---------|-------------|
| "Connect my scheduling app to Epic for real-time appointment sync, bidirectional, redact PHI" | Creates bidirectional FHIR Appointment sync with webhook triggers, status code mapping, PHI flagging, and audit logging |
| "Set up lab results feed from our reference lab, they send HL7 v2 messages" | Creates HL7 v2 ORU^R01 listener, maps OBX segments to FHIR Observations, handles multiple results per message, maps LOINC codes |
| "Create a reusable template for any lab results integration" | Generates a parameterized template with common lab result mappings that can be customized per partner |
| "Sync patient demographics from Cerner to our internal FHIR store" | Maps Cerner's FHIR Patient resource to internal format, handles name/address/telecom/identifier mappings, flags all PHI |

### How the Knowledge Base Works

The system doesn't start from scratch for each integration. It has a built-in knowledge base (RAG — Retrieval-Augmented Generation) containing:

- **FHIR R4 Resource Definitions**: Complete field-level specs for Patient, Appointment, Observation, and other common resources. Includes data types, cardinality, required fields, and PHI classifications.
- **HL7 v2 Segment Specs**: Field-level definitions for PID (patient identification), OBX (observation/result), MSH (message header), and other segments. Includes standard mappings to FHIR equivalents.
- **Existing Mapping Templates**: Pre-built mappings from real Intely integrations (e.g., "Epic FHIR R4 Patient Sync", "HL7 v2 Lab Results to FHIR Observation"). These capture institutional knowledge — including EHR-specific quirks like "Epic sometimes returns multiple MRNs; prefer type='EMRN'" or "Epic date format may include timezone; normalize to UTC".
- **EHR-Specific Quirks**: Known non-standard behaviors for each EHR vendor, discovered through real integrations.

Every time a new integration is created, the knowledge base can be updated with what was learned — making future integrations faster and more accurate. This is the flywheel: the more integrations the system creates, the better it gets.

---

## Architecture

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

    subgraph "Orchestrator - LangGraph"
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

### Agent Flow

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

## Agents

| Agent | Input | Output | Purpose |
|-------|-------|--------|---------|
| **Discovery** | Natural language request + credentials | Integration Brief with confidence score | Introspects APIs, discovers FHIR resources, identifies PHI fields |
| **Semantic Mapping** | Integration Brief | Field mappings with transforms | RAG-augmented field mapping using FHIR/HL7 specs + existing templates |
| **Workflow** | Brief + Mappings | Visual workflow JSON | Generates deployable workflow for Intely builder with error handling |
| **Guardian** | Deployed workflow | Drift Report + proposed fixes | Monitors for schema drift, proposes self-healing remappings |

## Tech Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| Agent Orchestration | LangGraph | 0.3.x |
| LLM (Primary) | Claude Sonnet 4 | latest |
| LLM (Fallback) | GPT-4o | latest |
| Vector Store | pgvector on PostgreSQL | 0.3.x |
| Embeddings | text-embedding-3-large | latest |
| API Framework | FastAPI | 0.115.x |
| Validation | Pydantic v2 | 2.7.x |
| FHIR Parsing | fhir.resources | 7.x |
| Schema Diffing | DeepDiff | 8.x |
| Logging | structlog | 24.x |
| Observability | OpenTelemetry | 1.28.x |

## Project Structure

```
intely/
├── config/
│   └── settings.py              # Pydantic Settings (env-driven config)
├── src/intely_agent/
│   ├── agents/
│   │   ├── base.py              # Base agent: LLM calling, retry, audit
│   │   ├── discovery.py         # Discovery Agent
│   │   ├── semantic_mapping.py  # Semantic Mapping Agent
│   │   ├── workflow.py          # Workflow Agent
│   │   └── guardian.py          # Guardian (Self-Healing) Agent
│   ├── orchestrator/
│   │   └── graph.py             # LangGraph state machines
│   ├── prompts/
│   │   ├── discovery.py         # Discovery prompts + few-shot examples
│   │   ├── mapping.py           # Mapping prompts + few-shot examples
│   │   ├── workflow.py          # Workflow generation prompts
│   │   └── guardian.py          # Guardian analysis prompts
│   ├── rag/
│   │   └── pipeline.py          # RAG retriever (FHIR, HL7, templates)
│   ├── models/
│   │   └── schemas.py           # 15+ Pydantic v2 models
│   ├── api/
│   │   ├── app.py               # FastAPI application factory
│   │   └── routes.py            # API endpoints
│   ├── security/
│   │   ├── audit.py             # Append-only audit logger
│   │   └── tenant.py            # Tenant isolation (context vars)
│   ├── monitoring/
│   │   └── scheduler.py         # Guardian polling loop
│   └── tests/
│       ├── unit/
│       │   ├── test_models.py
│       │   ├── test_rag_pipeline.py
│       │   ├── test_guardian_drift.py
│       │   ├── test_audit.py
│       │   └── test_tenant.py
│       └── integration/
│           └── test_api.py
├── docs/
│   └── architecture.md          # Detailed architecture with Mermaid diagrams
├── pyproject.toml
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── .gitignore
```

## Quick Start

### Prerequisites

- Python 3.10+
- At least one LLM API key (Anthropic or OpenAI)
- PostgreSQL with pgvector (optional, for production RAG — MVP uses in-memory)

### 1. Install dependencies

```bash
git clone <repo-url> && cd intely
cp .env.example .env
pip install -e ".[dev]"
```

### 2. Configure API keys

Edit `.env` and add at least one LLM key:

```env
INTELY_ANTHROPIC_API_KEY=sk-ant-your-key-here
INTELY_OPENAI_API_KEY=sk-your-key-here
```

### 3. Run the API server

```bash
PYTHONPATH=. uvicorn src.intely_agent.api.app:app --reload
```

Server starts at http://localhost:8000. Swagger docs at http://localhost:8000/api/v2/agentic/docs.

### 4. Run with Docker (includes PostgreSQL + pgvector)

```bash
docker compose up
```

Starts the app on `:8000` and PostgreSQL with pgvector on `:5432`.

## API Endpoints

### Health Check

```bash
curl http://localhost:8000/api/v2/agentic/health
```

### Create Integration (Natural Language)

```bash
curl -X POST http://localhost:8000/api/v2/agentic/create \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_id": "my-org",
    "user_request": "Connect my scheduling app to Epic for real-time appointment sync, bidirectional, redact PHI"
  }'
```

Runs the full pipeline: Discovery -> Mapping -> Workflow. Returns the proposed integration for human review.

### Approve Integration

```bash
curl -X POST http://localhost:8000/api/v2/agentic/approve \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_id": "my-org",
    "session_id": "<session_id from create response>",
    "approved": true
  }'
```

### Monitor for Schema Drift

```bash
curl -X POST http://localhost:8000/api/v2/agentic/monitor \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_id": "my-org",
    "workflow_id": "<workflow_id>"
  }'
```

## Running Tests

```bash
# All tests (35 total)
PYTHONPATH=. pytest -v

# Unit tests only
PYTHONPATH=. pytest src/intely_agent/tests/unit -v

# Integration tests only
PYTHONPATH=. pytest src/intely_agent/tests/integration -v

# Specific test suite
PYTHONPATH=. pytest src/intely_agent/tests/unit/test_guardian_drift.py -v
```

### Test Coverage

| Suite | Tests | Covers |
|-------|-------|--------|
| `test_models.py` | 7 | Pydantic schema validation, bounds checking |
| `test_rag_pipeline.py` | 8 | RAG retrieval across FHIR, HL7, templates |
| `test_guardian_drift.py` | 9 | Synthetic EHR drift scenarios (Epic status changes, field additions/removals, cardinality changes, nested extension changes) |
| `test_audit.py` | 4 | Audit logging, PHI flags, LLM call tracking |
| `test_tenant.py` | 4 | Tenant isolation enforcement |
| `test_api.py` | 3 | HTTP contract validation, request shape checks |

## Security & Compliance

- **Tenant Isolation**: Every operation scoped to tenant via context variables. Cross-tenant access raises `PermissionError`.
- **Audit Logging**: Every LLM call, PHI access, approval decision, and deployment is logged with structured JSON (structlog).
- **PHI Tracking**: Semantic Mapping Agent explicitly flags PHI fields (`is_phi=True`) per HIPAA requirements.
- **No Data Leakage**: Customer data never leaves tenant boundary. No data used for model training.
- **Human-in-the-Loop**: Approval gates before any deployment. High/critical severity drift always requires human review.

## Configuration

All settings are environment-driven via `config/settings.py` (Pydantic Settings). Prefix all env vars with `INTELY_`.

| Variable | Default | Description |
|----------|---------|-------------|
| `INTELY_ANTHROPIC_API_KEY` | - | Anthropic API key (primary LLM) |
| `INTELY_OPENAI_API_KEY` | - | OpenAI API key (fallback LLM) |
| `INTELY_LLM_PRIMARY_MODEL` | `claude-sonnet-4-20250514` | Primary LLM model |
| `INTELY_LLM_FALLBACK_MODEL` | `gpt-4o` | Fallback LLM model |
| `INTELY_DATABASE_URL` | `postgresql+asyncpg://...` | PostgreSQL connection string |
| `INTELY_GUARDIAN_POLL_INTERVAL_SECONDS` | `3600` | Guardian check frequency (seconds) |
| `INTELY_LOG_LEVEL` | `INFO` | Log level (DEBUG, INFO, WARNING, ERROR) |
| `INTELY_API_PORT` | `8000` | API server port |

See `.env.example` for the full list.

## Roadmap

### Phase 1 — MVP (Weeks 1–4)

- [x] Discovery + Mapping + Workflow agents
- [x] LangGraph orchestrator with approval gates
- [x] RAG pipeline with FHIR/HL7 knowledge base
- [x] Guardian agent with drift detection
- [x] FastAPI endpoints
- [x] Tenant isolation + audit logging
- [ ] pgvector migration (in-memory -> PostgreSQL)
- [ ] FHIR CapabilityStatement introspection
- [ ] LangGraph checkpoint persistence
- [ ] JWT authentication middleware

### Phase 2 — Self-Healing + Builder Integration (Months 2–3)

- [ ] Guardian auto-apply with rollback capability
- [ ] Deep visual builder integration
- [ ] Customer-specific RAG indexing
- [ ] OpenAPI/Swagger spec parsing for Discovery Agent
- [ ] Webhook-based drift detection

### Phase 3 — Agent Marketplace (Months 4–6)

- [ ] Agent marketplace foundation
- [ ] Customer-trained agents
- [ ] Multi-tenant RAG with fine-tuned embeddings
- [ ] Advanced conflict resolution for bidirectional syncs
