"""IntegrateIQ API."""
import json, os, re, sqlite3, uuid
from pathlib import Path
from typing import Any
import yaml
import httpx
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, HttpUrl
from .analyzer import parse_spec, analyze_changes
from .services import dependency_impact, retrieve, ask_ollama, explain_changes

DB = os.getenv("DATABASE_PATH", "./integrateiq.db")
app = FastAPI(title="IntegrateIQ API", version="1.0.0", description="API compatibility and integration intelligence")
origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def connect():
    db = sqlite3.connect(DB); db.row_factory = sqlite3.Row
    return db

@app.on_event("startup")
def startup():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS specs(id TEXT PRIMARY KEY,name TEXT,version TEXT,service TEXT,document TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS dependencies(provider TEXT,consumer TEXT,PRIMARY KEY(provider,consumer));
        CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY,title TEXT,text TEXT);
        CREATE TABLE IF NOT EXISTS suggestions(id TEXT PRIMARY KEY,operation TEXT,code TEXT,status TEXT DEFAULT 'pending',created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)

class Dependency(BaseModel):
    provider: str = Field(min_length=1,max_length=120)
    consumer: str = Field(min_length=1,max_length=120)

class AskRequest(BaseModel):
    question: str = Field(min_length=3,max_length=2000)

class SuggestionRequest(BaseModel):
    operation: str
    code: str = Field(min_length=1,max_length=20000)

class SuggestionGenerateRequest(BaseModel):
    operation: str = Field(min_length=1,max_length=300)
    context: str = Field(min_length=10,max_length=12000)

class TestRunRequest(BaseModel):
    base_url: str = Field(min_length=8,max_length=500)
    paths: list[str] = Field(min_length=1,max_length=30)

@app.get("/api/health")
def health():
    return {"status":"ok","service":"IntegrateIQ","llm":"optional-local-Ollama"}

@app.get("/api/specs")
def list_specs():
    with connect() as db:
        return [dict(r) | {"document":None} for r in db.execute("SELECT id,name,version,service,created_at FROM specs ORDER BY created_at DESC")]

@app.post("/api/specs/upload")
async def upload_spec(file: UploadFile = File(...), service: str = Form("default")):
    if not file.filename or not file.filename.lower().endswith((".json",".yaml",".yml")):
        raise HTTPException(400,"Upload a .json, .yaml or .yml OpenAPI file")
    raw = await file.read()
    if len(raw) > int(os.getenv("MAX_UPLOAD_MB","5")) * 1024 * 1024:
        raise HTTPException(413,"File exceeds upload limit")
    try:
        document = json.loads(raw) if file.filename.lower().endswith(".json") else yaml.safe_load(raw)
        parsed = parse_spec(document)
    except (ValueError, yaml.YAMLError, json.JSONDecodeError) as exc:
        raise HTTPException(422,f"Invalid API specification: {exc}")
    sid = str(uuid.uuid4())
    with connect() as db:
        db.execute("INSERT INTO specs(id,name,version,service,document) VALUES(?,?,?,?,?)",
                   (sid,parsed["title"],str(parsed["version"]),service,json.dumps(parsed)))
        db.execute("INSERT INTO docs(id,title,text) VALUES(?,?,?)",
                   (sid,parsed["title"],json.dumps(document,ensure_ascii=False)[:100000]))
    return {"id":sid,"name":parsed["title"],"version":parsed["version"],"service":service,"operations":len(parsed["operations"])}

@app.post("/api/analyze")
def analyze(old_id: str, new_id: str):
    with connect() as db:
        rows = db.execute("SELECT id,document,service FROM specs WHERE id IN (?,?)",(old_id,new_id)).fetchall()
    by_id = {r["id"]:r for r in rows}
    if old_id not in by_id or new_id not in by_id: raise HTTPException(404,"Both spec IDs must exist")
    result = analyze_changes(json.loads(by_id[old_id]["document"]),json.loads(by_id[new_id]["document"]))
    service = by_id[new_id]["service"]
    with connect() as db:
        edges = [dict(r) for r in db.execute("SELECT provider,consumer FROM dependencies")]
    result["service"] = service
    result["affected_services"] = dependency_impact(edges,service)
    result["explanation"] = explain_changes(result["changes"],[])
    return result

@app.get("/api/dependencies")
def get_dependencies():
    with connect() as db: return [dict(r) for r in db.execute("SELECT provider,consumer FROM dependencies")]

@app.post("/api/dependencies")
def add_dependency(edge: Dependency):
    if edge.provider == edge.consumer: raise HTTPException(422,"A service cannot depend on itself")
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO dependencies(provider,consumer) VALUES(?,?)",(edge.provider,edge.consumer))
    return {"status":"saved","edge":edge.model_dump()}

@app.delete("/api/dependencies")
def delete_dependency(provider: str, consumer: str):
    with connect() as db: db.execute("DELETE FROM dependencies WHERE provider=? AND consumer=?",(provider,consumer))
    return {"status":"deleted"}

