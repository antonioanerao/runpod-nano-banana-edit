# Runpod Nano Banana Edit

API para editar imagens por IA usando FastAPI, Redis/RQ e Runpod. A aplicação recebe uma instrução de edição (`query`) e uma ou mais URLs de imagem, enfileira o processamento e retorna o status do job.

## Stack

- FastAPI para a API HTTP
- Redis + RQ para fila de processamento
- MySQL para armazenar tokens de acesso
- Runpod para edição de imagem
- `uv` para dependências Python

## Configuração

Copie o arquivo de exemplo:

```bash
cp .env.example .env
```

Configure pelo menos:

```env
ADMIN_API_TOKENS="seu-token-admin-aqui"
RUNPOD_API_KEY="seu-token-runpod-aqui"
RUNPOD_IMAGE_ENDPOINT="https://api.runpod.ai/v2/google-nano-banana-2-edit/runsync"
```

Os tokens de uso da API ficam no banco MySQL, na tabela `allowed_tokens`. O token em `ADMIN_API_TOKENS` serve apenas para administrar esses tokens.

## Docker

Suba os serviços:

```bash
docker compose up -d --build
```

A API fica disponível em:

```text
http://127.0.0.1:8001
```

O worker da fila usa `WORKER_CONCURRENCY` para processar múltiplos jobs no mesmo container:

```env
WORKER_CONCURRENCY=5
```

## Tokens

Crie um token de uso:

```bash
curl -X POST "http://127.0.0.1:8001/admin/tokens" \
  -H "Authorization: Bearer seu-token-admin-aqui" \
  -H "Content-Type: application/json" \
  -d '{"token":"seu-token-aqui","active":true}'
```

Se `token` não for informado, a API gera um automaticamente.

## Editar Imagem

`POST /enqueue` exige Bearer token de uso cadastrado no banco.

Envie uma imagem:

```bash
curl -X POST "http://127.0.0.1:8001/enqueue" \
  -H "Authorization: Bearer seu-token-aqui" \
  -F "query=Substitua o fundo por um escritório tecnológico" \
  -F "image_url=https://example.com/imagem-base.png"
```

Envie múltiplas imagens repetindo o campo `image_url`:

```bash
curl -X POST "http://127.0.0.1:8001/enqueue" \
  -H "Authorization: Bearer seu-token-aqui" \
  -F "query=A primeira imagem é a base. A segunda imagem é a referência de rosto. Substitua apenas o rosto da pessoa da primeira imagem pelo rosto da segunda." \
  -F "image_url=https://example.com/base.png" \
  -F "image_url=https://example.com/rosto.png"
```

A resposta retorna o ID local do job:

```json
{
  "task_id": "abc123",
  "status": "queued"
}
```

## Status

`GET /status/{task_id}` é público.

```bash
curl "http://127.0.0.1:8001/status/abc123"
```

Durante o processamento, a resposta pode incluir o ID e status da Runpod:

```json
{
  "status": "processing",
  "runpod_job_id": "runpod-job-id",
  "runpod_status": "IN_PROGRESS"
}
```

Quando concluir:

```json
{
  "status": "done",
  "result": {
    "status": "done",
    "query": "...",
    "source_image_urls": ["https://example.com/base.png"],
    "response": {
      "status": "COMPLETED",
      "output": {
        "result": "https://image.runpod.ai/.../result.png"
      }
    },
    "elapsed_seconds": 40.74
  }
}
```

## Desenvolvimento

Instale as dependências:

```bash
uv sync
```

Rode a API localmente:

```bash
uv run python -m uvicorn src.app:app --reload
```

Rode o worker localmente:

```bash
uv run python -m src.worker
```
