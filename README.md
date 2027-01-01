# IntegrateIQ

AI-assisted API integration intelligence. Upload OpenAPI/Swagger specifications, compare versions, inspect downstream impact, retrieve relevant documentation, generate smoke tests, and review remediation suggestions before applying them.

## Run locally (no cloud account required)

Requirements: Python 3.11+, Node.js 20+, npm.

```bash
cp .env.example .env
python -m venv .venv
# Windows: .venv\\Scripts\\activate
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.app:app --reload
```

In another terminal:
```bash
cd frontend && npm install && npm run dev
```
Open http://localhost:5173. API docs: http://localhost:8000/docs.

Optional local LLM: install Ollama and run `ollama pull llama3.2`; set `OLLAMA_BASE_URL` and `OLLAMA_MODEL` in `.env`. Core parsing, deterministic breaking-change analysis, dependency graph, retrieval fallback and test generation work without an LLM or API key.

## Capabilities
- Upload JSON/YAML OpenAPI 3.x and Swagger 2.x documents, plus Markdown, text and source-code knowledge files.
- Compare two versions for removed operations, required parameter additions, removed schema properties and incompatible type changes.
- Register service dependencies and trace downstream impact.
- Retrieve relevant API documentation with local TF-IDF search.
- Optional Ollama-powered natural-language explanations and remediation suggestions.
- Generate pytest/httpx smoke-test files and execute safe user-provided base URLs.
- Save suggestions as pending; explicit approval is required before an approved status is recorded.
- SQLite persistence, request validation, health endpoint, CORS configuration and automated tests.

## Architecture
React + Vite dashboard -> FastAPI REST API -> OpenAPI analyzer / dependency graph / retrieval / optional Ollama service -> SQLite. No cloud resources are provisioned. Deployment is intentionally deferred.

## API
See interactive OpenAPI docs at `/docs`. Main routes: `/api/health`, `/api/specs`, `/api/specs/upload`, `/api/knowledge/upload`, `/api/analyze`, `/api/dependencies`, `/api/ask`, `/api/tests/generate`, `/api/tests/run`, `/api/suggestions`, `/api/suggestions/generate`, `/api/suggestions/{id}/approve`.

## Evaluation
Run `pytest -q` from the repository root. Tests cover breaking-change detection and dependency impact. For a real deployment, add auth/tenant isolation, secret management, rate limits, audit retention, async job workers, isolated test execution and a security review before exposing the service publicly.

## Free-first stack
FastAPI, Pydantic, SQLite, React, Vite, pytest, scikit-learn, PyYAML and Ollama are open-source/free to run locally. Ollama is optional. AWS free-tier eligibility and quotas change; no AWS resources or costs are assumed by this repository.

## Sample walkthrough
1. Upload examples/payments-v1.yaml and examples/payments-v2.yaml from the dashboard, using the same service name (for example, payments).
2. Compare the v1 baseline against v2. The analyzer should report the added required tenant header and removed response property.
3. Add dependencies such as payments -> orders and orders -> portal to inspect transitive impact.
4. Upload source or Markdown files to the knowledge base and ask a question. Start Ollama locally for generated answers; otherwise retrieval context is returned.

## Production-readiness boundary
This repository is a local-first MVP foundation. Before production exposure, implement authentication/authorization, tenant-scoped data access, audit logs, secret management, upload malware/content scanning, robust OpenAPI reference resolution, schema-aware request/response contract tests, background jobs, observability, rate limiting, secure egress controls and a full security/performance evaluation. The current approval endpoint records approval but deliberately does not push code changes to GitHub. Cloud deployment is deferred.
