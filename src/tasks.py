import os
import time
import requests
from src.providers import PROVIDER_RUNPOD, provider_name
from src.providers.runpod import (
    build_payload,
    raise_for_error,
    wait_for_completion,
)


def process_job(query: str, image_urls: list[str], provider: int) -> dict:
    """
    Processa uma tarefa de edição de imagem a partir da query informada.

    Args:
        query (str): Descrição da edição que será aplicada.
        image_urls (list[str]): URLs públicas das imagens de referência.
        provider (int): Identificador do provider que executará a edição.
    Returns:
        status (string): indicando que a tarefa terminou.
        query (string): o mesmo texto recebido como entrada.
        provider (string): nome do provider usado no processamento.
        source_image_urls (list[string]): URLs das imagens originais informadas.
        provider_result (dict): payload completo retornado pelo provider.
        elapsed_seconds (float): tempo gasto para executar a tarefa.
    """
    if provider != PROVIDER_RUNPOD:
        raise RuntimeError("Provider inválido")

    endpoint = os.getenv("RUNPOD_IMAGE_ENDPOINT", "").strip()
    api_key = os.getenv("RUNPOD_API_KEY", "").strip()
    timeout = int(os.getenv("RUNPOD_TIMEOUT_SECONDS", "120"))

    if not endpoint:
        raise RuntimeError("RUNPOD_IMAGE_ENDPOINT não configurado")
    if not api_key:
        raise RuntimeError("RUNPOD_API_KEY não configurado")

    start = time.perf_counter()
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
    response_payload = wait_for_completion(
        endpoint=endpoint,
        api_key=api_key,
        initial_payload=response_payload,
        timeout=timeout,
    )
    elapsed = round(time.perf_counter() - start, 2)

    return {
        "status": "done",
        "query": query,
        "provider": provider_name(provider),
        "source_image_urls": image_urls,
        "provider_result": response_payload,
        "elapsed_seconds": elapsed
    }
