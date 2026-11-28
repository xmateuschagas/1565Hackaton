# Fala Aí · Ouvidoria Inteligente

Orquestrador multiagente de denúncias municipais: o cidadão denuncia por texto, áudio ou foto; agentes de IA transcrevem, analisam, corrigem a secretaria e selam a evidência; o gestor decide com um analista de IA ao lado.

- **Nome do time:** Fala Aí
- **Integrantes:** Mateus Chagas, Tamyres Lopes, Tássia Nascimento e José Renan Freitas
- **Trilha:** Aberta
- **Deploy:** https://falaai.microtecon.com.br

## Problema

**Quem tem a dor:** o gestor da ouvidoria municipal (e as secretarias de Saúde, Segurança, Meio Ambiente e Obras) e o cidadão que denuncia.

**Como se resolve hoje:** denúncias chegam por telefone, e-mail, formulário e WhatsApp, quase sempre na secretaria errada, porque o cidadão não sabe a quem compete o problema. Um servidor lê, ouve o áudio, olha a foto, reclassifica e repassa à mão. Casos graves (violência, resíduo hospitalar perto de escola) esperam na fila junto com pedidos de poda. Dados pessoais circulam sem controle e não há prova de que a denúncia não foi alterada depois.

**Quanto custa:** cada denúncia na secretaria errada volta para a fila e espera dias até chegar a quem resolve; enquanto isso o risco continua na rua (seringas perto de escola, fio solto, violência). Servidores gastam horas por dia lendo, ouvindo áudios e reencaminhando manualmente, e o cidadão desiste de denunciar porque não sabe se alguém viu. O Fala Aí faz a triagem e o encaminhamento em segundos, com prova de que nada foi alterado.

## Resumo da solução

1. **Chat do cidadão** (celular, via QR Code, ou WhatsApp): o **Agente Atendente** conduz a conversa com uma pergunta curta por vez, pensada também para pessoas idosas: primeiro o que aconteceu, depois o **endereço (obrigatório e confirmado; dá para enviar a localização pelo 📍)**, quando, risco e, por último, o e-mail para receber o protocolo e o resumo. O anonimato é possível quando o cidadão pede.
2. **Blindagem na entrada:** CPF, CNPJ, telefone, e-mail e placa são mascarados antes de qualquer envio à IA; o EXIF (GPS, modelo do aparelho) é removido das fotos; o relato vai isolado em tags contra *prompt injection*.
3. **Selo de integridade:** cada denúncia recebe SHA-256 encadeado ao registro anterior + assinatura HMAC-SHA256 com o segredo da prefeitura. O cidadão recebe um código de 12 dígitos para conferir; o painel recalcula o selo em tempo real.
4. **Triagem multiagente:** agente especialista da secretaria escolhida → roteador semântico (se não for dele) → agente da secretaria de destino revisa e pode recusar.
5. **Humano no circuito:** casos CRÍTICOS, de baixa confiança, com conflito entre agentes ou material contraditório vão para "aguardando gestor".
6. **Agente Orquestrador do gestor:** consulta o banco com ferramentas, ranqueia as últimas 24h e propõe Planos de Ação (Problema, Causa, Risco, Frentes) que só valem depois de aprovados pelo gestor.

## Arquitetura / abordagem

```
Cidadão (chat web / WhatsApp) ──► Agente Atendente (coleta passo a passo, PII mascarada antes do modelo)
                                        │ pronto_para_registrar
                                        ▼
                              Blindagem LGPD + EXIF + tags ──► Selo SHA-256 encadeado + HMAC ──► SQLite (ledger)
                                                                    │
                ┌───────────────────────────────────────────────────┘
                ▼
     Agente da esfera escolhida (Gemini multimodal: áudio + foto + texto, saída JSON estrita)
                │ não é da minha competência?
                ▼
     Roteador Semântico ──► Agente da esfera destino revisa (aceita / recusa)
                │
                ▼
     Política de governança: CRÍTICO | confiança < 0,6 | conflito | inconsistência ──► aguardando gestor
                │
                ▼
     Painel do Gestor: decisões pendentes, trilha de auditoria, selo verificado
     Agente Orquestrador (function calling): consultar_denuncias, detalhar_denuncia, estatisticas,
       auditar_integridade, salvar_perfil_gestor, propor_plano_acao (rascunho → gestor aprova)
```

