# Diagnóstico arquitetural

## Escopo e baseline

Diagnóstico realizado em 28/11/2026 sobre a branch `frontend-react`, commit `9a6ad6a`. Nenhum código-fonte foi alterado nesta etapa. O repositório não possui `AGENTS.md`.

Verificações executadas:

| Verificação | Resultado |
|---|---|
| `docker compose config --quiet` | Sucesso |
| `python -m compileall -q /app/app` | Sucesso |
| `python -m unittest discover -s /app -v` | 0 testes encontrados |
| `npm audit --omit=dev` com Node 22 | 0 vulnerabilidades reportadas |
| Endpoints GET de saúde, esferas, perfil, planos, denúncias e auditoria | HTTP 200 |

`scripts/massa_teste.py` não é uma suíte: envia quatro casos reais ao endpoint, depende do Gemini e não possui assertions.

## Stack e estrutura

- Python 3.12, FastAPI, Uvicorn e Pydantic.
- SQLite com WAL, acesso direto via `sqlite3`.
- Google Gemini por `google-genai`, com modelo principal e reserva.
- Pillow para imagens e FFmpeg via subprocesso para áudio.
- React 18 e Vite 8; frontend compilado e servido pelo FastAPI.
- Docker Compose local; Docker Swarm e Traefik previstos para produção.

Responsabilidades atuais:

| Módulo | Responsabilidade observada |
|---|---|
| `app/main.py` | Rotas HTTP, validação superficial, upload, mapeamento de resposta e chamadas de casos de uso |
| `app/db.py` | Schema, conexões, SQL, serialização, protocolo, ledger, perfil e planos |
| `app/triagem.py` | Pipeline multimodal, prompts, conversão de áudio, governança e persistência |
| `app/orquestrador.py` | Ferramentas do gestor, prompts, function calling e criação de planos |
| `app/llm.py` | Cliente Gemini, retries e fallback de modelo |
| `app/security_integrity.py` | PII, EXIF, isolamento contra injection e selo criptográfico |
| `frontend/src/main.jsx` | Toda a UI, estado, acesso HTTP, gravação e fluxos cidadão/gestor |

## Arquitetura atual

Trata-se de um monólito pequeno orientado a módulos, mas sem fronteiras formais entre transporte, aplicação, domínio e infraestrutura. O desenho é adequado como MVP; o principal problema não é ser monolítico, e sim regras essenciais dependerem diretamente de SQLite, Gemini, filesystem e FastAPI.

## Fluxos e regras de negócio verificados

1. `POST /api/denuncias` valida a esfera, limita arquivos a 15 MB, mascara PII e remove EXIF.
2. `db.criar_denuncia` persiste a entrada, encadeia o hash anterior e gera protocolo.
3. `triagem.processar` consulta agente receptor, roteador e revisor conforme a competência.
4. Urgência crítica, confiança abaixo do limiar, conflito ou inconsistência exigem gestor.
5. O gestor confirma/reencaminha e aprova/rejeita planos.
6. O orquestrador consulta ferramentas internas e pode salvar apenas rascunhos de planos.

## Evidências positivas

- KISS/YAGNI: monólito e SQLite são proporcionais ao piloto.
- Fail-safe: falha da IA preserva a denúncia com status `erro`.
- Saída estruturada: schemas JSON restringem as respostas dos agentes.
- Privacidade antes da IA: texto e saídas do modelo passam por mascaramento.
- Human-in-the-loop: política explícita impede automação irrestrita.
- Auditoria: decisões são registradas em `eventos`.
- Integridade: entrada e arquivos são selados por SHA-256/HMAC encadeado.
- Ausência de dependências circulares estáticas entre módulos da aplicação.

## Problemas e code smells

### Críticos/reais

1. **Sem autenticação ou autorização.** Rotas de decisão, perfil, planos, chat, listagem e mídia são públicas. Isso permite leitura de casos e alteração administrativa.
2. **Contato em texto claro.** `denuncias.contato` armazena telefone/e-mail sem criptografia; o contato integra o selo, dificultando rotação/anonimização posterior.
3. **Ausência total de testes automatizados.** Regras de governança, PII, ledger, reroteamento e decisões podem regredir sem detecção.
4. **I/O lento no ciclo HTTP.** Triagem faz chamadas Gemini e FFmpeg antes de responder, podendo ocupar worker por até várias tentativas de 45 s.
5. **Integridade parcial.** O selo cobre a entrada, não cobre eventos, resultados da IA ou decisões. Remoção do último registro não é detectável sem âncora externa.

### Altos

6. **God modules.** `triagem.processar`, `db.py`, `main.py` e `frontend/src/main.jsx` acumulam responsabilidades.
7. **Acoplamento direto à infraestrutura.** Regras importam `db`, cliente Gemini, filesystem e subprocesso diretamente, impedindo testes isolados.
8. **Transações fragmentadas.** Atualização da denúncia e inserção do evento ocorrem em conexões separadas; falha intermediária deixa estado sem trilha correspondente.
9. **Upload baseado em extensão.** MIME real, dimensões e conteúdo não são validados de forma consistente; falha de Pillow conserva bytes originais.
10. **Erros internos expostos.** Mensagens de exceção da IA são persistidas e algumas retornadas via HTTP 502, potencialmente revelando detalhes do provedor.

### Médios/baixos

11. Estados são strings livres sem máquina de transição; uma decisão pode ser repetida ou aplicada fora do estado esperado.
12. SQL dinâmico para nomes de campos em `atualizar_denuncia`; hoje só recebe chaves internas, mas falta allowlist.
13. `_row` conhece colunas de diferentes agregados, misturando serialização de denúncia, evento e plano.
14. `historico: list[dict] = []` usa default mutável no DTO `Chat`; Pydantic mitiga cópia, mas `default_factory` expressa melhor a intenção.
15. Frontend não possui testes, roteamento formal, boundary de erro ou camada HTTP isolada.
16. Fonte do Google é dependência externa em runtime e pode degradar privacidade/desempenho; há fallback de fonte local.
17. `npm install`, em vez de `npm ci`, reduz reprodutibilidade do build.
18. O healthcheck confirma apenas resposta HTTP; não separa liveness de readiness nem testa DB configurado.

## SOLID e princípios

| Princípio | Avaliação | Evidência |
|---|---|---|
| SRP | Violado em pontos centrais | `processar` transcodifica, chama IA, decide e persiste; `main.jsx` concentra toda UI |
| OCP | Parcial | Nova secretaria exige alterar listas, prompts e regras em múltiplos locais |
| LSP | Não aplicável ainda | Não há hierarquias/subtipos relevantes |
| ISP | Ausente | Não há portas; consumidores dependem do módulo `db` inteiro |
| DIP | Violado | Casos de uso dependem de SQLite/Gemini concretos |
| DRY | Parcial | Auditoria é duplicada em `main.auditoria` e `orquestrador.auditar_integridade` |
| KISS | Respeitado | Stack e implantação simples para MVP |
| YAGNI | Respeitado | Sem microsserviços, broker ou ORM prematuros |
| SoC | Parcial | Módulos existem, mas transporte/aplicação/infra ainda se cruzam |
| Fail Fast | Parcial | Valida esfera/tamanho; chave Gemini só falha durante processamento |

## Conclusão

O projeto demonstra bem o produto e possui decisões pragmáticas corretas para um hackathon. Para piloto controlado, deve permanecer um monólito. A prioridade é criar uma rede de segurança de testes, fechar acesso administrativo, tornar operações atômicas e isolar Gemini/SQLite/arquivos atrás de portas pequenas. Microsserviços, CQRS completo e event sourcing não se justificam neste momento.
