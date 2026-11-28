# Arquitetura proposta

## Direção

Evoluir para um **monólito modular com Ports and Adapters**, incrementalmente. Não propor microsserviços. O mesmo processo FastAPI pode conter as fronteiras abaixo; somente a triagem deve ganhar execução assíncrona quando latência/volume justificarem.

```mermaid
flowchart LR
    UI[React por features] --> HTTP[Adapters HTTP / FastAPI]
    HTTP --> APP[Application Services]
    APP --> DOM[Domínio]
    DOM --> PORTS[Ports]
    PORTS --> REPO[SQLite/Postgres Repositories]
    PORTS --> GEM[Gemini Adapter]
    PORTS --> MED[Media/File Adapter]
    PORTS --> AUTH[Identity Adapter]
    APP --> UOW[Unit of Work]
    APP --> JOB[Triagem Job Port]
    JOB --> WORKER[Worker opcional]
```

## Módulos recomendados

```text
app/
  api/                 # rotas, request/response DTOs, error mapping
  application/         # casos de uso e orquestração
    denuncias/
    triagem/
    gestor/
    integridade/
  domain/              # entidades, enums, invariantes, políticas puras
  ports/               # protocolos pequenos para repo, LLM, mídia e jobs
  adapters/
    persistence/sqlite/
    llm/gemini/
    media/local/
  bootstrap.py         # composition root / DI manual
frontend/src/
  api/
  features/cidadao/
  features/gestor/
  components/
```

Essa é uma direção, não uma reestruturação “big bang”. Cada extração deve preservar imports de compatibilidade até o consumidor migrar.

## Fluxo futuro de triagem

```mermaid
sequenceDiagram
    participant UI
    participant API
    participant APP as DenunciaService
    participant UOW
    participant JOB as Job Port
    participant TRI as TriagemService
    UI->>API: criar denúncia
    API->>APP: CriarDenunciaCommand
    APP->>UOW: persistir entrada + evento + selo
    APP->>JOB: agendar triagem
    API-->>UI: 202 + protocolo/processando
    JOB->>TRI: executar pipeline
    TRI->>UOW: resultado + eventos atômicos
    UI->>API: consultar protocolo
    API-->>UI: estado atualizado
```

O contrato assíncrono (202) seria uma mudança pública e **não deve ser implementado sem versionamento/decisão explícita**. Primeiro isolar o Service Layer mantendo resposta síncrona.

## Regras de dependência

1. Domínio não importa FastAPI, SQLite, Google SDK, Pillow ou filesystem.
2. Application importa domínio e portas, nunca adapters concretos.
3. Adapters implementam portas e convertem dados externos.
4. API converte DTOs e erros; não decide governança.
5. O composition root instancia implementações concretas.

## Decisões evitadas

- Sem microsserviços: volume e equipes independentes não foram demonstrados.
- Sem event sourcing: eventos atuais são auditoria, não fonte de estado.
- Sem CQRS formal: consultas simples não justificam dois modelos.
- Sem framework de DI: injeção manual é suficiente.
- Sem ORM obrigatório: Repository pode continuar com SQL explícito.

## Requisitos transversais

- Autenticação OIDC/sessão e autorização por papel/esfera.
- Criptografia de contato com chave separada e auditável.
- IDs opacos/autorizados para mídia, sem confiar apenas no protocolo.
- Idempotência em comandos administrativos.
- Logs estruturados com correlation ID e sem PII.
- Evals de IA com casos versionados e gate para troca de prompt/modelo.
- PostgreSQL/fila apenas mediante métricas de concorrência e latência.