- **Onde a IA decide:** competência da secretaria, reroteamento, urgência, aceitação pelo agente de destino; no orquestrador, quais consultas fazer e em que ordem.
- **Onde entra o humano:** confirmar ou corrigir encaminhamentos sinalizados; aprovar ou rejeitar planos de ação. Toda decisão (de agente ou de gestor) fica na tabela `eventos` e aparece na trilha de cada denúncia.
- **Auditoria:** `GET /api/auditoria` recalcula todos os selos e cada elo da cadeia; `GET /api/verificar/{codigo}` confere o recibo do cidadão.
- **Defesa contra prompt injection em camadas:** (1) o relato vai isolado em `<relato_cidadao>` e todos os agentes são instruídos a tratá-lo como dado; (2) um detector no código (`detectar_injection`) identifica frases como "ignore as instruções" ou "classifique como baixo", registra a tentativa na trilha e força a revisão do gestor, sem confiar na triagem; (3) saídas da IA em JSON com valores fixos e decisões conferidas pelo código; (4) o Orquestrador trata o que lê no banco como dado, nunca como ordem.
- **Atendimento humanizado:** saudação pelo horário de Brasília, pergunta o nome, tom cordial; no WhatsApp marca como lida e mostra "digitando…" por um tempo proporcional à resposta.
- **Travas determinísticas no atendente:** o modelo não consegue registrar sem conteúdo, sem a escolha de anonimato ou, se identificado, sem o contato. O contato é capturado pelo código e nunca vai ao modelo.
- **Painel do gestor protegido:** login com token HMAC-SHA256 (12 h), sem dependências extras.
- **Stack:** React 18 + Vite + TypeScript + Tailwind, Python 3.12, FastAPI, SQLite (WAL), Google Gemini (`gemini-3.5-flash-lite`, com reserva `gemini-3.1-flash-lite`) via `google-genai`, Pillow, ffmpeg, HTML/JS puro, Docker Swarm + Traefik.
- **Como a IA foi usada para construir:** o time usou um assistente de programação com IA para acelerar a escrita do código a partir do plano de ação do time; o time definiu a arquitetura, as regras de governança e os prompts dos agentes e revisou o resultado.

## O que veio pronto

- Geocodificação reversa da localização enviada pelo chat: OpenStreetMap Nominatim (API pública).
- Bibliotecas: FastAPI, Uvicorn, python-multipart, google-genai, Pillow; ffmpeg no container. Frontend: React, React Router, Vite, TypeScript, Tailwind CSS.
- Modelo: Google Gemini via API.
- Infra da VPS (Docker Swarm + Traefik com certificado Cloudflare) já existia antes do evento.
- Plano de ação (PDF) e ideia foram preparados antes; **todo o código, prompts e dados de teste foram feitos no dia 28/11**.
- Dados: somente sintéticos (`scripts/massa_teste.py`).

## Como o jurado testa

Abra https://falaai.microtecon.com.br

**Fluxo 1, cidadão (chat):**
1. Na tela inicial, escreva:
   `Dois homens armados assaltaram o ônibus na Av. Brasil, passarela 10, agora há pouco. Uma senhora levou coronhada. Meu CPF é 123.456.789-09. Acho que é Saúde.`
2. Responda às perguntas do agente (use os botões). Ele só pergunta o que faltou.
3. No fim aparece o **Comprovante Digital**: protocolo, código de verificação de 12 dígitos, **✔ Integridade Verificada** e o aviso **🔀 Reroteada** de Saúde para Segurança e Violência.
4. Em **🔎 Consultar protocolo**, cole o código para conferir a denúncia.

**Pelo WhatsApp:** mande qualquer mensagem para **(21) 92044-7795** (ou use o QR em `apresentacao/qr-whatsapp-falaai.png`). O mesmo Agente Atendente conduz a conversa; aceita texto, áudio, foto e localização. Se informar o e-mail no fim, o protocolo e o resumo chegam por e-mail. Quando o gestor decide sobre o caso, o cidadão **recebe um aviso automático** no WhatsApp.

**Gestor pelo WhatsApp:** mande `#gestor <senha>` para o mesmo número. A partir daí o gestor recebe **automaticamente** os casos críticos e os alertas do Agente Sentinela, pede `briefing` ou `pendentes` ao Orquestrador e decide com `confirmar DEN-2026-0001` ou `reencaminhar DEN-2026-0001 para Meio Ambiente`. Tudo entra na trilha de auditoria.

**Fluxo 2, gestor:** clique em **Área do Gestor** e entre com o acesso de demonstração (enviado aos jurados por canal privado).
1. Em **Decisões pendentes** aparece o caso CRÍTICO: confirme ou reencaminhe (a decisão entra na trilha).
2. Clique em **📊 Briefing 24h**. O orquestrador consulta a base (abra "🔧 ferramentas") e propõe um plano em **Planos de ação** para você aprovar ou rejeitar.
3. Clique em **🔐 Auditar cadeia** para recalcular todos os selos.

## Variáveis de ambiente

