# Arquitetura atual

## Visão de contêineres

```mermaid
flowchart LR
    C[Cidadão] --> R[React SPA]
    G[Gestor] --> R
    R -->|HTTP JSON/multipart| F[FastAPI]
    F --> M[main.py]
    M --> S[security_integrity.py]
    M --> T[triagem.py]
    M --> O[orquestrador.py]
    M --> D[db.py]
    T --> L[llm.py]
    O --> L
    L --> X[Google Gemini]
    T --> FF[FFmpeg / Pillow]
    D --> Q[(SQLite WAL)]
    S --> FS[(Arquivos locais)]
    T --> FS
```

## Fluxo de submissão

```mermaid
sequenceDiagram
    participant UI as React
    participant API as FastAPI
    participant SEC as Segurança
    participant DB as SQLite
    participant TRI as Triagem
    participant AI as Gemini
    UI->>API: POST /api/denuncias
    API->>SEC: mascarar PII / remover EXIF
    API->>DB: criar e selar denúncia
    API->>TRI: processar(id)
    TRI->>AI: agente receptor
    opt competência recusada
      TRI->>AI: roteador
      TRI->>AI: revisor de destino
    end
    TRI->>DB: atualizar resultado
    TRI->>DB: registrar eventos
    API-->>UI: contrato + auditoria
```

## Dependências

O grafo de imports não apresenta ciclo estático: `main` depende de `db`, `triagem` e `orquestrador`; estes dependem de `db`; `triagem` e `orquestrador` dependem de `llm`. `db` importa integridade dentro de funções, o que reduz ciclo de importação, mas mantém acoplamento bidirecional conceitual: integridade precisa do formato de `dict` criado pelo banco e banco chama integridade.

## Fronteiras atuais

- A API funciona como composition root e também como serviço de aplicação.
- O “domínio” existe como regras distribuídas em strings, condicionais e dicionários.
- Infraestrutura não está isolada: banco, LLM, mídia e filesystem são imports diretos.
- O frontend acessa `fetch` diretamente em componentes e não possui módulos por feature.

## Implantação

```mermaid
flowchart TB
    B[Build stage Node 22] -->|Vite assets| I[Imagem Python 3.12 + FFmpeg]
    I --> U[Uvicorn :8000]
    U --> V[/app/dados volume]
    TR[Traefik / TLS em Swarm] --> U
```
