import os


PROVIDER_RUNPOD = 1
PROVIDER_GOOGLE_AISTUDIO = 2

PROVIDER_NAMES = {
    PROVIDER_RUNPOD: "runpod",
    PROVIDER_GOOGLE_AISTUDIO: "google_aistudio",
}


def provider_name(provider: int) -> str:
    return PROVIDER_NAMES.get(provider, "unknown")


def provider_job_timeout(provider: int) -> int:
    if provider == PROVIDER_GOOGLE_AISTUDIO:
        return int(os.getenv("GOOGLE_AISTUDIO_JOB_TIMEOUT_SECONDS", "300"))
    return int(os.getenv("RUNPOD_JOB_TIMEOUT_SECONDS", "300"))


def process_with_provider(provider: int, query: str, image_urls: list[str]) -> dict:
    if provider == PROVIDER_RUNPOD:
        from src.providers.runpod import process

        return process(query=query, image_urls=image_urls)
    if provider == PROVIDER_GOOGLE_AISTUDIO:
        from src.providers.google_aistudio import process

        return process(query=query, image_urls=image_urls)

    raise RuntimeError("Provider inválido")
