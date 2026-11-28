import type { Denuncia, Integridade } from "../types/ouvidoria";
import { corUrgencia, nomeStatus } from "../services/formato";

export function BadgeUrgencia({ u }: { u?: string | null }) {
  if (!u) return null;
  return <span className={`rounded-full px-2 py-0.5 text-xs font-bold text-white ${corUrgencia[u] ?? "bg-slate-500"}`}>{u}</span>;
}

export function BadgeStatus({ s }: { s: string }) {
  const cor = s === "aguardando_gestor" ? "bg-amber-100 text-amber-800" : s === "encaminhada" ? "bg-emerald-100 text-emerald-800"
    : s === "erro" ? "bg-red-100 text-red-800" : "bg-slate-200 text-slate-700";
  return <span className={`rounded-md px-2 py-0.5 text-xs font-medium ${cor}`}>{nomeStatus[s] ?? s}</span>;
}

export function SeloIntegridade({ i }: { i?: Integridade }) {
  if (!i) return null;
  return i.status_auditoria === "INTEGRO" ? (
    <span title="SHA-256 + HMAC recalculados agora" className="rounded-md bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-800">✔ Integridade Verificada</span>
  ) : (
    <span title={i.problemas.join("; ")} className="rounded-md bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-800">✖ Integridade violada</span>
  );
}

export function AvisoReroteamento({ d }: { d: Denuncia }) {
  if (!d.houve_reroteamento) return null;
  return (
    <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm text-blue-900">
      🔀 <b>Reroteada:</b> o palpite era <b>{d.esfera_informada_cidadao}</b>, mas o caso é de <b>{d.esfera_final_roteada}</b>.
      {d.motivo_roteamento && <div className="mt-1 text-blue-800/80">{d.motivo_roteamento}</div>}
    </div>
  );
}
