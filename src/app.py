import os
import uuid
from typing import Any, Optional
from dotenv import load_dotenv
from redis import Redis
from rq import Queue
from rq.job import Job
from rq.exceptions import NoSuchJobError
from fastapi import Depends, FastAPI, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from src.auth import (
    TokenCreateRequest,
    TokenListResponse,
    TokenRepository,
    TokenResponse,
    TokenUpdateRequest,
    build_auth_config_from_env,
    configure_auth,
    get_token_repo,
    verify_admin_token,
    verify_bearer_token,
)
from src.tasks import process_job

load_dotenv()
configure_auth(build_auth_config_from_env())

redis_conn = Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"))
q = Queue("processamento_tarefa", connection=redis_conn)

origins_env = os.getenv("APP_ORIGINS", "")
allowed_origins = [o.strip() for o in origins_env.split(",") if o.strip()]
show_admin_docs = os.getenv("ADMIN_DOCS_ENABLED", "false").lower() == "true"

app = FastAPI(title=os.getenv("APP_NAME"), version=os.getenv("APP_VERSION"))
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def _job_result(job: Job):
    if hasattr(job, "return_value"):
        return job.return_value()
    return job.result


def resolve_job_id(job: Any | None) -> Optional[str]:
    """Compatibiliza leitura de id do job entre versões do RQ."""
    if job is None:
        return None
    job_id = getattr(job, "id", None)
    if job_id:
        return str(job_id)
    get_id = getattr(job, "get_id", None)
    if callable(get_id):
        return get_id()
    return None


@app.get("/")
def index():
    return {
        "status": "success",
        "message": f"{os.getenv('APP_NAME')} - v{os.getenv('APP_VERSION')}"
    }


@app.post("/enqueue")
def enqueue(
    query: str = Form(...),
    image_url: str = Form(...),
    _token: TokenResponse = Depends(verify_bearer_token),
):
    query = query.strip()
    image_url = image_url.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query não pode ser vazia")
    if not image_url:
        raise HTTPException(status_code=400, detail="URL da imagem não pode ser vazia")

    job = q.enqueue(
        process_job,
        query,
        image_url,
        job_timeout=int(os.getenv("RUNPOD_JOB_TIMEOUT_SECONDS", "180")),
    )

    task_id = resolve_job_id(job)
    if not task_id:
        raise HTTPException(status_code=500, detail="Could not resolve job id")

    return {"task_id": task_id, "status": "queued"}


@app.get("/status/{task_id}")
def job_status(
    task_id: str,
    _token: TokenResponse = Depends(verify_bearer_token),
):
    try:
        job = Job.fetch(task_id, connection=redis_conn)
    except NoSuchJobError:
        raise HTTPException(status_code=400, detail="Job not found")

    if job.is_queued:
        response = {"status": "queued"}
        if job.meta.get("runpod_job_id"):
            response["runpod_job_id"] = job.meta["runpod_job_id"]
        return response
    if job.is_started:
        response = {"status": "processing"}
        if job.meta.get("runpod_job_id"):
            response["runpod_job_id"] = job.meta["runpod_job_id"]
        if job.meta.get("runpod_status"):
            response["runpod_status"] = job.meta["runpod_status"]
        return response
    if job.is_finished:
        result = _job_result(job)
        return {"status": "done", "result": result}
    if job.is_failed:
        return {"status": "failed", "error": str(job.exc_info)}


@app.get("/admin/tokens", response_model=TokenListResponse, include_in_schema=show_admin_docs)
def list_tokens(
    _auth: None = Depends(verify_admin_token),
    repo: TokenRepository = Depends(get_token_repo),
    active: Optional[bool] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    items = repo.list_tokens(active=active, limit=limit, offset=offset)
    return TokenListResponse(items=items, limit=limit, offset=offset)


@app.post(
    "/admin/tokens",
    response_model=TokenResponse,
    status_code=201,
    include_in_schema=show_admin_docs,
)
def create_token(
    payload: TokenCreateRequest,
    _auth: None = Depends(verify_admin_token),
    repo: TokenRepository = Depends(get_token_repo),
):
    token = (payload.token or uuid.uuid4().hex).strip()
    if not token:
        raise HTTPException(status_code=400, detail="Token inválido")
    return repo.create_token(token=token, active=payload.active)


@app.patch(
    "/admin/tokens/{token_id}",
    response_model=TokenResponse,
    include_in_schema=show_admin_docs,
)
def update_token(
    token_id: int,
    payload: TokenUpdateRequest,
    _auth: None = Depends(verify_admin_token),
    repo: TokenRepository = Depends(get_token_repo),
):
    return repo.set_active(token_id=token_id, active=payload.active)


@app.delete("/admin/tokens/{token_id}", status_code=204, include_in_schema=show_admin_docs)
def delete_token(
    token_id: int,
    _auth: None = Depends(verify_admin_token),
    repo: TokenRepository = Depends(get_token_repo),
):
    repo.delete_token(token_id=token_id)
    return None
