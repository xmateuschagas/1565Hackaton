# Matriz de riscos técnicos

Prioridade considera probabilidade, impacto ao cidadão, integridade administrativa e custo de correção. “Real” indica evidência atual; “Opcional” indica melhoria condicionada a crescimento.

| Problema | Localização | Padrão recomendado | Impacto | Esforço | Prioridade | Tipo |
|---|---|---|---|---|---|---|
| Rotas administrativas e mídias sem autenticação | `app/main.py` | Policy/Dependency de autorização | Crítico | Médio | P0 | Real |
| Contato pessoal em texto claro | `db.py`, schema `denuncias` | Adapter de criptografia/serviço de segredo | Alto | Médio | P0 | Real |
| Nenhum teste automatizado | Repositório | Test Pyramid + fakes | Crítico | Alto | P0 | Real |
| Estado e evento podem divergir | `main.decidir`, `triagem.processar`, `db.py` | Unit of Work | Alto | Médio | P1 | Real |
| Chamada Gemini/FFmpeg bloqueia request | `triagem.py`, `main.nova_denuncia` | Job assíncrono/Pipeline | Alto | Alto | P1 | Real |
| Regras acopladas a Gemini/SQLite/filesystem | `triagem.py`, `orquestrador.py` | Ports and Adapters + DI | Alto | Médio | P1 | Real |
| Selo não cobre eventos/decisões e não tem âncora | `security_integrity.py` | Ledger de eventos/ancoragem | Alto | Alto | P1 | Real |
| Validação insuficiente de uploads | `_salvar`, `remover_exif`, `_parte_*` | EvidenceStore Adapter | Alto | Médio | P1 | Real |
| Exceções internas expostas | `main.chat`, `triagem.processar` | Error Mapper | Médio | Baixo | P1 | Real |
| Estados livres e decisões repetíveis | `status`, endpoints de decisão | State Machine leve | Médio | Baixo | P2 | Real |
| `db.py` mistura quatro agregados e schema | `app/db.py` | Repository | Médio | Médio | P2 | Real |
| `main.jsx` concentra UI e API | `frontend/src/main.jsx` | Componentes + API Adapter | Médio | Médio | P2 | Real |
| Auditoria duplicada | `main.py`, `orquestrador.py` | Facade/Service | Baixo | Baixo | P2 | Real |
| Healthcheck não testa readiness | `Dockerfile`, `/api/health` | Health probes separadas | Médio | Baixo | P2 | Real |
| Build usa `npm install` | `Dockerfile` | Build reprodutível (`npm ci`) | Baixo | Baixo | P2 | Real |
| SQLite limita escrita concorrente e réplicas | `app/db.py` | Repository + PostgreSQL | Alto em escala | Alto | P3 | Opcional |
| Catálogo de esferas fixo | `db.py`, `triagem.py` | Strategy/configuração | Médio | Médio | P3 | Opcional |
| Fonte externa em runtime | `styles.css` | Asset local | Baixo | Baixo | P3 | Real |

## Riscos de desempenho e escala

- Cada submissão pode realizar até três chamadas no receptor, mais roteador e revisor, cada uma com fallback/retry.
- Uploads são lidos integralmente em memória; o limite de 15 MB reduz, mas não elimina pressão concorrente.
- SQLite WAL atende uma instância/piloto, mas volume local e uma réplica impedem scale-out.
- `threading.Lock` protege a cadeia apenas dentro de um processo; múltiplos processos ou réplicas podem selecionar o mesmo hash anterior.
- Listagens não têm paginação e auditoria recalcula todos os registros/arquivos.

## Riscos de IA

- A confiança é autorrelatada pelo modelo, não calibrada por conjunto de avaliação.
- Não há evals versionados para prompts/modelos.
- Prompt injection é mitigado, mas não eliminado, especialmente por imagem e áudio.
- Troca de modelo pode alterar classificações sem gate de regressão.
- A política humana reduz impacto, mas depende da correta marcação de urgência/confiança.