@app.post("/api/knowledge/upload")
async def upload_knowledge(file: UploadFile = File(...)):
    allowed = (".md", ".txt", ".py", ".js", ".ts", ".json", ".yaml", ".yml")
    if not file.filename or not file.filename.lower().endswith(allowed):
        raise HTTPException(400, "Upload a text, Markdown, source-code or API specification file")
    raw = await file.read()
    if len(raw) > int(os.getenv("MAX_UPLOAD_MB", "5")) * 1024 * 1024:
        raise HTTPException(413, "File exceeds upload limit")
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(422, "Only UTF-8 text files are supported")
    doc_id = str(uuid.uuid4())
    title = Path(file.filename).name
    with connect() as db:
        db.execute("INSERT INTO docs(id,title,text) VALUES(?,?,?)", (doc_id,title,content[:100000]))
    return {"id":doc_id,"title":title,"characters":len(content)}

@app.post("/api/suggestions/generate")
async def generate_suggestion(request: SuggestionGenerateRequest):
    prompt = ("Review this API integration context and propose a minimal, safe Python remediation. "
              "Return code only, do not claim it was tested. Context:\\n" + request.context)
    code = await ask_ollama(prompt)
    if not code:
        code = "# Ollama is unavailable. Add a local LLM to generate a remediation proposal.\\n# Context: " + request.context[:1000]
    sid = str(uuid.uuid4())
    with connect() as db:
        db.execute("INSERT INTO suggestions(id,operation,code) VALUES(?,?,?)", (sid,request.operation,code))
    return {"id":sid,"operation":request.operation,"code":code,"status":"pending",
            "message":"Generated or placeholder suggestion queued for human review; nothing was applied."}

@app.post("/api/ask")
async def ask(request: AskRequest):
    with connect() as db: docs = [dict(r) for r in db.execute("SELECT id,title,text FROM docs")]
    matches = retrieve(request.question,docs)
    context = "\n".join(f"[{m['title']}] {m['text'][:1800]}" for m in matches)
    prompt = "Answer only from the supplied API documentation. If unsupported, say so.\nCONTEXT:\n"+context+"\nQUESTION:"+request.question
    answer = await ask_ollama(prompt) if matches else None
    return {"answer":answer or ("Retrieved context:\n"+context if context else "No matching API documentation found. Upload an OpenAPI specification first."),
            "sources":[{"title":m["title"],"score":m["score"]} for m in matches],"llm_used":bool(answer)}

@app.post("/api/tests/generate")
def generate_tests(spec_id: str):
    with connect() as db: row = db.execute("SELECT document FROM specs WHERE id=?",(spec_id,)).fetchone()
    if not row: raise HTTPException(404,"Specification not found")
    spec = json.loads(row["document"])
    lines = ['"""Generated IntegrateIQ smoke tests. Set API_BASE_URL before running."""','import os, pytest, httpx','','BASE = os.getenv("API_BASE_URL", "http://localhost:8000")','']
    for item in spec["operations"].values():
        method, path = item["method"].lower(), item["path"]
        safe_path = re.sub(r"[^a-zA-Z0-9_]+", "_", path.replace("{","").replace("}","")).strip("_") or "root"
        lines += [f"def test_{method}_{safe_path}():",f'    response = httpx.request("{method.upper()}", BASE + "{path.replace("{","").replace("}","")}", timeout=10)',"    assert response.status_code < 500",""]
    return {"filename":"test_generated_api.py","content":"\n".join(lines),"count":len(spec["operations"])}

@app.post("/api/tests/run")
async def run_tests(request: TestRunRequest):
    base = request.base_url.rstrip("/")
    if not base.startswith(("http://127.0.0.1","http://localhost","https://")):
        raise HTTPException(422,"Use localhost or an HTTPS test server")
    results=[]
    async with httpx.AsyncClient(timeout=10,follow_redirects=False) as client:
        for path in request.paths:
            if not path.startswith("/") or path.startswith("//"): raise HTTPException(422,"Paths must be absolute URL paths")
            try:
                response=await client.get(base+path)
                results.append({"path":path,"status_code":response.status_code,"passed":response.status_code<500})
            except httpx.HTTPError as exc: results.append({"path":path,"passed":False,"error":str(exc)})
    return {"results":results,"passed":sum(r["passed"] for r in results)}

@app.post("/api/suggestions")
def create_suggestion(request: SuggestionRequest):
    sid=str(uuid.uuid4())
    with connect() as db: db.execute("INSERT INTO suggestions(id,operation,code) VALUES(?,?,?)",(sid,request.operation,request.code))
    return {"id":sid,"status":"pending","message":"Saved for human review; no source files were changed."}

@app.get("/api/suggestions")
def list_suggestions():
    with connect() as db: return [dict(r) for r in db.execute("SELECT * FROM suggestions ORDER BY created_at DESC")]

@app.post("/api/suggestions/{suggestion_id}/approve")
def approve_suggestion(suggestion_id: str):
    with connect() as db:
        cur=db.execute("UPDATE suggestions SET status='approved' WHERE id=? AND status='pending'",(suggestion_id,))
        if not cur.rowcount: raise HTTPException(404,"Pending suggestion not found")
    return {"id":suggestion_id,"status":"approved","note":"Approval recorded. Applying code remains a separate, explicit integration step."}
