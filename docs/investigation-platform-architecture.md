# Agentic Investigation Platform — Architecture

## Concept

Investigators upload images of persons of interest (POIs). A vision pipeline
extracts identity / biometric / contextual features, persists them to an
immutable evidence store, and exposes a chat interface. An **orchestrator
agent** routes natural-language questions to specialized **sub-agents**, each
bound to a specific data source across Azure, AWS, and GCP. Results are fused,
cited, and returned with chain-of-custody metadata.

## Core layers

| Layer          | Purpose                                                                  |
| -------------- | ------------------------------------------------------------------------ |
| Ingestion      | Image upload, malware scan, EXIF/geo extraction, face/object detection, embeddings |
| Evidence store | Immutable case files, vector index for similarity, audit log             |
| Agent fabric   | Orchestrator + specialist agents (Identity, OSINT, Records, Geo, Comms, Financial) |
| Data planes    | Multi-cloud data sources (each agent owns its connectors)                |
| Experience     | Chat UI, case timeline, citations, human-in-the-loop approvals           |
| Governance     | AuthN/Z (Entra), policy, redaction, audit, eDiscovery                    |

## Architecture diagram

```mermaid
flowchart TB
    subgraph User["👤 Investigator Experience"]
        UI[Chat UI + Case Workspace<br/>React / Static Web App]
        Upload[Image Upload<br/>Drag & drop POI photos]
    end

    subgraph Edge["🛡️ Edge & Governance"]
        APIM[Azure API Management<br/>AuthN/Z, throttling, audit]
        Entra[Microsoft Entra ID<br/>RBAC + Conditional Access]
        Policy[Policy Engine<br/>PII redaction, jurisdiction rules]
    end

    subgraph Ingestion["📥 Ingestion Pipeline - Azure"]
        Intake[Intake Function<br/>Azure Functions]
        AV[Defender / ClamAV<br/>malware scan]
        Vision[Azure AI Vision<br/>face, object, OCR, EXIF]
        Embed[Embedding Service<br/>Azure OpenAI / CLIP]
        Blob[(Azure Blob<br/>Immutable evidence<br/>WORM + legal hold)]
    end

    subgraph Memory["🧠 Shared Memory & Index"]
        AISearch[(Azure AI Search<br/>vector + hybrid index)]
        Cosmos[(Cosmos DB<br/>case graph & metadata)]
        Audit[(Log Analytics<br/>chain-of-custody audit)]
    end

    subgraph Orchestrator["🤖 Agent Fabric - Microsoft Foundry"]
        Orch{{Orchestrator Agent<br/>plans, routes, fuses}}
        Critic{{Critic / Verifier Agent<br/>citation + confidence check}}
        HITL[Human-in-the-loop<br/>approval queue]
    end

    subgraph Agents["🕵️ Specialist Agents"]
        IdAgent[Identity Agent<br/>face match, alias resolution]
        OSINTAgent[OSINT Agent<br/>open-web + social]
        RecAgent[Records Agent<br/>warrants, prior cases]
        GeoAgent[Geo Agent<br/>location, movement, imagery]
        CommsAgent[Comms Agent<br/>call/message metadata]
        FinAgent[Financial Agent<br/>transactions, sanctions]
    end

    subgraph AzureData["☁️ Azure Data Sources"]
        FaceDB[(Azure AI Face<br/>biometric gallery)]
        Fabric[(Microsoft Fabric<br/>case warehouse)]
        ADX[(Azure Data Explorer<br/>comms telemetry)]
    end

    subgraph AWSData["🟧 AWS Data Sources"]
        Rekog[AWS Rekognition<br/>partner face gallery]
        S3[(S3 + Athena<br/>archived case files)]
        Neptune[(Neptune<br/>relationship graph)]
    end

    subgraph GCPData["🟦 GCP Data Sources"]
        Vertex[Vertex AI Search<br/>OSINT corpus]
        BQ[(BigQuery<br/>financial txns, sanctions lists)]
        Earth[Earth Engine<br/>satellite imagery]
    end

    subgraph Partners["🤝 External / Partner APIs"]
        Interpol[Interpol / NCIC<br/>watchlists]
        Telco[Telco metadata API]
        Bank[Banking / FinCEN]
    end

    Upload --> APIM
    UI <--> APIM
    APIM --> Entra
    APIM --> Intake
    APIM --> Orch
    Entra -.-> Policy
    Policy -.-> Orch

    Intake --> AV --> Vision --> Embed
    Vision --> Blob
    Embed --> AISearch
    Vision --> Cosmos
    Blob --> Audit

    Orch <--> Critic
    Orch --> HITL
    Orch <--> AISearch
    Orch <--> Cosmos
    Orch --> IdAgent
    Orch --> OSINTAgent
    Orch --> RecAgent
    Orch --> GeoAgent
    Orch --> CommsAgent
    Orch --> FinAgent

    IdAgent --> FaceDB
    IdAgent --> Rekog
    RecAgent --> Fabric
    RecAgent --> S3
    RecAgent --> Interpol
    CommsAgent --> ADX
    CommsAgent --> Telco
    GeoAgent --> Earth
    GeoAgent --> Neptune
    OSINTAgent --> Vertex
    OSINTAgent --> Neptune
    FinAgent --> BQ
    FinAgent --> Bank

    IdAgent -.audit.-> Audit
    OSINTAgent -.audit.-> Audit
    RecAgent -.audit.-> Audit
    GeoAgent -.audit.-> Audit
    CommsAgent -.audit.-> Audit
    FinAgent -.audit.-> Audit

    classDef azure fill:#0078D4,stroke:#004578,color:#fff
    classDef aws fill:#FF9900,stroke:#8B4500,color:#000
    classDef gcp fill:#4285F4,stroke:#1A4480,color:#fff
    classDef agent fill:#6B46C1,stroke:#2D1B69,color:#fff
    classDef gov fill:#107C10,stroke:#054505,color:#fff
    classDef partner fill:#5C2D91,stroke:#2A1456,color:#fff

    class APIM,Entra,Policy,Intake,AV,Vision,Embed,Blob,AISearch,Cosmos,Audit,FaceDB,Fabric,ADX azure
    class Rekog,S3,Neptune aws
    class Vertex,BQ,Earth gcp
    class Orch,Critic,IdAgent,OSINTAgent,RecAgent,GeoAgent,CommsAgent,FinAgent,HITL agent
    class Interpol,Telco,Bank partner
```

