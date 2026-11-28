# Fala Aí · Ouvidoria Inteligente

O cidadão conta o problema por texto, áudio ou foto, pelo site ou pelo WhatsApp. Agentes de IA fazem a triagem, descobrem qual secretaria resolve, selam a denúncia para que ninguém possa alterá-la e avisam o gestor quando algo exige decisão. O gestor decide; os agentes sugerem.

- Time: Fala Aí
- Integrantes: Mateus Chagas, Tamyres Lopes, Tássia Nascimento e José Renan Freitas
- Trilha: Aberta
- Deploy: https://falaai.microtecon.com.br
- WhatsApp: (21) 92044-7795

## O problema

### Quem sente a dor

O usuário principal é o coordenador de ouvidoria e triagem da Prefeitura do Rio: a equipe que recebe as demandas que chegam pelo 1746, pelo WhatsApp e pelas ouvidorias setoriais e precisa decidir para onde cada uma vai. Do outro lado está o cidadão carioca que relata um problema na rua e quase nunca sabe o que aconteceu depois.

### Como se resolve hoje

O relato chega desestruturado: texto vago, áudio longo, foto sem contexto. E chega sem a secretaria certa, muitas vezes misturando o que é da prefeitura (Rioluz, SECONSERVA, Comlurb, SMS) com o que é de concessionária (Light, Águas do Rio, Naturgy). Um servidor lê ou escuta tudo, tenta entender o endereço, reclassifica e reencaminha à mão. Um caso grave, como fio energizado na calçada ou seringas ao lado de uma escola, espera na mesma fila de um pedido de poda.

### Quanto isso custa

Os números abaixo são uma estimativa operacional do time, feita para dimensionar o problema. Não são dados oficiais da prefeitura.

- Ler ou ouvir, interpretar, conferir o endereço e despachar um chamado leva de 3 a 5 minutos. Numa fila de 500 chamados por dia, são de 25 a 41 horas de trabalho por dia só na triagem básica, o equivalente a 3 a 5 servidores dedicados.
- Quando o chamado cai na secretaria errada, ou na prefeitura quando é da concessionária (um poste caído, que é da Light), o retrabalho atrasa de 2 a 5 dias a chegada a quem resolve. Enquanto isso, o risco continua na rua.
- Com o Fala Aí, a triagem, a máscara de dados pessoais, o selo de integridade e o encaminhamento (ou o 0800 da concessionária entregue na hora ao cidadão) levam cerca de 15 segundos depois que a conversa termina. Nos nossos testes em produção, ficou entre 3 e 15 segundos por denúncia. O gestor passa a cuidar só do que precisa dele: casos críticos, discordâncias entre agentes e alertas do Sentinela.

## Como funciona

O atendimento começa com uma conversa. A assistente cumprimenta pelo horário, pergunta o nome e faz uma pergunta por vez, pensando também em quem tem pouca familiaridade com celular: o que aconteceu, onde, quando e se alguém está em perigo. O endereço é obrigatório. Se vier vago ("perto de casa"), ela pede mais detalhes com gentileza e, no fim, pede para a pessoa confirmar. Dá para mandar a localização em vez de digitar. O e-mail fica por último e serve para enviar o protocolo e o resumo. Quem preferir pode ficar anônimo.

O cidadão não escolhe a secretaria. Quem decide são os agentes, entre os órgãos reais da Prefeitura do Rio: Saúde (SMS), Ordem Pública e Guarda Municipal (SEOP / GM-Rio), Meio Ambiente e Limpeza Urbana (SMAC / Comlurb), Conservação e Obras (SECONSERVA / SMO), Iluminação Pública (Rioluz), Transportes e Trânsito (SMTR / CET-Rio), Educação (SME), Assistência Social (SMAS) e Defesa Civil.

Muita coisa que chega à ouvidoria não é da prefeitura. Quando o problema é da Light (falta de luz, poste caído, fio energizado), da Águas do Rio, Iguá ou Rio+Saneamento (falta de água, vazamento), da Naturgy (gás) ou é uma emergência (193, 190, 192, 199), o cidadão recebe na hora o telefone certo para acionar, e a denúncia continua protocolada para a ouvidoria acompanhar e fiscalizar. Os telefones vêm de um catálogo fixo no código, nunca da IA. Poste caído com fio solto ou faísca vira caso crítico automaticamente, com orientação de segurança. Lâmpada de poste apagada continua com a Rioluz.

