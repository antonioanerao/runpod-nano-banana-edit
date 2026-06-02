# Image Edit API

API para editar imagens por IA usando FastAPI, Redis/RQ e providers externos. A aplicação recebe uma instrução de edição (`query`), uma ou mais URLs de imagem, enfileira o processamento e retorna o status do job.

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
GOOGLE_AISTUDIO_API_KEY="seu-token-google-aistudio-aqui"
GOOGLE_AISTUDIO_API_VERSION="v1beta"
GOOGLE_AISTUDIO_MODEL="google/gemini-3.1-flash-image-preview"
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

Providers disponíveis:

```text
1 = Runpod
2 = Google AI Studio
```

Envie uma imagem:

```bash
curl -X POST "http://127.0.0.1:8001/enqueue" \
  -H "Authorization: Bearer seu-token-aqui" \
  -F "provider=1" \
  -F "query=Substitua o fundo por um escritório tecnológico" \
  -F "image_url=https://example.com/imagem-base.png"
```

Para usar Google AI Studio, envie `provider=2`. O projeto baixa as URLs informadas, envia as imagens como `inline_data` para o Gemini e salva a imagem gerada no volume compartilhado.

Envie múltiplas imagens repetindo o campo `image_url`:

```bash
curl -X POST "http://127.0.0.1:8001/enqueue" \
  -H "Authorization: Bearer seu-token-aqui" \
  -F "provider=1" \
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
  "provider": "runpod",
  "runpod_job_id": "runpod-job-id",
  "runpod_status": "IN_PROGRESS"
}
```

Jobs do Google AI Studio não retornam ID externo no status, porque a chamada REST é síncrona no worker.

As imagens geradas localmente podem ser baixadas pelo endpoint público:

```bash
curl "http://127.0.0.1:8001/download/arquivo.png"
```

Quando concluir:

```json
{
  "status": "done",
  "provider": "runpod",
  "result": {
    "status": "done",
    "query": "...",
    "provider": "runpod",
    "source_image_urls": ["https://example.com/base.png"],
    "provider_result": {
      "output": {
        "result": "https://image.runpod.ai/.../result.png"
      }
    },
    "elapsed_seconds": 40.74
  }
}
```

## Prompt de exemplo

Para usar o prompt de exemplo, use as imagens auxiliares que estão na pasta images


```
You will create a soccer trading card (figurinha) by combining THREE input images.

IMAGE 1 is the CARD TEMPLATE — the empty card design with frame, logo, decorative "7" and a golden bottom name slot. Preserve this template EXACTLY: same colors, same frame, same logos, same proportions, same golden slot. Do NOT redraw or restyle the template — treat it as a fixed background.

IMAGE 2 is the PERSON photo. Use this person in the central panel of the card. Keep the person's FACE, HAIR, SKIN TONE, EXPRESSION and HEAD ANGLE IDENTICAL to this original photo — do not stylize, do not change the face, do not age them, do not redraw features. Photographic fidelity to image 2 is CRITICAL. CRITICAL: the person in the final card MUST be wearing the jersey from IMAGE 3, not their original clothes from IMAGE 2.

IMAGE 3 is the OFFICIAL TEAM JERSEY — a dark navy soccer shirt with: a YELLOW V-shaped collar trim, a small white Nike-style swoosh on the LEFT CHEST, a NEON-GREEN/LIME hexagonal crest with the "{ }" curly-braces symbol on the RIGHT CHEST, and yellow trim on the short sleeve cuffs. Near the BOTTOM HEM there are colorful diagonal stripes (blue, yellow, green, red) — but in this figurinha those stripes will NOT be visible because we crop high (see framing rules below). It is MANDATORY that the person in the final card is wearing THIS EXACT navy jersey with the yellow V-collar, the white swoosh on the left chest and the lime-green "{ }" hex crest on the right chest. Replace whatever clothing the person was wearing in IMAGE 2 with this jersey. Reproduce the navy color, the yellow V-collar, the white swoosh on the left chest and the lime-green "{ }" hex crest on the right chest faithfully. Do NOT keep the original shirt/clothes from IMAGE 2.

FRAMING RULES (very important):
- Show the person from the TOP OF THE HEAD down to roughly MID-CHEST only (around the line of the chest crest / nipple line).
- DO NOT show the arms or the sleeves of the jersey. The frame must cut ABOVE where the sleeves begin — only head, hair, neck, the very top of the shoulders, and the upper chest area of the jersey are visible.
- DO NOT show the bottom hem of the jersey or the colorful diagonal stripes — they are outside the frame because the crop is high.
- The lower edge of the visible torso/jersey must fade/blend smoothly into the dark background of the card's central panel — no hard edge, no halo, no checkerboard, no white fill behind the person.
- Center the person horizontally in the central panel and anchor them so the head and hair are NEVER cropped at the top.

Then write the name “Antonio Anerão” in the golden bottom slot, centered, in a bold condensed sporty uppercase font, dark color readable on gold, fitting inside the slot with comfortable padding.

Also write the player position “Defensor OpenSource“ as a small uppercase label directly above the name slot (or inside the top of the slot if there is no room above), in a smaller condensed sporty font, same dark readable color, centered. Keep it subtle — clearly smaller than the name.

Output: a single PNG image, 3:4 aspect ratio, the finished trading card. No extra text, no watermarks, no borders added.
```
