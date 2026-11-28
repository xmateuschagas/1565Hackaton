import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import AlertasSentinela from "../components/AlertasSentinela";
import DetalheDenuncia from "../components/DetalheDenuncia";
import Modal from "../components/Modal";
import { BadgeStatus, BadgeUrgencia, SeloIntegridade } from "../components/Selos";
import { api, auth, postJson } from "../services/api";
import { hora, md } from "../services/formato";
import type { AlertaSentinela, Auditoria, Denuncia, Ferramenta, PerfilGestor, PlanoAcao, RespostaOrquestrador } from "../types/ouvidoria";

const ESFERAS = [
  "Saúde (SMS)",
  "Ordem Pública e Guarda Municipal (SEOP / GM-Rio)",
  "Meio Ambiente e Limpeza Urbana (SMAC / Comlurb)",
  "Conservação e Obras (SECONSERVA / SMO)",
  "Iluminação Pública (Rioluz)",
  "Transportes e Trânsito (SMTR / CET-Rio)",
  "Educação (SME)",
  "Assistência Social (SMAS)",
  "Defesa Civil",
  "Concessionária / Serviço Externo",
];
// denúncias antigas foram gravadas com estes nomes; o painel agrupa pelo equivalente atual
const LEGADO: Record<string, string> = {
  "Saúde": "Saúde (SMS)",
  "Segurança e Violência": "Ordem Pública e Guarda Municipal (SEOP / GM-Rio)",
  "Meio Ambiente": "Meio Ambiente e Limpeza Urbana (SMAC / Comlurb)",
  "Obras e Infraestrutura": "Conservação e Obras (SECONSERVA / SMO)",
};
const esferaAtual = (e?: string | null) => (e ? LEGADO[e] ?? e : "Sem secretaria definida");

const RISCOS = ["CRÍTICO", "ALTO", "MÉDIO", "BAIXO"] as const;
type Risco = (typeof RISCOS)[number];
const PESO: Record<string, number> = { "CRÍTICO": 0, "ALTO": 1, "MÉDIO": 2, "BAIXO": 3 };
const COR_RISCO: Record<Risco, string> = {
  "CRÍTICO": "border-urgencia text-urgencia bg-urgencia-fundo",
  "ALTO": "border-terracota text-terracota bg-[#F6E3DC]",
  "MÉDIO": "border-alerta text-alerta bg-alerta-fundo",
  "BAIXO": "border-integridade text-integridade bg-integridade-fundo",
};

type Aba = "secretarias" | "pendentes" | "sentinela" | "orquestrador";
interface MsgOrq { autor: "user" | "model"; texto: string; ferramentas?: Ferramenta[]; erro?: boolean }

const btn = "inline-flex items-center gap-1.5 rounded-controle px-3 py-2 text-sm font-semibold transition disabled:opacity-50";
const btnPrimario = `${btn} bg-institucional text-superficie hover:bg-navy-800`;
const btnSecundario = `${btn} border border-filete bg-superficie text-institucional hover:border-borda`;

function minutosDesde(iso?: string | null) {
  if (!iso) return 0;
  return Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
}
function espera(iso?: string | null) {
  const m = minutosDesde(iso);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  return h < 24 ? `${h} h ${m % 60} min` : `${Math.floor(h / 24)} d`;
}
function titulo(d: Denuncia) {
  const base = (d.sintese_fatos || d.localizacao_identificada || d.onde || d.protocolo).trim();
  const primeira = base.split(/(?<=[.!?])\s/)[0];
  return primeira.length > 110 ? primeira.slice(0, 107) + "…" : primeira;
}
const porGravidade = (a: Denuncia, b: Denuncia) =>
  (PESO[a.nivel_urgencia ?? ""] ?? 9) - (PESO[b.nivel_urgencia ?? ""] ?? 9) ||
  (a.criado_em ?? "").localeCompare(b.criado_em ?? "");

