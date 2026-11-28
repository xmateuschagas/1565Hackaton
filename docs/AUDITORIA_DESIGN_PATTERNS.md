# Auditoria de Design Patterns

Somente padrões que resolvem problemas observados foram recomendados.

## Repository + Unit of Work (P1)

1. **Problema:** regras dependem de funções SQLite globais; mutação e evento não são atômicos.
2. **Local:** `app/db.py`, `triagem.processar`, `main.decidir` e `main.decidir_plano`.
3. **Padrão:** Repository com Unit of Work simples sobre uma conexão.
4. **Justificativa:** isola persistência e garante commit conjunto do estado e da auditoria.
5. **Solução:** portas pequenas (`DenunciaRepository`, `EventoRepository`) e um contexto transacional.
6. **Benefícios:** testes em memória, atomicidade e migração futura para PostgreSQL.
7. **Riscos:** abstração excessiva se cada consulta virar uma classe; manter interfaces orientadas aos casos de uso.
8. **Complexidade:** média.
9. **Exemplo conceitual:**

```python
# antes
db.atualizar_denuncia(did, status="encaminhada")
db.log(did, "Política", "encaminhamento_automatico")

# depois
with uow:
    uow.denuncias.definir_status(did, Status.ENCAMINHADA)
    uow.eventos.adicionar(Evento.encaminhamento_automatico(did))
    uow.commit()
```

10. **Testes:** rollback ao falhar evento; commit conjunto; concorrência do hash anterior; consultas por protocolo/status.

## Service Layer + Pipeline (P1)

1. **Problema:** `triagem.processar` concentra preparação multimodal, três agentes, política e persistência.
2. **Local:** `app/triagem.py`.
3. **Padrão:** Application Service com Pipeline explícito.
4. **Justificativa:** as quatro etapas já existem conceitualmente, mas estão presas a uma função.
5. **Solução:** contexto de triagem percorrido por receptor, roteador, revisor e governança.
6. **Benefícios:** testes por etapa, telemetria e substituição controlada.
7. **Riscos:** não transformar cada linha em classe; etapas devem corresponder a fronteiras reais.
8. **Complexidade:** média.
9. **Exemplo:**

```python
# antes
def processar(did):
    rec = gerar_json(...)
    if not rec["pertence_a_minha_esfera"]: ...
    if urgencia == "CRÍTICO": ...

# depois
class TriagemService:
    def processar(self, denuncia_id):
        contexto = self.receptor.executar(denuncia_id)
        contexto = self.roteador.executar_se_necessario(contexto)
        contexto = self.revisor.executar_se_necessario(contexto)
        return self.governanca.concluir(contexto)
```

10. **Testes:** receptor aceita/recusa; “Não sei”; conflito; baixa confiança; inconsistência; falha de cada etapa.

## Adapter + Dependency Injection (P1)

1. **Problema:** Gemini, FFmpeg e filesystem são chamados diretamente.
2. **Local:** `app/llm.py`, `_parte_audio`, `_parte_imagem`, `_salvar`.
3. **Padrão:** Ports and Adapters com injeção manual no composition root.
4. **Justificativa:** são serviços externos e pontos naturais de falha.
5. **Solução:** portas `StructuredLLM`, `MediaNormalizer` e `EvidenceStore`; adapters Gemini/local.
6. **Benefícios:** testes determinísticos, troca de provedor e timeouts centralizados.
7. **Riscos:** interfaces genéricas demais escondem capacidades do modelo.
8. **Complexidade:** média.
9. **Exemplo:**

```python
# antes
rec = gerar_json(sistema, partes, SCHEMA_RECEPTOR)

# depois
class Receptor:
    def __init__(self, llm: StructuredLLM): self.llm = llm
    def analisar(self, comando):
        return self.llm.generate(ReceptorResult, comando)
```

10. **Testes:** fake LLM; timeout; fallback; JSON inválido; FFmpeg indisponível; arquivo ausente.

## Strategy (P2)

