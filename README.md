# Fala Aí · Ouvidoria Inteligente

## Demonstração · 54 segundos

Veja um caso crítico sair do chat do cidadão, gerar um protocolo e aparecer na fila do gestor.

[![Prévia animada da demonstração. Chat do cidadão, protocolo de um caso crítico e painel do gestor.](apresentacao/fala-ai-previa.gif)](apresentacao/fala-ai-demo.mp4)

[**Abrir vídeo completo (MP4)**](apresentacao/fala-ai-demo.mp4)

> **O cidadão não precisa saber qual secretaria resolve — nem se o problema é da Prefeitura ou da Light — e a prefeitura consegue provar criptograficamente que nenhuma denúncia foi alterada.**

O **Fala Aí** é uma ouvidoria municipal multiagente para o Rio de Janeiro. O cidadão relata o problema por texto, áudio, foto ou localização pelo site ou pelo WhatsApp. Seis agentes de IA fazem a triagem, encaminham para o órgão correto (ou entregam na hora o 0800 da concessionária), protegem dados pessoais (LGPD), selam o registro com SHA-256 + HMAC e acionam o gestor apenas quando há risco ou decisão humana necessária. **Os agentes sugerem; o gestor decide.**

- **Time:** Fala Aí
- **Integrantes:** Mateus Chagas, Tamyres Lopes, Tássia Nascimento e José Renan Freitas
- **Trilha:** Aberta
- **Produto no ar:** https://falaai.microtecon.com.br
  - Chat do cidadão: https://falaai.microtecon.com.br/denunciar
  - Painel do gestor: https://falaai.microtecon.com.br/painel
