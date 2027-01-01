# Architecture

```mermaid
flowchart LR
  UI[React dashboard] --> API[FastAPI REST API]
  API --> DB[(SQLite)]
  API --> OA[OpenAPI analyzer]
  API --> DG[Dependency graph]
  API --> RAG[TF-IDF retrieval]
  RAG --> DOCS[(API docs and source text)]
  RAG --> LLM[Optional local Ollama]
  API --> TG[pytest test generator]
  API --> APR[Human approval queue]
```

## Data flow
1. Upload OpenAPI/Swagger documents and optional source/docs text.
2. Validate and normalize OpenAPI operations; persist metadata and source text in SQLite.
3. Compare normalized operations and schemas using deterministic compatibility rules.
4. Traverse provider-to-consumer edges to identify downstream services.
5. Retrieve relevant text with TF-IDF. If Ollama is reachable, use it for a grounded answer or remediation draft; otherwise return retrieval output.
6. Generated remediation is stored as pending. Approval is a separate state transition and does not write to a repository.

## Trust boundaries
- Uploaded text is treated as data and is never executed.
- Generated tests are downloaded by the user; the backend does not execute generated code.
- The optional test-run route sends GET requests only to a caller-provided localhost or HTTPS base URL. For public deployments, add DNS/IP allowlists and egress controls.
- This development build has no authentication or tenant isolation. Do not expose it to untrusted networks until those controls are implemented.