1. **Problema:** competências e prompts por esfera dependem de dicionário e condicionais.
2. **Local:** `COMPETENCIAS`, `_sistema_geral`, `_sistema_esfera`.
3. **Padrão:** Strategy configurável por esfera, somente quando uma quinta esfera ou regras municipais diferentes surgirem.
4. **Justificativa:** reduz alterações espalhadas; ainda não é P1 porque as regras atuais são simples.
5. **Solução:** catálogo de `PoliticaEsfera` com competência e prompt.
6. **Benefícios:** extensão sem editar o pipeline.
7. **Riscos:** classes vazias para quatro strings; preferir dados/configuração até haver comportamento divergente.
8. **Complexidade:** baixa/média.
9. **Exemplo:** `catalogo.obter(esfera).instrucoes(contexto)` em vez de acessar globais.
10. **Testes:** cada esfera resolve sua política; esfera desconhecida falha cedo; prompts mantêm regras comuns.

## State / State Machine leve (P2)

1. **Problema:** status são strings e transições não são validadas.
2. **Local:** `db.atualizar_denuncia`, `main.decidir`, `triagem.processar`.
3. **Padrão:** State na forma de enum + tabela de transições, não classes por estado.
4. **Justificativa:** evita confirmar caso já finalizado ou sair de estado terminal indevidamente.
5. **Solução:** `transicionar(atual, evento)` no domínio.
6. **Benefícios:** invariantes explícitas e erros 409 coerentes.
7. **Riscos:** migração de dados existentes; necessidade de definir reprocessamento.
8. **Complexidade:** baixa.
9. **Exemplo:** `StatusPolicy.aplicar(Status.AGUARDANDO_GESTOR, Evento.CONFIRMAR)`.
10. **Testes:** matriz completa de transições permitidas/proibidas e idempotência.

## DTO (P2)

1. **Problema:** dicionários cruzam banco, domínio, agentes e HTTP; chaves ausentes aparecem apenas em runtime.
2. **Local:** `_contrato`, `_resumo`, schemas dos agentes, `_row`.
3. **Padrão:** DTOs Pydantic nas fronteiras HTTP/LLM e dataclasses/entidades simples internamente.
4. **Justificativa:** contratos já existem implicitamente.
5. **Solução:** `DenunciaResponse`, `ReceptorResult`, `RoteamentoResult`.
6. **Benefícios:** validação, OpenAPI e refatoração segura.
7. **Riscos:** duplicação entre modelos de persistência e resposta; não usar um DTO universal.
8. **Complexidade:** baixa/média.
9. **Exemplo:** `return DenunciaResponse.model_validate(d)`.
10. **Testes:** serialização, campos privados ausentes, enums, compatibilidade do JSON público.

## Facade para auditoria (P3)

O cálculo da auditoria está duplicado na API e nas ferramentas do orquestrador. Um `IntegrityAuditService` serviria como Facade única. Complexidade baixa; testes devem verificar a mesma resposta em ambos os consumidores.

## Padrões avaliados e não recomendados agora

- **Factory Method/Abstract Factory/Builder/Prototype/Singleton:** não há construção complexa que os justifique. O cliente global do Gemini não deve ser formalizado como Singleton; DI de instância é mais testável.
- **Bridge, Composite, Decorator, Flyweight, Proxy, Visitor, Memento, Iterator, Template Method, Mediator:** nenhum problema concreto atual exige esses padrões.
- **Observer/Event-Driven completo:** eventos de auditoria são persistidos, mas não há consumidores assíncronos. Uma fila pode surgir por necessidade de latência, não por estilo.
- **Command:** endpoints já representam comandos simples; classes por comando seriam prematuras antes de um Service Layer.
- **Chain of Responsibility:** o pipeline tem ordem fixa e dependências entre resultados; Pipeline é uma descrição mais precisa.
- **Specification:** filtros atuais são poucos. Reavaliar quando combinações de busca crescerem.
- **CQRS:** leituras e escritas não têm escala/modelos suficientemente diferentes.
- **Event Sourcing:** a tabela `eventos` não é fonte de verdade e não deve virar uma sem demanda comprovada.
