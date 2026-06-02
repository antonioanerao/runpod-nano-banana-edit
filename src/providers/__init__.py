PROVIDER_RUNPOD = 1

PROVIDER_NAMES = {
    PROVIDER_RUNPOD: "runpod",
}


def provider_name(provider: int) -> str:
    return PROVIDER_NAMES.get(provider, "unknown")