function CartaoDenuncia({ d, onAbrir }: { d: Denuncia; onAbrir: (p: string) => void }) {
  return (
    <button onClick={() => onAbrir(d.protocolo)}
      className="group flex h-full w-full flex-col gap-2 rounded-controle border border-filete bg-superficie p-4 text-left transition hover:border-institucional hover:shadow-sm">
      <div className="flex flex-wrap items-center gap-1.5">
        <BadgeUrgencia u={d.nivel_urgencia} />
        <BadgeStatus s={d.status} />
        <SeloIntegridade i={d.integridade} />
        {d.encaminhamento_externo && <span className="rounded-controle bg-alerta-fundo px-2 py-0.5 text-xs font-semibold text-alerta">☎ {d.encaminhamento_externo}</span>}
      </div>
      <h4 className="font-editorial text-lg font-semibold leading-snug text-institucional group-hover:underline">{titulo(d)}</h4>
      <p className="text-sm text-secundario">{d.localizacao_identificada || d.onde || "Local não informado"}</p>
      <div className="mt-auto flex items-center justify-between gap-2 pt-1 text-xs text-secundario">
        <span className="font-protocolo font-semibold text-institucional">{d.protocolo}</span>
        <span>{hora(d.criado_em)} {d.tem_foto && "· 📷"} {d.tem_audio && "· 🎙"} {d.houve_reroteamento && "· 🔀"}</span>
      </div>
    </button>
  );
}

