import os
import time

import requests
from rq import get_current_job


RUNPOD_PENDING_STATUSES = {"IN_QUEUE", "IN_PROGRESS"}


def _runpod_payload(query: str, image_url: str) -> dict:
    input_payload = {
        "prompt": query,
        "images": [image_url],
        "resolution": os.getenv("RUNPOD_IMAGE_RESOLUTION", "1k"),
        "output_format": os.getenv("RUNPOD_IMAGE_OUTPUT_FORMAT", "png"),
        "enable_safety_checker": os.getenv(
            "RUNPOD_ENABLE_SAFETY_CHECKER", "true"
        ).lower() == "true",
    }

    width = os.getenv("RUNPOD_IMAGE_WIDTH", "").strip()
    if width:
        input_payload["width"] = int(width)

    height = os.getenv("RUNPOD_IMAGE_HEIGHT", "").strip()
    if height:
        input_payload["height"] = int(height)

    return {"input": input_payload}


def _extract_image_url(response_payload: dict) -> str | None:
    output = response_payload.get("output")
    if isinstance(output, dict):
        image_url = output.get("image_url")
        if isinstance(image_url, str) and image_url:
            return image_url
        result = output.get("result")
        if isinstance(result, str) and result:
            return result
    return None


def _runpod_status_endpoint(endpoint: str, runpod_job_id: str) -> str:
    base_endpoint = endpoint.rstrip("/")
    if base_endpoint.endswith("/runsync"):
        base_endpoint = base_endpoint[: -len("/runsync")]
    elif base_endpoint.endswith("/run"):
        base_endpoint = base_endpoint[: -len("/run")]
    return f"{base_endpoint}/status/{runpod_job_id}"


def _raise_for_runpod_error(response: requests.Response) -> None:
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        raise RuntimeError(
            f"Erro ao chamar Runpod: HTTP {response.status_code} - {response.text}"
        ) from exc


def _save_runpod_meta(runpod_job_id: str | None, status: str | None = None) -> None:
    job = get_current_job()
    if job is None:
        return

    if runpod_job_id:
        job.meta["runpod_job_id"] = runpod_job_id
    if status:
        job.meta["runpod_status"] = status
    job.save_meta()


def _wait_for_runpod_completion(
    endpoint: str,
    api_key: str,
    initial_payload: dict,
    timeout: int,
) -> dict:
    status = initial_payload.get("status")
    runpod_job_id = initial_payload.get("id")
    _save_runpod_meta(runpod_job_id, status)
    if status not in RUNPOD_PENDING_STATUSES:
        return initial_payload
    if not runpod_job_id:
        raise RuntimeError(f"Runpod retornou status {status} sem id do job")

    poll_interval = float(os.getenv("RUNPOD_POLL_INTERVAL_SECONDS", "2"))
    max_wait = int(os.getenv("RUNPOD_POLL_TIMEOUT_SECONDS", str(timeout)))
    deadline = time.monotonic() + max_wait
    status_endpoint = _runpod_status_endpoint(endpoint, runpod_job_id)

    while time.monotonic() < deadline:
        time.sleep(poll_interval)
        response = requests.get(
            status_endpoint,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
        )
        _raise_for_runpod_error(response)
        payload = response.json()
        status = payload.get("status")
        _save_runpod_meta(runpod_job_id, status)
        if status == "COMPLETED":
            return payload
        if status == "FAILED":
            raise RuntimeError(f"Runpod falhou: {payload}")

    raise RuntimeError(f"Runpod não concluiu o job {runpod_job_id} em {max_wait}s")


def process_job(query: str, image_url: str) -> dict:
    """
    Edita uma imagem na Runpod a partir da query informada.

    Args:
        query (str): Descrição da edição que será aplicada.
        image_url (str): URL pública da imagem de referência.
    Returns:
        status (string): indicando que a tarefa terminou.
        query (string): o mesmo texto recebido como entrada.
        source_image_url (string): URL da imagem original informada.
        image_url (string): URL da imagem editada, quando retornada pela Runpod.
        response (dict): payload completo retornado pela Runpod.
        elapsed_seconds (float): tempo gasto para executar a tarefa.
    """
    endpoint = os.getenv("RUNPOD_IMAGE_ENDPOINT", "").strip()
    api_key = os.getenv("RUNPOD_API_KEY", "").strip()
    timeout = int(os.getenv("RUNPOD_TIMEOUT_SECONDS", "120"))

    if not endpoint:
        raise RuntimeError("RUNPOD_IMAGE_ENDPOINT não configurado")
    if not api_key:
        raise RuntimeError("RUNPOD_API_KEY não configurado")

    start = time.perf_counter()
    response = requests.post(
        endpoint,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        json=_runpod_payload(query, image_url),
        timeout=timeout,
    )
    _raise_for_runpod_error(response)
    response_payload = response.json()
    response_payload = _wait_for_runpod_completion(
        endpoint=endpoint,
        api_key=api_key,
        initial_payload=response_payload,
        timeout=timeout,
    )
    elapsed = round(time.perf_counter() - start, 2)

    return {
        "status": "done",
        "query": query,
        "source_image_url": image_url,
        "image_url": _extract_image_url(response_payload),
        "response": response_payload,
        "elapsed_seconds": elapsed
    }
