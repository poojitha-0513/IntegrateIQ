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
- Upload JSON/YAML OpenAPI 3.x and Swagger 2.x documents.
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
See interactive OpenAPI docs at `/docs`. Main routes: `/api/health`, `/api/specs`, `/api/specs/upload`, `/api/analyze`, `/api/dependencies`, `/api/ask`, `/api/tests/generate`, `/api/tests/run`, `/api/suggestions`, `/api/suggestions/{id}/approve`.

## Evaluation
Run `pytest -q` from the repository root. Tests cover breaking-change detection and dependency impact. For a real deployment, add auth/tenant isolation, secret management, rate limits, audit retention, async job workers, isolated test execution and a security review before exposing the service publicly.

## Free-first stack
FastAPI, Pydantic, SQLite, React, Vite, pytest, scikit-learn, PyYAML and Ollama are open-source/free to run locally. Ollama is optional. AWS free-tier eligibility and quotas change; no AWS resources or costs are assumed by this repository.
