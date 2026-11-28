import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import AlertasSentinela from "../components/AlertasSentinela";
import DetalheDenuncia from "../components/DetalheDenuncia";
import Modal from "../components/Modal";
import { BadgeStatus, BadgeUrgencia, SeloIntegridade } from "../components/Selos";
import { api, auth, postJson } from "../services/api";
import { hora, md } from "../services/formato";
import type { Auditoria, Denuncia, PerfilGestor, PlanoAcao, RespostaOrquestrador, Ferramenta } from "../types/ouvidoria";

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
// denúncias antigas foram gravadas com estes nomes; o painel mostra o nome gravado e sugere o equivalente atual
const LEGADO: Record<string, string> = {
  "Saúde": "Saúde (SMS)",
  "Segurança e Violência": "Ordem Pública e Guarda Municipal (SEOP / GM-Rio)",
  "Meio Ambiente": "Meio Ambiente e Limpeza Urbana (SMAC / Comlurb)",
  "Obras e Infraestrutura": "Conservação e Obras (SECONSERVA / SMO)",
};
const esferaAtual = (e?: string | null) => (e ? LEGADO[e] ?? e : "");
interface MsgOrq { autor: "user" | "model"; texto: string; ferramentas?: Ferramenta[]; erro?: boolean }

const Card = ({ titulo, extra, children, className = "" }: { titulo: string; extra?: React.ReactNode; children: React.ReactNode; className?: string }) => (
  <section className={`rounded-2xl border border-slate-200 bg-white p-4 shadow-sm ${className}`}>
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h2 className="font-bold text-navy-900">{titulo}</h2>{extra}</div>
    {children}
  </section>
);
const btn = "rounded-lg px-3 py-1.5 text-sm font-semibold disabled:opacity-50";

