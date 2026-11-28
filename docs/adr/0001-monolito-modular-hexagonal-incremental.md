# ADR 0001 — Evoluir para monólito modular com Ports and Adapters

- Status: Proposto
- Data: 2026-11-28

## Contexto

O MVP é um monólito FastAPI/SQLite pequeno e funcional. Regras de triagem e governança dependem diretamente de Gemini, SQLite, FFmpeg e filesystem. Não há evidência de escala ou organização que justifique microsserviços.

## Decisão

Manter uma unidade de implantação e evoluir incrementalmente para:

- domínio com regras puras;
- application services por caso de uso;
- portas pequenas para persistência, LLM, mídia, identidade e jobs;
- adapters concretos;
- injeção manual em um composition root;
- Repository + Unit of Work para atomicidade.

## Consequências positivas

- Testes determinísticos sem Gemini/FFmpeg/DB real.
- Migração gradual de SQLite para PostgreSQL, se necessária.
- Menor acoplamento sem custo operacional de sistemas distribuídos.
- Regras de governança tornam-se explícitas e reutilizáveis.

## Consequências negativas

- Mais arquivos e mapeamentos.
- Período temporário com facades antigas e novas.
- Exige disciplina para não criar interfaces especulativas.

## Alternativas rejeitadas

- **Manter tudo como está:** impede testes isolados e mantém risco transacional.
- **Microsserviços:** complexidade de rede, observação e consistência sem necessidade comprovada.
- **Reescrita total:** alto risco de regressão e viola a estratégia incremental.
- **Framework de DI/ORM obrigatório:** dependências não necessárias para resolver o problema atual.

## Critérios de adoção

- Nenhuma mudança de contrato HTTP sem ADR próprio.
- Toda porta nasce de pelo menos um consumidor e um adapter/fake real.
- Extrações só ocorrem após testes de caracterização.
- Microsserviços permanecem fora do escopo até existirem métricas e limites organizacionais concretos.
