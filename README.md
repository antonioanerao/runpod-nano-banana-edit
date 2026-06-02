# Exemplo de Fila em Python com FastAPI + RQ (Redis Queue)

Aplicação simples que demonstra **enfileiramento de tarefas** em background usando [FastAPI](https://fastapi.tiangolo.com/), [Redis](https://redis.io/) e [RQ](https://python-rq.org/).

### Dependências com uv

Este projeto usa `uv` com dependências declaradas em `pyproject.toml` e travadas em `uv.lock`.

```bash
uv sync
```

### Uso rápido com Docker

1. **Copie o arquivo de variáveis de ambiente**  
   ```bash
   cp .env.example .env
   ```
   Configure `ADMIN_API_TOKENS` com um token administrativo. Os tokens de uso da API ficam na tabela `allowed_tokens`.
   
2. Build a imagem e suba os containers
   ```bash
   docker compose up -d --build
   ```
   
3. As rotas diponíveis estão em `http://127.0.0.1:8000/docs` ou IP + Porta se você alterou no `Dockerfile` e `docker-compose.yml`

### Autenticação

As rotas `POST /enqueue` e `GET /status/{task_id}` exigem token Bearer cadastrado no banco:

```bash
curl -X POST "http://127.0.0.1:8000/enqueue" \
  -H "Authorization: Bearer seu-token-aqui" \
  -F "query=Transforme a pessoa em uma personagem de fantasia segurando uma banana digital" \
  -F "image_url=https://example.com/imagem-base-1.png" \
  -F "image_url=https://example.com/imagem-base-2.png"
```

O token administrativo configurado em `ADMIN_API_TOKENS` permite gerenciar os tokens de uso:

```bash
curl -X POST "http://127.0.0.1:8000/admin/tokens" \
  -H "Authorization: Bearer seu-token-admin-aqui" \
  -H "Content-Type: application/json" \
  -d '{"token":"seu-token-aqui","active":true}'
```

Se `token` não for informado, a API gera um token automaticamente.
