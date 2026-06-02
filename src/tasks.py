import time
from src.providers import process_with_provider, provider_name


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
    start = time.perf_counter()
    provider_result = process_with_provider(provider, query, image_urls)
    elapsed = round(time.perf_counter() - start, 2)

    return {
        "status": "done",
        "query": query,
        "provider": provider_name(provider),
        "source_image_urls": image_urls,
        "provider_result": provider_result,
        "elapsed_seconds": elapsed
    }
