import { useCallback, useEffect, useRef, useState } from "react";
import { api, postJson } from "../services/api";
import { hora } from "../services/formato";
import type { AlertaSentinela } from "../types/ouvidoria";
import { BadgeUrgencia } from "./Selos";

const ROTULO: Record<string, string> = { sla_critico: "⏱️ Prazo estourado", padrao: "🧩 Padrão entre casos", risco_cruzado: "⚠️ Risco entre secretarias" };

export default function AlertasSentinela({ onAbrir, onMudou }: { onAbrir: (p: string) => void; onMudou: () => void }) {
  const [alertas, setAlertas] = useState<AlertaSentinela[]>([]);
  const [rodando, setRodando] = useState(false);
  const [aviso, setAviso] = useState("");
  const vistos = useRef<Set<number> | null>(null);

  const carregar = useCallback(async () => {
    try {
      const lista = await api<AlertaSentinela[]>("/api/alertas");
      if (vistos.current) {
        const novos = lista.filter((a) => a.status === "novo" && !vistos.current!.has(a.id));
        if (novos.length) { setAviso(`🛰️ O Agente Sentinela levantou ${novos.length} alerta(s) novo(s)`); onMudou(); }
      }
      vistos.current = new Set(lista.map((a) => a.id));
      setAlertas(lista);
    } catch { /* 401 já é tratado pelo serviço */ }
  }, [onMudou]);

  useEffect(() => { carregar(); const t = window.setInterval(carregar, 20000); return () => window.clearInterval(t); }, [carregar]);
  useEffect(() => { if (!aviso) return; const t = window.setTimeout(() => setAviso(""), 6000); return () => window.clearTimeout(t); }, [aviso]);

  async function rodar() {
    setRodando(true);
    try {
      const r = await postJson<{ novos: AlertaSentinela[] }>("/api/alertas/rodar", {});
      if (!r.novos.length) setAviso("🛰️ Ronda concluída: nada novo para alertar.");
      await carregar();
    } finally { setRodando(false); }
  }

  async function decidir(id: number, acao: "reconhecer" | "descartar") {
    const nota = window.prompt(acao === "reconhecer" ? "O que será feito? (opcional)" : "Por que descartar?");
    if (nota === null) return;
    await postJson(`/api/alertas/${id}/decisao`, { acao, nota });
    carregar();
  }

  const abertos = alertas.filter((a) => a.status === "novo");
  const tratados = alertas.filter((a) => a.status === "reconhecido" || a.status === "descartado").slice(0, 5);

  return (
    <section className="rounded-2xl border border-l-4 border-slate-200 border-l-indigo-600 bg-white p-4 shadow-sm lg:col-span-2">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-bold text-navy-900">🛰️ Agente Sentinela {abertos.length > 0 && <span className="ml-1 rounded-full bg-indigo-600 px-2 text-xs text-white">{abertos.length}</span>}</h2>
        <button onClick={rodar} disabled={rodando} className="rounded-lg bg-indigo-50 px-3 py-1.5 text-sm font-semibold text-indigo-800 hover:bg-indigo-100 disabled:opacity-50">
          {rodando ? "Analisando…" : "Rodar ronda agora"}
        </button>
      </div>
      <p className="mb-3 text-xs text-slate-500">Trabalha sozinho: a cada nova denúncia e a cada 5 minutos ele vigia prazos de casos críticos e cruza denúncias para achar padrões e riscos entre secretarias. Ele sugere; quem decide é você.</p>
      {aviso && <p className="mb-3 rounded-lg bg-indigo-50 p-2 text-sm font-medium text-indigo-900">{aviso}</p>}
      {abertos.length === 0 ? <p className="text-sm text-slate-500">Nenhum alerta aberto.</p> : (
        <div className="grid gap-3 md:grid-cols-2">
          {abertos.map((a) => (
            <div key={a.id} className="rounded-xl border border-indigo-100 bg-indigo-50/40 p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2"><BadgeUrgencia u={a.severidade} /><span className="text-xs font-semibold text-indigo-800">{ROTULO[a.tipo]}</span><span className="text-xs text-slate-500">{hora(a.criado_em)}</span></div>
              <p className="mt-1 font-semibold">{a.titulo}</p>
              <p className="mt-1 text-slate-700">{a.mensagem}</p>
              {a.acao_sugerida && <p className="mt-1"><b>Sugestão:</b> {a.acao_sugerida}</p>}
              <div className="mt-1 flex flex-wrap gap-1">{a.protocolos.map((p) => <button key={p} onClick={() => onAbrir(p)} className="rounded bg-white px-1.5 text-xs text-teal-800 underline">{p}</button>)}</div>
              <div className="mt-2 flex gap-2">
                <button onClick={() => decidir(a.id, "reconhecer")} className="rounded-lg bg-indigo-700 px-3 py-1.5 text-sm font-semibold text-white">Reconhecer</button>
                <button onClick={() => decidir(a.id, "descartar")} className="rounded-lg bg-slate-200 px-3 py-1.5 text-sm font-semibold">Descartar</button>
              </div>
            </div>
          ))}
        </div>
      )}
      {tratados.length > 0 && (
        <details className="mt-3 text-sm"><summary className="cursor-pointer text-slate-500">Últimos tratados</summary>
          <ul className="mt-2 space-y-1 text-slate-600">{tratados.map((a) => <li key={a.id}>{a.status === "reconhecido" ? "✔" : "✖"} {a.titulo} — {a.decidido_por}{a.nota_gestor ? `: ${a.nota_gestor}` : ""}</li>)}</ul>
        </details>
      )}
    </section>
  );
}