export default function PainelGestor() {
  const nav = useNavigate();
  const [aba, setAba] = useState<Aba>("secretarias");
  const [risco, setRisco] = useState<Risco | null>(null);
  const [secretaria, setSecretaria] = useState<string | null>(null);
  const [busca, setBusca] = useState("");
  const [pendentes, setPendentes] = useState<Denuncia[]>([]);
  const [lista, setLista] = useState<Denuncia[]>([]);
  const [planos, setPlanos] = useState<PlanoAcao[]>([]);
  const [alertasNovos, setAlertasNovos] = useState(0);
  const [perfil, setPerfil] = useState<PerfilGestor>({ nome: null, cargo: null, tom: "executivo" });
  const [auditoria, setAuditoria] = useState<Auditoria | null>(null);
  const [auditando, setAuditando] = useState(false);
  const [detalhe, setDetalhe] = useState<Denuncia | null>(null);
  const [reenc, setReenc] = useState<Record<string, string>>({});
  const [chat, setChat] = useState<MsgOrq[]>([]);
  const [pergunta, setPergunta] = useState("");
  const [pensando, setPensando] = useState(false);
  const [erro, setErro] = useState("");
  const fimChat = useRef<HTMLDivElement>(null);

  const carregar = useCallback(async () => {
    try {
      const [p, l, pl, pf, al] = await Promise.all([
        api<Denuncia[]>("/api/denuncias?status=aguardando_gestor"), api<Denuncia[]>("/api/denuncias?horas=24"),
        api<PlanoAcao[]>("/api/planos"), api<PerfilGestor>("/api/perfil"), api<AlertaSentinela[]>("/api/alertas?status=novo"),
      ]);
      setPendentes(p); setLista(l); setPlanos(pl); setPerfil({ ...pf, tom: pf.tom ?? "executivo" }); setAlertasNovos(al.length); setErro("");
    } catch (e) { setErro((e as Error).message); }
  }, []);

  useEffect(() => { carregar(); const t = window.setInterval(carregar, 30000); return () => window.clearInterval(t); }, [carregar]);
  useEffect(() => { fimChat.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [chat, pensando]);

  // ---------- filtros ----------
  const contagem = useMemo(() => {
    const c: Record<string, number> = { Todos: lista.length };
    RISCOS.forEach((r) => { c[r] = lista.filter((d) => d.nivel_urgencia === r).length; });
    return c;
  }, [lista]);

  const filtradas = useMemo(() => {
    const q = busca.trim().toLowerCase();
    return lista.filter((d) =>
      (!risco || d.nivel_urgencia === risco) &&
      (!secretaria || esferaAtual(d.esfera_final_roteada) === secretaria) &&
      (!q || [d.protocolo, d.sintese_fatos, d.localizacao_identificada, d.onde, esferaAtual(d.esfera_final_roteada)]
        .some((x) => (x ?? "").toLowerCase().includes(q))));
  }, [lista, risco, secretaria, busca]);

  const secretariasComCasos = useMemo(() => {
    const s = new Set(lista.filter((d) => !risco || d.nivel_urgencia === risco).map((d) => esferaAtual(d.esfera_final_roteada)));
    return [...s].sort((a, b) => a.localeCompare(b, "pt-BR"));
  }, [lista, risco]);

  const grupos = useMemo(() => {
    const m = new Map<string, Denuncia[]>();
    filtradas.forEach((d) => { const k = esferaAtual(d.esfera_final_roteada); m.set(k, [...(m.get(k) ?? []), d]); });
    return [...m.entries()]
      .map(([nome, casos]) => ({ nome, casos: casos.sort(porGravidade) }))
      .sort((a, b) => (PESO[a.casos[0]?.nivel_urgencia ?? ""] ?? 9) - (PESO[b.casos[0]?.nivel_urgencia ?? ""] ?? 9) || b.casos.length - a.casos.length);
  }, [filtradas]);

  const pendentesFiltradas = useMemo(() => pendentes.filter((d) => !risco || d.nivel_urgencia === risco).sort(porGravidade), [pendentes, risco]);
  const planosRascunho = planos.filter((p) => p.status === "rascunho").length;

  // ---------- ações ----------
  async function abrir(p: string) { setDetalhe(await api<Denuncia>(`/api/denuncias/${p}`)); }

  async function decidir(p: string, acao: "confirmar" | "reencaminhar", atual: string | null) {
    const nota = window.prompt(acao === "confirmar" ? "Observação (opcional):" : "Por que reencaminhar?");
    if (nota === null) return;
    const padrao = ESFERAS.includes(esferaAtual(atual)) ? esferaAtual(atual) : ESFERAS[0];
    await postJson(`/api/denuncias/${p}/decisao`, { acao, nota, esfera: acao === "reencaminhar" ? (reenc[p] ?? padrao) : null });
    carregar();
  }

  async function decidirPlano(id: number, aprovar: boolean) {
    const nota = window.prompt(aprovar ? "Observação (opcional):" : "Motivo da rejeição:");
    if (nota === null) return;
    await postJson(`/api/planos/${id}/decisao`, { aprovar, nota });
    carregar();
  }

  async function salvarPerfil(e: React.FormEvent) {
    e.preventDefault();
    await postJson("/api/perfil", { nome: perfil.nome || null, cargo: perfil.cargo || null, tom: perfil.tom });
    carregar();
  }

  async function auditar() {
    setAuditando(true);
    try { setAuditoria(await api<Auditoria>("/api/auditoria")); } finally { setAuditando(false); }
  }

  async function perguntar(t: string) {
    t = t.trim();
    if (!t || pensando) return;
    const historico = chat.filter((m) => !m.erro).map((m) => ({ role: m.autor, text: m.texto }));
    setChat((c) => [...c, { autor: "user", texto: t }]); setPergunta(""); setPensando(true);
    try {
      const r = await postJson<RespostaOrquestrador>("/api/orquestrador", { mensagem: t, historico });
      setChat((c) => [...c, { autor: "model", texto: r.resposta, ferramentas: r.ferramentas }]);
      if (r.ferramentas.some((f) => ["propor_plano_acao", "salvar_perfil_gestor"].includes(f.ferramenta))) carregar();
    } catch (e) {
      setChat((c) => [...c, { autor: "model", texto: (e as Error).message, erro: true }]);
    } finally { setPensando(false); }
  }

  function sair() { auth.sair(); nav("/"); }

  const ABAS: { id: Aba; rotulo: string; n?: number; destaque?: boolean }[] = [
    { id: "secretarias", rotulo: "Denúncias por secretaria", n: lista.length },
    { id: "pendentes", rotulo: "Decisões pendentes", n: pendentes.length, destaque: pendentes.length > 0 },
    { id: "sentinela", rotulo: "Agente Sentinela", n: alertasNovos, destaque: alertasNovos > 0 },
    { id: "orquestrador", rotulo: "Orquestrador e planos", n: planosRascunho || undefined },
  ];

  return (
    <div className="min-h-[100dvh] bg-papel text-institucional">
      <header className="sticky top-0 z-20 border-b border-filete bg-institucional text-superficie shadow-sm">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3 px-4 py-3">
          <img src="/marca/fala-ai-icone.svg" width="36" height="36" alt="" />
          <div className="min-w-0 flex-1">
            <h1 className="font-editorial text-lg font-semibold leading-tight">Painel do gestor</h1>
            <p className="truncate text-xs text-superficie/80">{perfil.nome ? `${perfil.nome}${perfil.cargo ? " · " + perfil.cargo : ""}` : auth.usuario()}</p>
          </div>
          <button onClick={carregar} className={`${btn} bg-white/10 hover:bg-white/20`}>↻ Atualizar</button>
          <button onClick={sair} className={`${btn} bg-white/10 hover:bg-white/20`}>Sair</button>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-5 px-4 py-5">
        {erro && <p className="rounded-controle border border-urgencia bg-urgencia-fundo p-3 text-sm text-urgencia">{erro}</p>}

        {/* 1. Classificação de risco */}
        <section aria-label="Filtrar por classificação de risco" className="grid grid-cols-2 gap-2 sm:grid-cols-5">
          <button onClick={() => setRisco(null)} aria-pressed={!risco}
            className={`rounded-controle border-2 bg-superficie p-3 text-left transition ${!risco ? "border-institucional shadow-sm" : "border-filete hover:border-borda"}`}>
            <div className="text-xs font-semibold uppercase tracking-wide text-secundario">Todos · 24h</div>
            <div className="font-editorial text-3xl font-semibold">{contagem.Todos}</div>
          </button>
          {RISCOS.map((r) => (
            <button key={r} onClick={() => setRisco(risco === r ? null : r)} aria-pressed={risco === r}
              className={`rounded-controle border-2 p-3 text-left transition ${risco === r ? `${COR_RISCO[r]} shadow-sm` : "border-filete bg-superficie hover:border-borda"}`}>
              <div className={`text-xs font-bold uppercase tracking-wide ${risco === r ? "" : COR_RISCO[r].split(" ")[1]}`}>{r}</div>
              <div className="font-editorial text-3xl font-semibold">{contagem[r]}</div>
            </button>
          ))}
        </section>

        {/* 2. Abas */}
        <nav className="flex gap-1 overflow-x-auto border-b border-filete" role="tablist" aria-label="Seções do painel">
          {ABAS.map((a) => (
            <button key={a.id} role="tab" aria-selected={aba === a.id} onClick={() => setAba(a.id)}
              className={`-mb-px flex shrink-0 items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-semibold transition ${aba === a.id ? "border-terracota text-institucional" : "border-transparent text-secundario hover:text-institucional"}`}>
              {a.rotulo}
              {a.n !== undefined && (
                <span className={`rounded-full px-2 py-0.5 text-xs ${a.destaque ? "bg-terracota text-superficie" : "bg-filete text-institucional"}`}>{a.n}</span>
              )}
            </button>
          ))}
        </nav>

        {/* 3. Denúncias por secretaria */}
        {aba === "secretarias" && (
          <section className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <input value={busca} onChange={(e) => setBusca(e.target.value)} type="search"
                placeholder="Buscar por protocolo, local ou assunto"
                className="min-w-[14rem] flex-1 rounded-controle border border-filete bg-superficie px-3 py-2 text-sm outline-none focus:border-institucional" />
              <button onClick={auditar} disabled={auditando} className={btnSecundario}>🔐 {auditando ? "Auditando…" : "Auditar cadeia"}</button>
              <button onClick={carregar} className={btnSecundario}>↻ Atualizar</button>
            </div>

            <div className="flex flex-wrap gap-2" aria-label="Filtrar por secretaria">
              {[null, ...secretariasComCasos].map((s) => (
                <button key={s ?? "todas"} onClick={() => setSecretaria(secretaria === s ? null : s)} aria-pressed={secretaria === s}
                  className={`rounded-full border px-3 py-1 text-sm transition ${secretaria === s ? "border-institucional bg-institucional text-superficie" : "border-filete bg-superficie text-institucional hover:border-borda"}`}>
                  {s ?? "Todas"}
                </button>
              ))}
            </div>

            {auditoria && (
              <p className={`rounded-controle border p-3 text-sm ${auditoria.cadeia_integra ? "border-integridade bg-integridade-fundo text-integridade" : "border-urgencia bg-urgencia-fundo text-urgencia"}`}>
                {auditoria.cadeia_integra ? `✔ Cadeia íntegra: ${auditoria.integros} de ${auditoria.total} registros com SHA-256 e HMAC conferidos agora.`
                  : `✖ ${auditoria.violados.length} registro(s) violado(s): ${auditoria.violados.map((v) => `${v.protocolo} (${v.problemas.join("; ")})`).join(", ")}`}
              </p>
            )}

            {grupos.length === 0 ? (
              <p className="rounded-controle border border-dashed border-filete bg-superficie p-6 text-center text-sm text-secundario">Nenhuma denúncia com esses filtros nas últimas 24h.</p>
            ) : grupos.map((g) => (
              <div key={g.nome} className="space-y-2">
                <h3 className="flex items-baseline gap-2 border-b border-filete pb-1 font-editorial text-xl font-semibold">
                  {g.nome}<span className="font-sans text-sm font-normal text-secundario">{g.casos.length} {g.casos.length === 1 ? "caso" : "casos"}</span>
                </h3>
                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                  {g.casos.map((d) => <CartaoDenuncia key={d.protocolo} d={d} onAbrir={abrir} />)}
                </div>
              </div>
            ))}
          </section>
        )}

        {/* Decisões pendentes */}
        {aba === "pendentes" && (
          <section className="space-y-3">
            <p className="text-sm text-secundario">Casos que os agentes mandaram para revisão humana, do mais grave e mais antigo para o mais recente.</p>
            {pendentesFiltradas.length === 0 ? (
              <p className="rounded-controle border border-dashed border-filete bg-superficie p-6 text-center text-sm text-secundario">Nada pendente. ✅</p>
            ) : pendentesFiltradas.map((d) => {
              const atrasado = d.nivel_urgencia === "CRÍTICO" && minutosDesde(d.criado_em) >= 15;
              const padrao = ESFERAS.includes(esferaAtual(d.esfera_final_roteada)) ? esferaAtual(d.esfera_final_roteada) : ESFERAS[0];
              return (
                <article key={d.protocolo} className={`rounded-controle border bg-superficie p-4 ${atrasado ? "border-urgencia" : "border-filete"}`}>
                  <div className="flex flex-wrap items-center gap-2">
                    <BadgeUrgencia u={d.nivel_urgencia} />
                    <span className="font-protocolo text-sm font-semibold">{d.protocolo}</span>
                    <span className={`rounded-controle px-2 py-0.5 text-xs font-semibold ${atrasado ? "bg-urgencia-fundo text-urgencia" : "bg-filete text-institucional"}`}>⏱ aguardando há {espera(d.criado_em)}</span>
                    {d.encaminhamento_externo && <span className="rounded-controle bg-alerta-fundo px-2 py-0.5 text-xs font-semibold text-alerta">☎ {d.encaminhamento_externo}</span>}
                  </div>
                  <h4 className="mt-2 font-editorial text-lg font-semibold leading-snug">{titulo(d)}</h4>
                  <p className="text-sm text-secundario">{d.localizacao_identificada || d.onde} · {esferaAtual(d.esfera_final_roteada)}</p>
                  <p className="mt-1 text-sm"><span className="font-semibold">Por que precisa de você:</span> {d.motivo_revisao_humana}</p>
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <button onClick={() => decidir(d.protocolo, "confirmar", d.esfera_final_roteada)} className={btnPrimario}>✔ Confirmar</button>
                    <select value={reenc[d.protocolo] ?? padrao} onChange={(e) => setReenc({ ...reenc, [d.protocolo]: e.target.value })}
                      aria-label="Secretaria para reencaminhar"
                      className="max-w-[18rem] rounded-controle border border-filete bg-superficie px-2 py-2 text-sm">
                      {ESFERAS.map((x) => <option key={x}>{x}</option>)}
                    </select>
                    <button onClick={() => decidir(d.protocolo, "reencaminhar", d.esfera_final_roteada)} className={btnSecundario}>Reencaminhar</button>
                    <button onClick={() => abrir(d.protocolo)} className={`${btn} text-terracota hover:underline`}>Ver trilha</button>
                  </div>
                </article>
              );
            })}
          </section>
        )}

        {/* Agente Sentinela */}
        {aba === "sentinela" && <AlertasSentinela onAbrir={abrir} onMudou={carregar} />}

        {/* Orquestrador e planos */}
        {aba === "orquestrador" && (
          <section className="grid gap-4 lg:grid-cols-5">
            <div className="flex flex-col rounded-controle border border-filete bg-superficie p-4 lg:col-span-3">
              <h3 className="font-editorial text-xl font-semibold">Agente Orquestrador</h3>
              <form onSubmit={salvarPerfil} className="mt-3 flex flex-wrap gap-2">
                <input value={perfil.nome ?? ""} onChange={(e) => setPerfil({ ...perfil, nome: e.target.value })} placeholder="Seu nome" className="min-w-[100px] flex-1 rounded-controle border border-filete px-2 py-1.5 text-sm" />
                <input value={perfil.cargo ?? ""} onChange={(e) => setPerfil({ ...perfil, cargo: e.target.value })} placeholder="Cargo" className="min-w-[100px] flex-1 rounded-controle border border-filete px-2 py-1.5 text-sm" />
                <select value={perfil.tom ?? "executivo"} onChange={(e) => setPerfil({ ...perfil, tom: e.target.value })} className="rounded-controle border border-filete px-2 py-1.5 text-sm">
                  <option value="executivo">Tom executivo</option><option value="técnico">Tom técnico</option><option value="direto">Tom direto</option>
                </select>
                <button className={btnSecundario}>Salvar perfil</button>
              </form>
              <div className="mt-3 h-[440px] space-y-3 overflow-y-auto rounded-controle bg-papel p-3">
                {chat.length === 0 && <p className="text-sm text-secundario">Peça um briefing: o orquestrador consulta a base com ferramentas, ordena por gravidade e propõe planos que só valem depois da sua aprovação.</p>}
                {chat.map((m, i) => (
                  <div key={i} className={`max-w-[92%] rounded-controle px-3 py-2 text-sm ${m.autor === "user" ? "ml-auto bg-institucional text-superficie" : m.erro ? "bg-urgencia-fundo text-urgencia" : "prose-chat border border-filete bg-superficie"}`}>
                    {m.autor === "user" ? m.texto : <div dangerouslySetInnerHTML={{ __html: md(m.texto) }} />}
                    {!!m.ferramentas?.length && (
                      <details className="mt-2 text-xs text-secundario">
                        <summary className="cursor-pointer">🔧 {m.ferramentas.length} ferramenta(s): {[...new Set(m.ferramentas.map((f) => f.ferramenta))].join(", ")}</summary>
                        {m.ferramentas.map((f, j) => (
                          <pre key={j} className="mt-1 whitespace-pre-wrap break-words rounded-controle bg-papel p-2">{f.ferramenta}({JSON.stringify(f.args)}){"\n"}→ {f.resultado}</pre>
                        ))}
                      </details>
                    )}
                  </div>
                ))}
                {pensando && <p className="text-sm text-secundario">Consultando a base…</p>}
                <div ref={fimChat} />
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                {[["📊 Briefing 24h", "Me dê o briefing das últimas 24h, ranqueado por criticidade, com o plano de ação."],
                  ["⏳ O que depende de mim?", "Quais casos estão esperando a minha decisão e por quê?"],
                  ["🔀 Reroteamentos", "Quais denúncias foram reroteadas entre secretarias e por quê?"]].map(([r, q]) => (
                  <button key={r} disabled={pensando} onClick={() => perguntar(q)} className={btnSecundario}>{r}</button>
                ))}
              </div>
              <form onSubmit={(e) => { e.preventDefault(); perguntar(pergunta); }} className="mt-2 flex gap-2">
                <input value={pergunta} onChange={(e) => setPergunta(e.target.value)} placeholder="Pergunte ao orquestrador…" className="min-w-0 flex-1 rounded-controle border border-filete px-3 py-2 text-sm" />
                <button disabled={pensando} className={btnPrimario}>Enviar</button>
              </form>
            </div>

            <div className="space-y-3 lg:col-span-2">
              <h3 className="font-editorial text-xl font-semibold">Planos de ação</h3>
              {planos.length === 0 ? <p className="rounded-controle border border-dashed border-filete bg-superficie p-4 text-sm text-secundario">Nenhum plano ainda. Peça um briefing ao orquestrador.</p> : planos.map((p) => (
                <article key={p.id} className="rounded-controle border border-filete bg-superficie p-4 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <b className="font-editorial text-base">#{p.id} {p.titulo}</b>
                    <span className={`rounded-controle px-2 py-0.5 text-xs font-semibold ${p.status === "aprovado" ? "bg-integridade-fundo text-integridade" : p.status === "rejeitado" ? "bg-urgencia-fundo text-urgencia" : "bg-alerta-fundo text-alerta"}`}>{p.status}</span>
                  </div>
                  <p className="mt-1 text-xs text-secundario">Base: <span className="font-protocolo">{p.protocolos.join(", ")}</span></p>
                  <dl className="mt-2 space-y-1">
                    <div><dt className="inline font-semibold">1. Problema: </dt><dd className="inline">{p.problema}</dd></div>
                    <div><dt className="inline font-semibold">2. Causa: </dt><dd className="inline">{p.causa}</dd></div>
                    <div><dt className="inline font-semibold">3. Risco: </dt><dd className="inline">{p.risco}</dd></div>
                  </dl>
                  <b className="mt-1 block">4. Frentes sugeridas:</b>
                  <ul className="ml-5 list-disc">{p.frentes.map((f, i) => <li key={i}>{f}</li>)}</ul>
                  {p.status === "rascunho" ? (
                    <div className="mt-3 flex gap-2">
                      <button onClick={() => decidirPlano(p.id, true)} className={btnPrimario}>Aprovar</button>
                      <button onClick={() => decidirPlano(p.id, false)} className={btnSecundario}>Rejeitar</button>
                    </div>
                  ) : <p className="mt-2 text-xs text-secundario">{p.status} por {p.decidido_por} em {hora(p.decidido_em)}{p.nota_gestor ? ` — ${p.nota_gestor}` : ""}</p>}
                </article>
              ))}
            </div>
          </section>
        )}
      </main>

      {detalhe && <Modal titulo={`Denúncia ${detalhe.protocolo}`} onFechar={() => setDetalhe(null)}><DetalheDenuncia d={detalhe} /></Modal>}
    </div>
  );
}
