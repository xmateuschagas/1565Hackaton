# Fala Aí · Ouvidoria Inteligente

Orquestrador multiagente de denúncias municipais: o cidadão denuncia por texto, áudio ou foto; agentes de IA transcrevem, analisam, corrigem a secretaria e selam a evidência; o gestor decide com um analista de IA ao lado.

- **Nome do time:** _(preencher)_
- **Integrantes:** _(preencher)_
- **Trilha:** Aberta
- **Deploy:** https://falaai.microtecon.com.br

## Problema

**Quem tem a dor:** o gestor da ouvidoria municipal (e as secretarias de Saúde, Segurança, Meio Ambiente e Obras) e o cidadão que denuncia.

**Como se resolve hoje:** denúncias chegam por telefone, e-mail, formulário e WhatsApp, quase sempre na secretaria errada, porque o cidadão não sabe a quem compete o problema. Um servidor lê, ouve o áudio, olha a foto, reclassifica e repassa à mão. Casos graves (violência, resíduo hospitalar perto de escola) esperam na fila junto com pedidos de poda. Dados pessoais circulam sem controle e não há prova de que a denúncia não foi alterada depois.

**Quanto custa:** cada reencaminhamento manual leva dias entre secretarias; um caso crítico triado errado custa vidas, e o tempo de triagem consome horas de servidor por dia. _(ajustar com números do time)_

## Resumo da solução

1. **Portal do cidadão** (celular, via QR Code): 6 perguntas curtas, anônimo por padrão, com foto e áudio.
2. **Blindagem na entrada:** CPF, CNPJ, telefone, e-mail e placa são mascarados antes de qualquer envio à IA; o EXIF (GPS, modelo do aparelho) é removido das fotos; o relato vai isolado em tags contra *prompt injection*.
3. **Selo de integridade:** cada denúncia recebe SHA-256 encadeado ao registro anterior + assinatura HMAC-SHA256 com o segredo da prefeitura. O cidadão recebe um código de 12 dígitos para conferir; o painel recalcula o selo em tempo real.
4. **Triagem multiagente:** agente especialista da secretaria escolhida → roteador semântico (se não for dele) → agente da secretaria de destino revisa e pode recusar.
5. **Humano no circuito:** casos CRÍTICOS, de baixa confiança, com conflito entre agentes ou material contraditório vão para "aguardando gestor".
6. **Agente Orquestrador do gestor:** consulta o banco com ferramentas, ranqueia as últimas 24h e propõe Planos de Ação (Problema, Causa, Risco, Frentes) que só valem depois de aprovados pelo gestor.

## Arquitetura / abordagem

```
Cidadão ──► Blindagem LGPD + EXIF + tags ──► Selo SHA-256 encadeado + HMAC ──► SQLite (ledger)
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
- **Stack:** Python 3.12, FastAPI, SQLite (WAL), Google Gemini (`gemini-3.5-flash-lite`, com reserva `gemini-3.1-flash-lite`) via `google-genai`, Pillow, ffmpeg, HTML/JS puro, Docker Swarm + Traefik.
- **Como a IA foi usada para construir:** o time usou um assistente de programação com IA para acelerar a escrita do código a partir do plano de ação do time; o time definiu a arquitetura, as regras de governança e os prompts dos agentes e revisou o resultado.

## O que veio pronto

- Bibliotecas: FastAPI, Uvicorn, python-multipart, google-genai, Pillow; ffmpeg no container.
- Modelo: Google Gemini via API.
- Infra da VPS (Docker Swarm + Traefik com certificado Cloudflare) já existia antes do evento.
- Plano de ação (PDF) e ideia foram preparados antes; **todo o código, prompts e dados de teste foram feitos no dia 28/11**.
- Dados: somente sintéticos (`scripts/massa_teste.py`).

## Como o jurado testa

Abra https://falaai.microtecon.com.br

**Fluxo 1, reroteamento (cidadão):**
1. Aba **Cidadão** → em "2. Qual secretaria" escolha **Saúde** (errado de propósito).
2. Em "3. O que está acontecendo" escreva:
   `Dois homens armados assaltaram o ônibus na Av. Brasil, passarela 10. Uma senhora levou coronhada. Meu CPF é 123.456.789-09.`
3. "6. Tem alguém em perigo agora?" → **Sim**. Clique em **Enviar** e aguarde ~15 s.
4. Confira: comprovante com **código de verificação** e **✔ Integridade Verificada**; o aviso **🔀 Reroteada** de Saúde para **Segurança e Violência**; o relato com `[CPF_PROTEGIDO]`; e a trilha com cada agente que decidiu.

**Fluxo 2, gestor:**
1. Aba **Gestor** → informe nome, cargo e tom e clique em **Salvar**.
2. Em **Decisões pendentes** aparece o caso CRÍTICO: confirme ou reencaminhe (a decisão entra na trilha).
3. Clique em **📊 Briefing das últimas 24h**. O orquestrador consulta a base (abra "🔧 ferramentas usadas") e propõe um plano, que aparece em **Planos de ação propostos** para você aprovar ou rejeitar.
4. Clique em **🔐 Auditar cadeia** para recalcular todos os selos.

## Rodar localmente

```bash
cp .env.example .env   # preencha GEMINI_API_KEY e PREFEITURA_HMAC_SECRET
docker compose up --build   # http://localhost:8000
python scripts/massa_teste.py http://localhost:8000
```

## Limitações e próximos passos

- SQLite e uma réplica atendem o piloto; em produção, Postgres e uma fila para a triagem.
- O painel do gestor não tem login no MVP; o próximo passo é autenticação por perfil de secretaria.
- A máscara de PII é por regex; nomes próprios não são mascarados (próximo passo: NER).