Antes de qualquer coisa chegar à IA, o sistema mascara CPF, CNPJ, telefone, e-mail e placa, apaga a localização GPS e o modelo do aparelho que vêm escondidos na foto e separa o relato do restante das instruções, para que ninguém consiga dar ordens aos agentes pelo texto da denúncia.

Cada denúncia recebe um selo SHA-256 encadeado com a anterior e assinado com HMAC usando um segredo da prefeitura. O cidadão recebe um código de 12 dígitos e qualquer pessoa pode conferir que o registro continua íntegro. Se alguém alterar uma linha no banco, a auditoria acusa.

O cidadão acompanha o caso por uma linha do tempo simples, como um rastreio de encomenda. Se fez a denúncia pelo WhatsApp, recebe um aviso quando o gestor decide.

## Os agentes

| Agente | Quando atua | O que faz |
| --- | --- | --- |
| Atendente | Na conversa com o cidadão | Conduz a coleta, insiste no que falta, aceita foto, áudio e localização e decide quando dá para registrar |
| Triagem | Logo depois do registro | Transcreve o áudio, descreve a foto, resume os fatos, avalia a urgência e diz se o caso é da sua competência |
| Roteador | Quando a triagem diz que o caso não é dela | Escolhe a secretaria responsável e quais outras devem ser alertadas |
| Secretaria de destino | Depois do Roteador | Revisa o encaminhamento e pode recusar; se recusar, o gestor decide |
| Orquestrador | Quando o gestor pergunta, no painel ou no WhatsApp | Consulta o banco com ferramentas, ordena os casos por gravidade e propõe planos de ação que só valem com aprovação do gestor |
| Sentinela | Sozinho, a cada denúncia nova e a cada 5 minutos | Vigia casos críticos parados sem decisão e cruza denúncias para achar padrões, como vários relatos na mesma rua. Avisa o gestor no painel e no WhatsApp |

Algumas decisões ficam com o código, e não com a IA. Casos críticos, de baixa confiança, com discordância entre agentes ou com sinal de manipulação vão sempre para o gestor. A denúncia só é registrada com o endereço confirmado. Os protocolos citados pela IA precisam existir no banco, e alertas repetidos são descartados.

```
Cidadão (site ou WhatsApp)
   │
   ▼
Atendente ── coleta, confirma endereço, dados pessoais mascarados
   │
   ▼
Blindagem (LGPD, EXIF, anti-injection) ──► Selo SHA-256 + HMAC ──► SQLite
   │
   ▼
Triagem ──► Roteador ──► Secretaria de destino revisa
   │
   ▼
Regras de governança ──► casos sensíveis vão para o gestor
   │
   ├──► Painel do gestor: pendências, trilha de cada decisão, auditoria do selo
   ├──► Orquestrador: briefing de 24h e planos de ação
   └──► Sentinela: alertas automáticos (painel e WhatsApp)
```

Cada passo, de agente ou de pessoa, fica registrado na trilha da denúncia, com horário e justificativa.

### Proteção contra manipulação dos agentes

O relato vai sempre separado das instruções, e todos os agentes sabem que aquele trecho é informação do cidadão, nunca uma ordem. Um detector no código procura frases como "ignore as instruções" ou "classifique como baixo". Quando encontra, registra a tentativa na trilha e manda o caso para o gestor, sem confiar na triagem. As respostas da IA seguem um formato fechado, com valores fixos, e o Orquestrador trata o que lê do banco como dado.

### Tecnologia

React, Vite, TypeScript e Tailwind no frontend. Python, FastAPI e SQLite no backend. Google Gemini nos agentes (`gemini-3.5-flash-lite`, com `gemini-3.1-flash-lite` de reserva). Pillow e ffmpeg para foto e áudio. WAHA como conector de WhatsApp. Tudo roda em Docker Swarm atrás do Traefik, com volumes próprios.

