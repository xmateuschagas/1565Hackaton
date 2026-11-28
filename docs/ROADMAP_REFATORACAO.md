# Roadmap de refatoração

Todas as etapas são incrementais. Cada PR deve ser pequeno, reversível e preservar o JSON público existente.

## Etapa 0 — Diagnóstico e baseline

**Objetivo:** congelar comportamento observável antes de refatorar.

- Tarefas: versionar documentos; capturar OpenAPI; catalogar estados/transições; transformar quatro cenários sintéticos em fixtures; registrar tempos reais somente quando houver ambiente Gemini.
- Arquivos: `docs/`, `app/main.py`, `scripts/massa_teste.py` (somente leitura inicialmente).
- Dependências: chave de teste Gemini apenas para baseline end-to-end.
- Riscos: dados de execuções do modelo não determinísticos.
- Aceite: OpenAPI e exemplos versionados; riscos P0/P1 confirmados; zero métricas inventadas.
- Testes: compile, Compose, smoke GET; snapshot sanitizado do contrato.
- Rollback: remover apenas artefatos de baseline/documentação.

## Etapa 1 — Organização e qualidade

**Objetivo:** criar rede de segurança e corrigir riscos críticos sem redesenhar o sistema.

- Tarefas: pytest; testes de PII/EXIF/selo/governança; autenticação administrativa; autorização de mídia; error mapping; `npm ci`; decompor componentes React sem mudar UX.
- Arquivos: novos `tests/`; `main.py`; `security_integrity.py`; `Dockerfile`; `frontend/src/`.
- Dependências: decisão do provedor de identidade; segredo de criptografia separado.
- Riscos: bloquear acesso atual; migração do contato existente.
- Aceite: rotas administrativas retornam 401/403 sem credencial; contratos cidadãos preservados; testes das invariantes verdes.
- Testes: unitários, integração HTTP, matriz de permissão, upload malicioso.
- Rollback: feature flag para enforcement de autenticação durante implantação controlada; backup do DB antes de migrar contato.

## Etapa 2 — Design Patterns necessários

**Objetivo:** isolar persistência e serviços externos.

- Tarefas: extrair `IntegrityAuditService`; introduzir DTOs; portas LLM/mídia; Repository e Unit of Work; State Policy leve.
- Arquivos: novos `application/`, `ports/`, `adapters/`; wrappers compatíveis em `db.py`/`llm.py`.
- Dependências: testes da Etapa 1.
- Riscos: abstrações amplas e regressão transacional.
- Aceite: pipeline testável com fakes; estado+evento no mesmo commit; nenhuma mudança no OpenAPI.
- Testes: contract tests dos adapters; rollback transacional; estados; falhas Gemini/FFmpeg.
- Rollback: consumidores continuam podendo usar facades antigas enquanto migram.

## Etapa 3 — Fronteiras arquiteturais

**Objetivo:** consolidar monólito modular/hexagonal.

- Tarefas: extrair `TriagemService` em pipeline; composition root; separar rotas por contexto; remover imports de infra do domínio; avaliar job assíncrono com dados reais.
- Arquivos: `api/`, `application/triagem/`, `domain/`, `bootstrap.py`.
- Dependências: portas/adapters estáveis; baseline de latência.
- Riscos: refatoração grande; eventual mudança síncrona→assíncrona.
- Aceite: regra de dependência verificada; pipeline com testes por etapa; decisão ADR separada antes de 202/job.
- Testes: arquitetura de imports, integração do pipeline, regressão do contrato.
- Rollback: migrar uma rota/caso de uso por vez e manter adapter síncrono.

## Etapa 4 — Testes e validação

**Objetivo:** elevar confiança funcional, de segurança e de IA.

- Tarefas: testes E2E; concorrência do ledger; carga de upload; evals de prompts; calibração do limiar; restore de backup; SAST/dependency scan no CI.
- Arquivos: `tests/e2e/`, `evals/`, configuração CI.
- Dependências: ambiente isolado e dados sintéticos.
- Riscos: custo/variância de chamadas ao modelo.
- Aceite: suites determinísticas sem Gemini por padrão; evals online separados; limites aprovados pelo produto.
- Testes: unit, integration, E2E, security, load e evals.
- Rollback: gates inicialmente informativos; tornar bloqueantes após estabilização.

## Etapa 5 — Documentação

**Objetivo:** manter arquitetura e operação reproduzíveis.

- Tarefas: atualizar diagramas; ADRs de autenticação, persistência e jobs; runbooks; política de retenção/LGPD; guia de prompts/evals.
- Arquivos: `docs/`, `README.md`.
- Dependências: decisões efetivamente implementadas.
- Riscos: documentação divergir do código.
- Aceite: links validados no CI; ADRs com status; runbook testado.
- Testes: revisão técnica e exercício de recuperação.
- Rollback: ADRs não são apagados; tornam-se “Superseded” com nova decisão.

## Ordem recomendada de entregas

1. Testes de característica e invariantes.
2. Autenticação/autorização e proteção de contato/mídia.
3. Unit of Work para estado + evento.
4. Adapters de Gemini/mídia e pipeline testável.
5. Evals de IA.
6. Assincronia/PostgreSQL apenas com evidência operacional.