- **WhatsApp de demonstração:** (21) 92044-7795 · [Abrir conversa](https://wa.me/5521920447795)

### Acesso de demonstração para o júri (Painel do Gestor)

- **URL:** https://falaai.microtecon.com.br/painel *(ou clique em "Login" no topo da página inicial)*
- **Usuário e senha:** enviados aos jurados pelo canal privado da organização, como pede o regulamento.
- **Modo gestor no WhatsApp:** envie `#gestor <senha>` para `(21) 92044-7795`, usando a mesma senha do painel.

---

## O problema

### Quem sente a dor
O usuário principal é o **coordenador de ouvidoria e triagem da Prefeitura do Rio**, responsável por receber demandas do 1746, WhatsApp e ouvidorias setoriais e distribuí-las aos órgãos certos. Na outra ponta está o **cidadão carioca** (inclusive idosos e pessoas com pouca familiaridade digital), que relata um problema na rua sem saber de quem é a competência e raramente descobre o que aconteceu com o pedido.

### Como se resolve hoje
O relato chega desestruturado: texto vago, áudio longo, foto sem contexto — e frequentemente cai no órgão errado, misturando atribuições da Prefeitura (Rioluz, SECONSERVA, Comlurb, SMS) com concessionárias externas (Light, Águas do Rio, Naturgy). Um servidor lê ou escuta manualmente, valida o endereço, reclassifica e reencaminha. Casos graves (como fio energizado na calçada ou lixo hospitalar perto de escola) aguardam na mesma fila de uma solicitação comum, sem garantia técnica de que o relato original permaneceu íntegro.

### Quanto isso custa
*(Estimativa operacional do time para dimensionar o problema; não são dados oficiais da prefeitura.)*

- **Tempo de triagem manual:** de **3 a 5 minutos por chamado** para ler/ouvir, checar endereço e despachar. Em uma fila de **500 chamados/dia**, isso consome **25 a 41 horas de trabalho humano por dia** (3 a 5 servidores dedicados só à triagem básica).
- **Custo do erro de roteamento:** quando um chamado vai para a secretaria errada — ou entra na prefeitura sendo da Light — o retrabalho gera **2 a 5 dias de atraso** até chegar a quem resolve, mantendo o risco na rua.
- **Ganho com o Fala Aí:** a triagem completa (transcrição, análise de foto, máscara LGPD, selo SHA-256 e encaminhamento ou entrega imediata do 0800 da concessionária) cai para **3 a 15 segundos** nos testes em produção. O gestor foca apenas no que exige decisão humana: casos críticos, conflitos entre agentes e alertas de padrão do Sentinela.

---

## Como funciona (Resumo da solução)

1. **Coleta acolhedora e inclusiva (Site e WhatsApp):** a assistente cumprimenta pelo horário, faz uma pergunta por vez em linguagem simples e não avança sem o relato e o **endereço confirmado** (aceita envio de localização). O cidadão pode se identificar por e-mail para receber o resumo ou permanecer anônimo. Colando o protocolo ou código no próprio chat, vê o andamento na hora.
2. **Órgãos reais do Rio + Concessionárias:** o cidadão nunca precisa escolher a secretaria. Os agentes roteiam entre os órgãos reais do Rio — **SMS, SEOP / GM-Rio, SMAC / Comlurb, SECONSERVA / SMO, Rioluz, SMTR / CET-Rio, SME, SMAS e Defesa Civil** — e separam claramente o que é externo (**Light, Águas do Rio, Iguá, Rio+Saneamento, Naturgy, 193, 190, 192 e 199**). Telefones vêm de um catálogo determinístico no código (a IA nunca inventa número). Poste caído ou fio energizado vira caso **CRÍTICO** com alerta de segurança imediato, mantendo o protocolo aberto na ouvidoria para fiscalização.
3. **Blindagem LGPD + Cadeia de Custódia:** antes de chegar à IA, o código mascara CPF, CNPJ, telefone, e-mail e placa, remove metadados EXIF/GPS das fotos e isola o relato em tags anti-injection. Cada denúncia recebe um **selo SHA-256 encadeado com o registro anterior e assinado com HMAC**, gerando um código de 12 dígitos que qualquer pessoa pode auditar.
4. **Painel do Gestor + Operação via WhatsApp:** painel com faixa clicável de classificação de risco (`CRÍTICO`, `ALTO`, `MÉDIO`, `BAIXO`), agrupamento por secretaria ordenado por gravidade, fila de decisões pendentes, alertas do Sentinela, chat com o Orquestrador, aprovação de planos de ação e auditoria de toda a cadeia criptográfica.

---

## Arquitetura e Fluxo Agêntico

O sistema combina **6 agentes com papéis distintos** e **travas determinísticas em código**:

| Agente | Quando atua | O que faz |
| --- | --- | --- |
| **Atendente** | Conversa com o cidadão (Web/WhatsApp) | Conduz a coleta passo a passo, aceita foto, áudio e GPS, confirma o endereço e consulta protocolos |
| **Triagem** | Imediatamente após o registro | Transcreve áudio, descreve foto, resume os fatos, avalia urgência e competência |
| **Roteador Semântico** | Quando o caso precisa de classificação | Define o órgão primário, órgãos que devem ser alertados e eventual concessionária externa |
| **Secretaria de Destino (Revisor)** | Depois do Roteador | Audita o encaminhamento do Roteador, revisa a urgência e pode **recusar** o caso (acionando o gestor) |
| **Orquestrador** | Sob demanda do gestor (Painel/WhatsApp) | Usa 7 ferramentas reais no banco (`consultar_denuncias`, `detalhar_denuncia`, `estatisticas`, `listar_alertas_sentinela`, `auditar_integridade`, `salvar_perfil_gestor`, `propor_plano_acao`) para gerar briefings e rascunhos de planos |
| **Sentinela** | Autônomo (a cada denúncia e a cada 5 min) | Vigia SLA de casos críticos sem decisão e cruza denúncias das últimas 24h para detectar padrões e riscos entre secretarias |

```
Cidadão (Site / WhatsApp)
   │
   ▼
Agente Atendente ── coleta guiada, trava de endereço confirmado, consulta de protocolo
   │
   ▼
Blindagem (LGPD + EXIF + Anti-Injection) ──► Selo SHA-256 encadeado + HMAC ──► SQLite (WAL)
   │
   ▼
Agente Triagem ──► Roteador Semântico ──► Agente Secretaria de Destino (pode recusar)
   │
   ▼
Governança Determinística (código) ──► casos críticos, baixa confiança, conflito ou injection vão ao Gestor
   │
   ├──► Painel do Gestor (/painel): filtros de risco, grupos por secretaria, trilha e auditoria SHA-256
   ├──► Agente Orquestrador: briefing 24h com ferramentas + planos de ação (rascunho até aprovação humana)
   └──► Agente Sentinela: alertas proativos no Painel e no WhatsApp do Gestor
```

### Onde entra a decisão humana (Human-in-the-Loop)
- **Casos sensíveis não passam no automático:** urgência `CRÍTICO`, confiança abaixo de `0.6`, recusa do agente revisor, inconsistência entre texto/áudio/foto ou tentativa de prompt injection caem obrigatoriamente em `aguardando_gestor`.
- **Planos de ação nunca executam sozinhos:** o Orquestrador cria rascunhos; somente o gestor aprova ou rejeita (com registro na trilha e notificação automática ao cidadão no WhatsApp).
- **Defesa em camadas contra prompt injection:** relato isolado em `<relato_cidadao>`, detector determinístico no código que registra a tentativa e força revisão humana, respostas da IA em JSON Schema fechado e verificação de existência de todos os protocolos citados.

### Uso de IA na construção
O time definiu a arquitetura multiagente, as regras de governança, o modelo de dados, os prompts e a identidade visual editorial, utilizando assistentes de código para acelerar a implementação e a escrita dos 41 testes automatizados, com revisão e validação em produção.

---

## Como testar (Passo a passo para o júri)

### 1. Teste do cidadão — Roteamento + LGPD + Selo
1. Acesse https://falaai.microtecon.com.br e clique em **Registrar relato** (ou vá direto em https://falaai.microtecon.com.br/denunciar).
2. Envie a mensagem:
   > `Dois homens armados assaltaram o ônibus na Av. Brasil, passarela 10. Uma senhora levou uma coronhada. Meu CPF é 123.456.789-09.`
3. Responda às perguntas guiadas (use os botões rápidos) e confirme o endereço.
4. **Confira o resultado:** comprovante com protocolo, código de 12 dígitos, selo `Integridade Verificada` e linha do tempo. Cole o protocolo no chat ou clique em **Consultar protocolo** para ver o acompanhamento. No painel do gestor, o relato dessa denúncia aparece com o CPF mascarado como `[CPF_PROTEGIDO]`.

### 2. Teste de Concessionária — Queda de poste / Light
1. Inicie uma nova denúncia e envie:
   > `Caiu um poste na Rua Barão de Mesquita 500, Tijuca, o bairro está sem luz e tem fio solto dando faísca na calçada.`
2. **Confira o resultado:** o sistema classifica como **CRÍTICO**, direciona para **Concessionária / Serviço Externo (Light)**, destaca o telefone `0800 021 0196` / WhatsApp `(21) 99981-6059` + alerta de segurança com Bombeiros (`193`) e Defesa Civil (`199`), mantendo o protocolo registrado para fiscalização.

### 3. Teste pelo WhatsApp
- Mande qualquer mensagem para **(21) 92044-7795** (https://wa.me/5521920447795). O fluxo é o mesmo, com opções numeradas (`1`, `2`...). Texto foi validado ponta a ponta; localização, foto e áudio pelo WhatsApp estão implementados, mas ainda não foram testados com o conector.

### 4. Teste do Gestor — Painel, Sentinela, Orquestrador e Auditoria
1. Acesse https://falaai.microtecon.com.br/painel e entre com o usuário e a senha enviados pelo canal privado.
2. **Confira no painel:**
   - Clique nos cards de risco no topo (`CRÍTICO`, `ALTO`, `MÉDIO`, `BAIXO`) e veja as denúncias agrupadas por secretaria.
   - Abra qualquer card para inspecionar a **trilha completa de decisões dos agentes**.
   - Clique em **🔐 Auditar cadeia** para recalcular ao vivo o SHA-256 e HMAC de todos os registros.
   - Na aba **Decisões pendentes**, confirme ou reencaminhe um caso (se veio do WhatsApp, o cidadão recebe o aviso na hora).
   - Na aba **Agente Sentinela**, veja alertas de SLA e padrões entre casos (ou clique em **Rodar ronda agora**).
   - Na aba **Orquestrador e planos**, clique em **📊 Briefing 24h**, abra o detalhe das ferramentas chamadas e aprove ou rejeite o plano proposto.
3. *(Opcional no WhatsApp)* Envie `#gestor <senha>` para `(21) 92044-7795` e teste os comandos `briefing`, `pendentes` ou `confirmar DEN-2026-0001`.

---

## Engenharia, Testes e Infraestrutura

- **Stack:** React 18, Vite, TypeScript e Tailwind CSS (identidade visual editorial própria em tema claro de alta legibilidade); Python 3.12, FastAPI e SQLite (modo WAL); Google Gemini (`gemini-3.5-flash-lite` com fallback para `gemini-3.1-flash-lite` e timeout); Pillow e ffmpeg para mídia; WAHA (WhatsApp auto-hospedado em rede interna).
- **Deploy:** Docker multi-stage rodando em Docker Swarm atrás do Traefik com HTTPS (Cloudflare) e volumes dedicados (`falaai_dados` e `falaai_waha`).
- **41 testes automatizados (sem rede e sem chave de API):**
  ```bash
  python -m unittest discover -s tests -t .
  ```
  Cobrem máscara LGPD, remoção de EXIF, detector de prompt injection, tokens HMAC, integridade da cadeia SHA-256 (detecta adulteração e exclusão de registros), migração de banco sem quebrar selos, travas do Atendente, fronteira Rioluz vs. Light, catálogo fechado de concessionárias e filtros do Sentinela.

## O que veio pronto

- Frameworks e bibliotecas open-source: FastAPI, Uvicorn, python-multipart, google-genai, Pillow, React, React Router, Vite, TypeScript e Tailwind CSS.
- Modelos Google Gemini via API e conector WhatsApp WAHA (imagem Docker oficial).
- Geocodificação reversa via API pública OpenStreetMap Nominatim.
- Servidor Linux com Docker Swarm, Traefik e certificado Cloudflare.
- Conceito inicial do produto; toda a lógica, agentes, interface, testes e deploy foram construídos durante o evento.
- Dados: 100% sintéticos (gerados por `scripts/massa_teste.py`).

## Rodar localmente

```bash
cp .env.example .env            # preencha GEMINI_API_KEY e demais variáveis
docker compose up --build       # sobe API + frontend compilado em http://localhost:8000
python scripts/massa_teste.py http://localhost:8000
```

## Próximos passos para escala municipal

- Migração do SQLite para PostgreSQL + fila assíncrona para a triagem em alta volumetria.
- Perfis de acesso segregados por secretaria (SMS, SEOP, Rioluz, Comlurb etc.) com trilha por servidor.
- Integração com a API oficial do WhatsApp Business (botões nativos e mídia completa) e com o barramento do 1746.
- NER dedicado na máscara LGPD para anonimização automática de nomes próprios.
