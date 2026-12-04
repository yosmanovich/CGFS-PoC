``` mermaid
flowchart LR
    A[SAP/HANA] --> N[Data API and normalization]
    B[Azure SQL / Synapse] --> N
    C[Blob / Parquet / Delta] --> N
    D[Partner APIs] --> N
    N --> K[Common data contract]
    K --> AI[Foundry orchestration]
    AI --> UI[One conversational interface]
```