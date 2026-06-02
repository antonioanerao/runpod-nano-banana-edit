import os
import time

import requests
from rq import get_current_job


PENDING_STATUSES = {"IN_QUEUE", "IN_PROGRESS"}


def process(query: str, image_urls: list[str]) -> dict:
    endpoint = os.getenv("RUNPOD_IMAGE_ENDPOINT", "").strip()
    api_key = os.getenv("RUNPOD_API_KEY", "").strip()
    timeout = int(os.getenv("RUNPOD_TIMEOUT_SECONDS", "120"))

    if not endpoint:
        raise RuntimeError("RUNPOD_IMAGE_ENDPOINT não configurado")
    if not api_key:
        raise RuntimeError("RUNPOD_API_KEY não configurado")

    request_payload = build_payload(query, image_urls)
    response = requests.post(
        endpoint,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        json=request_payload,
        timeout=timeout,
    )
    raise_for_error(response)
    response_payload = response.json()
    return wait_for_completion(
        endpoint=endpoint,
        api_key=api_key,
        initial_payload=response_payload,
        timeout=timeout,
    )


def build_payload(query: str, image_urls: list[str]) -> dict:
    input_payload = {
        "prompt": query,
        "images": image_urls,
        "resolution": os.getenv("RUNPOD_IMAGE_RESOLUTION", "1k"),
        "output_format": os.getenv("RUNPOD_IMAGE_OUTPUT_FORMAT", "png"),
        "enable_safety_checker": os.getenv(
            "RUNPOD_ENABLE_SAFETY_CHECKER", "true"
        ).lower() == "true",
    }

    for field, env_name in (
        ("width", "RUNPOD_IMAGE_WIDTH"),
        ("height", "RUNPOD_IMAGE_HEIGHT"),
    ):
        value = os.getenv(env_name, "").strip()
        if value:
            input_payload[field] = int(value)

    return {"input": input_payload}


def raise_for_error(response: requests.Response) -> None:
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        raise RuntimeError(
            f"Erro ao chamar Runpod: HTTP {response.status_code} - {response.text}"
        ) from exc


def wait_for_completion(
    endpoint: str,
    api_key: str,
    initial_payload: dict,
    timeout: int,
) -> dict:
    status = initial_payload.get("status")
    runpod_job_id = initial_payload.get("id")
    _save_runpod_meta(runpod_job_id, status)

    if status not in PENDING_STATUSES:
        return initial_payload
    if not runpod_job_id:
        raise RuntimeError(f"Runpod retornou status {status} sem id do job")

    poll_interval = float(os.getenv("RUNPOD_POLL_INTERVAL_SECONDS", "2"))
    max_wait = int(os.getenv("RUNPOD_POLL_TIMEOUT_SECONDS", str(timeout)))
    deadline = time.monotonic() + max_wait
    status_endpoint = _status_endpoint(endpoint, runpod_job_id)

    while time.monotonic() < deadline:
        time.sleep(poll_interval)
        payload = _get_json(status_endpoint, api_key, timeout)
        status = payload.get("status")
        _save_runpod_meta(runpod_job_id, status)

        if status == "COMPLETED":
            return payload
        if status == "FAILED":
            raise RuntimeError(f"Runpod falhou: {payload}")

    raise RuntimeError(f"Runpod não concluiu o job {runpod_job_id} em {max_wait}s")


def _get_json(url: str, api_key: str, timeout: int) -> dict:
    response = requests.get(
        url,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=timeout,
    )
    raise_for_error(response)
    return response.json()


def _status_endpoint(endpoint: str, runpod_job_id: str) -> str:
    base_endpoint = endpoint.rstrip("/")
    if base_endpoint.endswith("/runsync"):
        base_endpoint = base_endpoint[: -len("/runsync")]
    elif base_endpoint.endswith("/run"):
        base_endpoint = base_endpoint[: -len("/run")]
    return f"{base_endpoint}/status/{runpod_job_id}"


def _save_runpod_meta(runpod_job_id: str | None, status: str | None = None) -> None:
    job = get_current_job()
    if job is None:
        return

    if runpod_job_id:
        job.meta["runpod_job_id"] = runpod_job_id
    if status:
        job.meta["runpod_status"] = status
    job.save_meta()