## Agent-to-data-source map

| Agent          | Primary cloud | Data sources                                            | Sample question                                  |
| -------------- | ------------- | ------------------------------------------------------- | ------------------------------------------------ |
| **Identity**   | Azure + AWS   | Azure AI Face, AWS Rekognition partner gallery          | "Is this the same person from case #4421?"       |
| **OSINT**      | GCP           | Vertex AI Search over open-web crawl, Neptune graph     | "What public profiles match this face?"          |
| **Records**    | Azure + AWS   | Microsoft Fabric warehouse, S3/Athena, Interpol API     | "Any prior warrants or sealed records?"          |
| **Geo**        | GCP + AWS     | Earth Engine satellite, Neptune movement graph          | "Where was this individual last seen?"           |
| **Comms**      | Azure         | ADX telemetry, telco metadata API                       | "Who did they contact in the last 30 days?"      |
| **Financial**  | GCP           | BigQuery transactions, FinCEN/sanctions                 | "Any sanctioned-entity transfers?"               |

## Key design choices

- **Azure as the control plane** — orchestration, identity, evidence-of-record,
  and audit live in Azure for compliance and chain-of-custody. Other clouds are
  reached via federated identity (Entra Workload ID → AWS IAM / GCP Workload
  Identity Federation), no long-lived keys.
- **Microsoft Foundry agent fabric** — orchestrator + critic pattern with HITL
  gates for any action that leaves the tenant or affects a person's record.
- **Immutable evidence** — Blob WORM with legal hold ensures original images
  can't be tampered with; all derived features are versioned.
- **Policy engine in the path** — every agent call is wrapped with
  jurisdiction / PII rules (e.g., a query may be allowed in one region but
  require a warrant attestation in another).
- **Vector + graph fusion** — AI Search for similarity, Neptune for
  relationship traversal across cases / people / places.