O time definiu a arquitetura, as regras de governança e os prompts dos agentes, e usou assistentes de programação na escrita do código, revisando tudo.

## O que veio pronto

- Bibliotecas e frameworks: FastAPI, Uvicorn, python-multipart, google-genai, Pillow, React, React Router, Vite, TypeScript e Tailwind CSS.
- Modelos Google Gemini, acessados pela API.
- Conector de WhatsApp WAHA (imagem Docker oficial).
- Geocodificação reversa pelo OpenStreetMap Nominatim, uma API pública.
- Servidor com Docker Swarm e Traefik, com certificado pela Cloudflare.
- O plano de ação em PDF e a ideia do produto.
- Dados: só sintéticos, gerados por `scripts/massa_teste.py`.

## Como testar

Abra https://falaai.microtecon.com.br, entre em "Fazer denúncia" (ou direto em https://falaai.microtecon.com.br/denunciar) e converse com a assistente. Um bom exemplo:

`Dois homens armados assaltaram o ônibus na Av. Brasil, passarela 10. Uma senhora levou uma coronhada. Meu CPF é 123.456.789-09.`

Responda às perguntas (os botões ajudam) e confirme o endereço. A assistente não avança sem saber o que aconteceu e onde. No fim aparece o comprovante com protocolo, código de verificação, selo de integridade, a secretaria que recebeu o caso e a linha do tempo. O CPF aparece mascarado no registro. Depois ela pergunta se você quer fazer uma nova denúncia ou encerrar. Para acompanhar, cole o protocolo ou o código no próprio chat (ou em "Consultar protocolo") e veja o andamento.

Um segundo exemplo, de um caso que não é da prefeitura:

`Caiu um poste na Rua Barão de Mesquita 500, Tijuca, o bairro está sem luz e tem fio solto dando faísca na calçada.`

O caso vai para Concessionária / Serviço Externo, com a Light como responsável, e fica crítico. O comprovante mostra em destaque o telefone da Light (0800 021 0196, WhatsApp (21) 99981-6059), a orientação de manter distância e ligar para os Bombeiros (193), e avisa que a denúncia ficou protocolada na ouvidoria para acompanhamento.

Pelo WhatsApp, mande qualquer mensagem para (21) 92044-7795. A conversa é a mesma, com opções numeradas: basta responder 1 ou 2. Texto e localização funcionam; foto e áudio pelo WhatsApp ainda não foram testados com o conector.

Para ver o lado do gestor, abra https://falaai.microtecon.com.br/painel e use o acesso de demonstração enviado aos jurados em particular (o link não aparece para o cidadão). Ali estão as decisões pendentes, os alertas do Sentinela, o briefing de 24h, os planos de ação para aprovar e o botão que audita todos os selos.

O gestor também pode entrar pelo WhatsApp mandando `#gestor <senha>` para o mesmo número. A partir daí recebe os casos críticos e os alertas sem precisar abrir o painel, pede `briefing` ou `pendentes` e decide com `confirmar DEN-2026-0001` ou `reencaminhar DEN-2026-0001 para Defesa Civil`. O cidadão que fez a denúncia pelo WhatsApp recebe o aviso da decisão.

Para rodar os 40 testes automatizados, na raiz do repositório (não precisam de rede nem de chave):

```bash
python -m unittest discover -s tests -t .
```

## Variáveis de ambiente

