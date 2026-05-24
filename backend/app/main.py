from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except Exception:
    pass

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .agent import AgentRunner
from .sample_data import CATALOG


app = FastAPI(title="NL2SQL Agent Learning Demo")
runner = AgentRunner()
static_dir = Path(__file__).resolve().parent / "static"

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if static_dir.exists():
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(static_dir / "index.html")


class DirectRequest(BaseModel):
    input_text: str


class MigrationRequest(BaseModel):
    input_text: str


class DataAgentRequest(BaseModel):
    question: str
    system: str
    schema_name: str
    table: str


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "llm_mode": "mock" if runner.llm.use_mock else "real",
        "model": runner.llm.model,
    }


@app.get("/api/catalog")
def catalog() -> dict:
    return CATALOG


@app.post("/api/direct")
def direct(request: DirectRequest) -> dict:
    return runner.direct_llm(request.input_text)


@app.post("/api/migration-agent")
def migration_agent(request: MigrationRequest) -> dict:
    return runner.run_migration(request.input_text)


@app.post("/api/data-agent")
def data_agent(request: DataAgentRequest) -> dict:
    return runner.run_data_agent(
        request.question,
        {"system": request.system, "schema": request.schema_name, "table": request.table},
    )