export default function PainelGestor() {
  const nav = useNavigate();
  const [pendentes, setPendentes] = useState<Denuncia[]>([]);
  const [lista, setLista] = useState<Denuncia[]>([]);
  const [planos, setPlanos] = useState<PlanoAcao[]>([]);
  const [perfil, setPerfil] = useState<PerfilGestor>({ nome: null, cargo: null, tom: "executivo" });
  const [auditoria, setAuditoria] = useState<Auditoria | null>(null);
  const [detalhe, setDetalhe] = useState<Denuncia | null>(null);
  const [reenc, setReenc] = useState<Record<string, string>>({});
  const [chat, setChat] = useState<MsgOrq[]>([]);
  const [pergunta, setPergunta] = useState("");
  const [pensando, setPensando] = useState(false);
  const [erro, setErro] = useState("");
  const fimChat = useRef<HTMLDivElement>(null);

  const carregar = useCallback(async () => {
    try {
      const [p, l, pl, pf] = await Promise.all([
        api<Denuncia[]>("/api/denuncias?status=aguardando_gestor"), api<Denuncia[]>("/api/denuncias?horas=24"),
        api<PlanoAcao[]>("/api/planos"), api<PerfilGestor>("/api/perfil"),
      ]);
      setPendentes(p); setLista(l); setPlanos(pl); setPerfil({ ...pf, tom: pf.tom ?? "executivo" }); setErro("");
    } catch (e) { setErro((e as Error).message); }
  }, []);

  useEffect(() => { carregar(); }, [carregar]);
  useEffect(() => { fimChat.current?.scrollIntoView({ behavior: "smooth" }); }, [chat, pensando]);

  async function abrir(p: string) { setDetalhe(await api<Denuncia>(`/api/denuncias/${p}`)); }

  async function decidir(p: string, acao: "confirmar" | "reencaminhar", atual: string | null) {
    const esferaPadrao = esferaAtual;
    const nota = window.prompt(acao === "confirmar" ? "Observação (opcional):" : "Por que reencaminhar?");
    if (nota === null) return;
    await postJson(`/api/denuncias/${p}/decisao`, { acao, nota, esfera: acao === "reencaminhar" ? (reenc[p] ?? (ESFERAS.includes(esferaPadrao(atual)) ? esferaPadrao(atual) : ESFERAS[0])) : null });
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

  return (
    <div className="min-h-[100dvh] bg-slate-100">
      <header className="sticky top-0 z-10 bg-navy-900 text-white shadow">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3 px-4 py-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-teal-500 font-black text-navy-900">FA</div>
          <div className="flex-1">
            <h1 className="font-bold leading-tight">Painel do Gestor</h1>
            <p className="text-xs text-slate-300">{perfil.nome ? `${perfil.nome}${perfil.cargo ? " · " + perfil.cargo : ""}` : auth.usuario()}</p>
          </div>
          <button onClick={() => nav("/")} className={`${btn} bg-white/10 hover:bg-white/20`}>← Voltar ao chat</button>
          <button onClick={sair} className={`${btn} bg-white/10 hover:bg-white/20`}>Sair</button>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl gap-4 p-4 lg:grid-cols-2">
        {erro && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-800 lg:col-span-2">{erro}</p>}

        <AlertasSentinela onAbrir={abrir} onMudou={carregar} />

        <Card titulo={`Decisões pendentes (${pendentes.length})`} className="border-l-4 border-l-amber-500 lg:col-span-2">
          {pendentes.length === 0 ? <p className="text-sm text-slate-500">Nada pendente. ✅</p> : (
            <div className="grid gap-3 md:grid-cols-2">
              {pendentes.map((d) => (
                <div key={d.protocolo} className="rounded-xl border border-slate-200 p-3 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <b>{d.protocolo}</b><BadgeUrgencia u={d.nivel_urgencia} /><span>→ {d.esfera_final_roteada}</span>
                    {d.houve_reroteamento && <span className="rounded bg-blue-50 px-1.5 text-xs text-blue-800">🔀 de {d.esfera_informada_cidadao}</span>}
                  </div>
                  <p className="mt-1">{d.sintese_fatos}</p>
                  <p className="mt-1 text-xs text-slate-500">Motivo: {d.motivo_revisao_humana}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <button onClick={() => decidir(d.protocolo, "confirmar", d.esfera_final_roteada)} className={`${btn} bg-teal-700 text-white hover:bg-teal-800`}>✔ Confirmar</button>
                    <select value={reenc[d.protocolo] ?? (ESFERAS.includes(esferaAtual(d.esfera_final_roteada)) ? esferaAtual(d.esfera_final_roteada) : ESFERAS[0])} onChange={(e) => setReenc({ ...reenc, [d.protocolo]: e.target.value })}
                      className="max-w-[14rem] rounded-lg border border-slate-300 px-2 py-1.5 text-sm">
                      {ESFERAS.map((x) => <option key={x}>{x}</option>)}
                    </select>
                    <button onClick={() => decidir(d.protocolo, "reencaminhar", d.esfera_final_roteada)} className={`${btn} bg-slate-200 hover:bg-slate-300`}>Reencaminhar</button>
                    <button onClick={() => abrir(d.protocolo)} className={`${btn} text-teal-800 hover:bg-teal-50`}>Ver trilha</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card titulo="Agente Orquestrador" className="flex flex-col lg:row-span-2">
          <form onSubmit={salvarPerfil} className="mb-3 flex flex-wrap gap-2">
            <input value={perfil.nome ?? ""} onChange={(e) => setPerfil({ ...perfil, nome: e.target.value })} placeholder="Seu nome" className="min-w-[100px] flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-sm" />
            <input value={perfil.cargo ?? ""} onChange={(e) => setPerfil({ ...perfil, cargo: e.target.value })} placeholder="Cargo" className="min-w-[100px] flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-sm" />
            <select value={perfil.tom ?? "executivo"} onChange={(e) => setPerfil({ ...perfil, tom: e.target.value })} className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm">
              <option value="executivo">Tom executivo</option><option value="técnico">Tom técnico</option><option value="direto">Tom direto</option>
            </select>
            <button className={`${btn} bg-slate-200 hover:bg-slate-300`}>Salvar perfil</button>
          </form>
          <div className="h-[460px] space-y-3 overflow-y-auto rounded-xl bg-slate-50 p-3">
            {chat.length === 0 && <p className="text-sm text-slate-500">Peça um briefing: o orquestrador consulta a base com ferramentas, ranqueia por criticidade e propõe planos que só valem depois da sua aprovação.</p>}
            {chat.map((m, i) => (
              <div key={i} className={`max-w-[92%] rounded-xl px-3 py-2 text-sm ${m.autor === "user" ? "ml-auto bg-teal-700 text-white" : m.erro ? "bg-red-50 text-red-800" : "prose-chat border border-slate-200 bg-white"}`}>
                {m.autor === "user" ? m.texto : <div dangerouslySetInnerHTML={{ __html: md(m.texto) }} />}
                {!!m.ferramentas?.length && (
                  <details className="mt-2 text-xs text-slate-500">
                    <summary className="cursor-pointer">🔧 {m.ferramentas.length} ferramenta(s): {[...new Set(m.ferramentas.map((f) => f.ferramenta))].join(", ")}</summary>
                    {m.ferramentas.map((f, j) => (
                      <pre key={j} className="mt-1 whitespace-pre-wrap break-words rounded bg-slate-100 p-2">{f.ferramenta}({JSON.stringify(f.args)}){"\n"}→ {f.resultado}</pre>
                    ))}
                  </details>
                )}
              </div>
            ))}
            {pensando && <p className="text-sm text-slate-500">Consultando a base…</p>}
            <div ref={fimChat} />
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            {[["📊 Briefing 24h", "Me dê o briefing das últimas 24h, ranqueado por criticidade, com o plano de ação."],
              ["⏳ O que depende de mim?", "Quais casos estão esperando a minha decisão e por quê?"],
              ["🔀 Reroteamentos", "Quais denúncias foram reroteadas entre secretarias e por quê?"]].map(([r, q]) => (
              <button key={r} disabled={pensando} onClick={() => perguntar(q)} className={`${btn} bg-slate-100 text-slate-800 hover:bg-slate-200`}>{r}</button>
            ))}
          </div>
          <form onSubmit={(e) => { e.preventDefault(); perguntar(pergunta); }} className="mt-2 flex gap-2">
            <input value={pergunta} onChange={(e) => setPergunta(e.target.value)} placeholder="Pergunte ao orquestrador…" className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <button disabled={pensando} className={`${btn} bg-teal-700 text-white`}>Enviar</button>
          </form>
        </Card>

        <Card titulo="Planos de ação propostos">
          {planos.length === 0 ? <p className="text-sm text-slate-500">Nenhum plano ainda. Peça um briefing ao orquestrador.</p> : (
            <div className="space-y-3">
              {planos.map((p) => (
                <div key={p.id} className="rounded-xl border border-slate-200 p-3 text-sm">
                  <div className="flex flex-wrap items-center gap-2"><b>#{p.id} {p.titulo}</b>
                    <span className={`rounded px-1.5 text-xs ${p.status === "aprovado" ? "bg-emerald-100 text-emerald-800" : p.status === "rejeitado" ? "bg-red-100 text-red-800" : "bg-amber-100 text-amber-800"}`}>{p.status}</span></div>
                  <p className="text-xs text-slate-500">Base: {p.protocolos.join(", ")}</p>
                  <p className="mt-1"><b>1. Problema:</b> {p.problema}<br /><b>2. Causa:</b> {p.causa}<br /><b>3. Risco:</b> {p.risco}</p>
                  <b>4. Frentes sugeridas:</b>
                  <ul className="ml-5 list-disc">{p.frentes.map((f, i) => <li key={i}>{f}</li>)}</ul>
                  {p.status === "rascunho" ? (
                    <div className="mt-2 flex gap-2">
                      <button onClick={() => decidirPlano(p.id, true)} className={`${btn} bg-teal-700 text-white`}>Aprovar</button>
                      <button onClick={() => decidirPlano(p.id, false)} className={`${btn} bg-slate-200`}>Rejeitar</button>
                    </div>
                  ) : <p className="mt-1 text-xs text-slate-500">{p.status} por {p.decidido_por} em {hora(p.decidido_em)}{p.nota_gestor ? ` — ${p.nota_gestor}` : ""}</p>}
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card titulo="Denúncias (últimas 24h)" extra={
          <div className="flex gap-2">
            <button onClick={async () => setAuditoria(await api<Auditoria>("/api/auditoria"))} className={`${btn} bg-slate-100 hover:bg-slate-200`}>🔐 Auditar cadeia</button>
            <button onClick={carregar} className={`${btn} bg-slate-100 hover:bg-slate-200`}>↻ Atualizar</button>
          </div>}>
          {auditoria && (
            <p className={`mb-3 rounded-lg p-2 text-sm ${auditoria.cadeia_integra ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}>
              {auditoria.cadeia_integra ? `✔ Cadeia íntegra: ${auditoria.integros}/${auditoria.total} registros com SHA-256 e HMAC conferidos agora.`
                : `✖ ${auditoria.violados.length} registro(s) violado(s): ${auditoria.violados.map((v) => `${v.protocolo} (${v.problemas.join("; ")})`).join(", ")}`}
            </p>
          )}
          {lista.length === 0 ? <p className="text-sm text-slate-500">Nenhuma denúncia nas últimas 24h.</p> : (
            <div className="space-y-2">
              {lista.map((d) => (
                <button key={d.protocolo} onClick={() => abrir(d.protocolo)} className="block w-full rounded-xl border border-slate-200 p-3 text-left text-sm hover:border-teal-600">
                  <div className="flex flex-wrap items-center gap-2"><b>{d.protocolo}</b><BadgeUrgencia u={d.nivel_urgencia} /><BadgeStatus s={d.status} />
                    {d.houve_reroteamento && <span className="text-xs">🔀</span>}<SeloIntegridade i={d.integridade} />
                    {d.tem_foto && "📷"}{d.tem_audio && "🎙️"}<span className="text-xs text-slate-500">{hora(d.criado_em)}</span></div>
                  <p className="mt-1 text-slate-600">{d.esfera_final_roteada ?? d.esfera_informada_cidadao} · {d.sintese_fatos}</p>
                </button>
              ))}
            </div>
          )}
        </Card>
      </main>

      {detalhe && <Modal titulo={`Denúncia ${detalhe.protocolo}`} onFechar={() => setDetalhe(null)}><DetalheDenuncia d={detalhe} /></Modal>}
    </div>
  );
}