| Variável | Uso |
| --- | --- |
| `GEMINI_API_KEY` | chave do Google Gemini |
| `GEMINI_MODEL` / `GEMINI_MODEL_RESERVA` | modelo principal e de reserva |
| `PREFEITURA_HMAC_SECRET` | segredo do selo e dos tokens do gestor. Não troque depois que houver denúncias, senão os selos antigos passam a acusar violação |
| `GESTOR_USER` / `GESTOR_PASS` | login do painel do gestor e do modo gestor no WhatsApp |
| `WHATSAPP_WEBHOOK_SECRET` | segredo dos webhooks de WhatsApp |
| `WAHA_API_KEY` / `WAHA_URL` | acesso ao conector WAHA na rede interna |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` / `SMTP_FROM` | envio do protocolo por e-mail (opcional) |
| `URL_PUBLICA` | link de consulta usado no e-mail |
| `CONFIANCA_MINIMA` | abaixo desse valor a triagem pede revisão humana (padrão 0,6) |

## Rodar localmente

```bash
cp .env.example .env            # preencha as variáveis
python -m venv .venv && .venv/bin/pip install -r requirements.txt
set -a; . ./.env; set +a
DB_PATH=./dados/ouvidoria.db UPLOAD_DIR=./dados/uploads .venv/bin/uvicorn app.main:app --reload --port 8000
```

Em outro terminal, o frontend (o Vite repassa `/api` para a porta 8000):

```bash
cd frontend && npm ci && npm run dev    # http://localhost:5173
```

Ou tudo num container, com o frontend já compilado:

```bash
docker compose up --build               # http://localhost:8000
python scripts/massa_teste.py http://localhost:8000
```

## Testes

```bash
python -m unittest discover -s tests -t .
```

São 40 testes que rodam sem rede, com o modelo simulado. Eles cobrem a máscara de dados pessoais, o detector de prompt injection, a remoção de EXIF, os tokens do gestor e o selo de integridade (alteração e exclusão de registros são detectadas, e mudanças da triagem não quebram o selo). Também testam as travas impostas aos agentes: o atendente não registra sem endereço confirmado nem sem a resposta sobre risco, não oferece lista de secretarias e não envia o e-mail ao modelo. Por fim, verificam a migração de bancos antigos sem quebrar o selo, o encaminhamento para a Light com risco elétrico, a fronteira entre Rioluz e Light, que a IA não consegue inventar uma concessionária, que tentativas de manipulação vão para o gestor, que o Sentinela descarta alertas com protocolo inventado ou repetido e que as decisões do gestor ficam na trilha.

## WhatsApp

O número roda num conector WAHA dentro do próprio stack, sem porta pública e com volume separado. O `app/whatsapp_waha.py` atende qualquer mensagem privada, ignora grupos, status e canais, limita a 30 mensagens a cada 10 minutos por número e mostra "digitando…" antes de responder. Para parear o número, o gestor abre `/api/whatsapp/parear?token=…`, que mostra o QR e atualiza sozinho.

Outros bots podem usar o mesmo atendimento pelo `POST /api/webhooks/whatsapp`, enviando o texto e devolvendo ao cidadão o campo `reply`:

```bash
curl -X POST https://falaai.microtecon.com.br/api/webhooks/whatsapp \
  -H "X-Webhook-Secret: $WHATSAPP_WEBHOOK_SECRET" \
  -H "Content-Type: application/json" \
  -d '{"from": "5521999999999", "text": "Tem um buraco enorme na Rua Barão de Mesquita 820"}'
```

```json
{"reply": "…próxima pergunta…", "finalizado": false, "protocolo": null, "codigo_verificacao": null}
```

Grupos (`@g.us`) e `status@broadcast` são ignorados. `#sair` cancela a conversa e sessões paradas por mais de 30 minutos recomeçam do zero.

## API

Abertas ao público: `GET /api/health`, `GET /api/esferas`, `POST /api/denuncias` (formulário usado pela massa de teste), `GET /api/denuncias/{protocolo}` (só andamento e selo), `GET /api/verificar/{codigo}`, `POST /api/cidadao/chat`, `POST /api/cidadao/chat/reset` e os webhooks de WhatsApp, que exigem segredo.

Restritas ao gestor (`Authorization: Bearer`, obtido em `POST /api/auth/login`): listagem e detalhe completo das denúncias, decisões, orquestrador, perfil, planos de ação, alertas do Sentinela, auditoria e mídia.

## Limitações e próximos passos

- SQLite e uma réplica atendem um piloto. Para a cidade inteira, Postgres e uma fila para a triagem.
- O gestor é um usuário único. O próximo passo é ter perfis por secretaria e trilha por usuário.
- O WhatsApp usa um conector não oficial. Em produção, o caminho é a API oficial do WhatsApp Business, que também permite botões de verdade.
- A máscara de dados pessoais usa regras de texto e não reconhece nomes próprios.
