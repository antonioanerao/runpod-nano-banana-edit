from typing import Any, Optional
from rq.job import Job
from src.providers import provider_name


def job_result(job: Job):
    if hasattr(job, "return_value"):
        return job.return_value()
    return job.result


def normalize_image_urls(image_url: list[str]) -> list[str]:
    urls: list[str] = []
    for value in image_url:
        urls.extend(url.strip() for url in value.split(",") if url.strip())
    return urls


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


def job_provider(job: Job) -> str | None:
    if len(job.args) < 3:
        return None
    return provider_name(job.args[2])