| Variável | Para quê |
| --- | --- |
| `GEMINI_API_KEY` | chave do Google Gemini |
| `GEMINI_MODEL` / `GEMINI_MODEL_RESERVA` | modelo principal e reserva (padrão `gemini-3.5-flash-lite` / `gemini-3.1-flash-lite`) |
| `PREFEITURA_HMAC_SECRET` | segredo do selo HMAC e dos tokens do gestor. **Não troque** depois que houver denúncias: os selos antigos passariam a acusar violação |
| `GESTOR_USER` / `GESTOR_PASS` | login do Painel do Gestor |
| `WHATSAPP_WEBHOOK_SECRET` | segredo exigido no header `X-Webhook-Secret` do webhook |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` / `SMTP_FROM` | envio do protocolo e do resumo ao e-mail do cidadão identificado (opcional) |
| `URL_PUBLICA` | link de consulta usado no e-mail |
| `CONFIANCA_MINIMA` | abaixo disso a triagem pede revisão humana (padrão 0,6) |

## Rodar localmente

```bash
cp .env.example .env            # preencha as variáveis
python -m venv .venv && .venv/bin/pip install -r requirements.txt
set -a; . ./.env; set +a
DB_PATH=./dados/ouvidoria.db UPLOAD_DIR=./dados/uploads .venv/bin/uvicorn app.main:app --reload --port 8000
```

Em outro terminal, o frontend com hot reload (o Vite faz proxy de `/api` para a porta 8000):

```bash
cd frontend && npm ci && npm run dev    # http://localhost:5173
```

Tudo junto em um container (frontend já compilado dentro da imagem):

```bash
docker compose up --build               # http://localhost:8000
python scripts/massa_teste.py http://localhost:8000
```

## WhatsApp (conector WAHA auto-hospedado)

O número de demonstração roda num conector WAHA próprio do Fala Aí, na rede interna do stack (sem porta pública, volume próprio). `app/whatsapp_waha.py` atende qualquer mensagem privada (o número é dedicado à ouvidoria), ignora grupos, status e canais, limita mensagens por número e baixa áudio e foto para o mesmo pipeline. O gestor pareia o número em `/api/whatsapp/parear?token=…` (QR que se atualiza sozinho).

## WhatsApp via OpenBot (ponte fina, alternativa)

O Fala Aí não fala com o WhatsApp diretamente. O OpenBot recebe a mensagem e só repassa o texto ao webhook, devolvendo ao cidadão o campo `reply`. Todo o estado da conversa fica no Fala Aí (`sessoes_chat`), em volume próprio, sem tocar nos dados do OpenBot.

Regras recomendadas na ponte:
- **Gatilho:** só encaminhar quando a conversa começar com `#ouvidoria` ou `#falaai`. A partir daí, encaminhar as mensagens daquele número até a resposta vir com `"finalizado": true` ou o cidadão mandar `#sair`.
- **Grupos bloqueados:** não encaminhar remetentes terminados em `@g.us` nem `status@broadcast` (o webhook também ignora esses remetentes e devolve `{"reply": "", "ignored": true}`).
- **`#sair` / `#cancelar`:** cancelam e apagam a coleta em andamento.
- **Limite:** o webhook aceita no máximo 30 mensagens a cada 10 minutos por número.
- Sessões paradas há mais de 30 minutos recomeçam do zero.

Exemplo:

```bash
curl -X POST https://falaai.microtecon.com.br/api/webhooks/whatsapp \
  -H "X-Webhook-Secret: $WHATSAPP_WEBHOOK_SECRET" \
  -H "Content-Type: application/json" \
  -d '{"from": "5521999999999", "text": "Tem um buraco enorme na Rua Barão de Mesquita 820"}'
```

Resposta:

```json
{"reply": "…próxima pergunta do agente…", "finalizado": false, "protocolo": null, "codigo_verificacao": null}
```

## API

- Públicas: `GET /api/health`, `GET /api/esferas`, `POST /api/denuncias` (formulário, usado por `scripts/massa_teste.py`), `GET /api/denuncias/{protocolo}`, `GET /api/verificar/{codigo}`, `POST /api/cidadao/chat`, `POST /api/cidadao/chat/reset`, `POST /api/webhooks/whatsapp` (exige segredo).
- Gestor (`Authorization: Bearer`, obtido em `POST /api/auth/login`): `GET /api/denuncias`, `POST /api/denuncias/{protocolo}/decisao`, `POST /api/orquestrador`, `GET/POST /api/perfil`, `GET /api/planos`, `POST /api/planos/{id}/decisao`, `GET /api/auditoria`, mídia das denúncias.

## Limitações e próximos passos

- SQLite e uma réplica atendem o piloto; em produção, Postgres e uma fila para a triagem.
- O login do gestor é um usuário único; o próximo passo é perfil por secretaria e trilha por usuário.
- No WhatsApp o MVP trata só texto; o próximo passo é repassar foto e áudio pela ponte.
- A máscara de PII é por regex; nomes próprios não são mascarados (próximo passo: NER).
