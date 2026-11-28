import type { Denuncia } from "../types/ouvidoria";
import LinhaDoTempo from "./LinhaDoTempo";
import { BadgeUrgencia, SeloIntegridade } from "./Selos";

export default function ComprovanteCard({ d, onNova }: { d: Denuncia; onNova?: () => void }) {
  const i = d.integridade;
  return (
    <div className="w-full max-w-md rounded-2xl border-2 border-dashed border-teal-600 bg-teal-50 p-4 shadow-sm">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-teal-700">Comprovante digital</div>
      <div className="mt-1 flex flex-wrap items-center gap-2">
        <span className="text-xl font-bold text-navy-900">{d.protocolo}</span>
        <BadgeUrgencia u={d.nivel_urgencia} />
      </div>
      <div className="mt-2 text-sm text-slate-700">Código de verificação</div>
      <div className="font-mono text-lg font-bold tracking-wider text-navy-900">{i?.codigo_verificacao}</div>
      <div className="mt-1"><SeloIntegridade i={i} /></div>
      <dl className="mt-3 space-y-1 text-sm">
        <div><dt className="inline font-semibold">Secretaria: </dt><dd className="inline">{d.esfera_final_roteada ?? "em definição"}</dd></div>
        <div><dt className="inline font-semibold">Status: </dt><dd className="inline">{d.status === "aguardando_gestor" ? "em análise prioritária" : d.status === "encaminhada" ? "encaminhada à secretaria" : d.status}</dd></div>
        {d.sintese_fatos && <div><dt className="inline font-semibold">Fatos: </dt><dd className="inline">{d.sintese_fatos}</dd></div>}
      </dl>
      {d.encaminhamento_externo && d.orientacao_externa && (
        <div className={`mt-3 rounded-lg border-2 p-3 text-sm ${d.orientacao_externa.includes("ATENÇÃO") ? "border-red-500 bg-red-50 text-red-900" : "border-amber-400 bg-amber-50 text-amber-900"}`}>
          <div className="font-bold">☎️ Atendido diretamente por {d.encaminhamento_externo}</div>
          <p className="mt-1">{d.orientacao_externa.split(" ATENÇÃO:")[0]}</p>
          {d.orientacao_externa.includes("ATENÇÃO:") && <p className="mt-2 font-semibold">⚡ {d.orientacao_externa.split("ATENÇÃO:")[1].trim()}</p>}
        </div>
      )}
      {d.esfera_final_roteada && !d.encaminhamento_externo && (
        <div className="mt-3 rounded-lg border border-teal-200 bg-white p-3 text-sm text-teal-900">
          📨 Encaminhamos sua denúncia para a secretaria de <b>{d.esfera_final_roteada}</b>, que é a responsável por esse tipo de caso.
        </div>
      )}
      {!!d.linha_do_tempo?.length && <LinhaDoTempo passos={d.linha_do_tempo} />}
      {d.nivel_urgencia === "CRÍTICO" && !d.encaminhamento_externo && (
        <p className="mt-2 text-sm font-medium text-red-700">⚠️ Se há risco à vida agora, ligue 190 (polícia) ou 192 (SAMU).</p>
      )}
      {d.email_enviado_para && <p className="mt-2 text-sm text-teal-800">📧 Protocolo e resumo enviados para <b>{d.email_enviado_para}</b>. Se não chegar em alguns minutos, confira a caixa de spam ou lixo eletrônico.</p>}
      <p className="mt-2 break-all text-[11px] text-slate-500">SHA-256: {i?.hash_registro}</p>
      {onNova && (
        <button onClick={onNova} className="mt-3 w-full rounded-xl bg-teal-700 py-2 text-sm font-semibold text-white hover:bg-teal-800">
          Nova denúncia
        </button>
      )}
    </div>
  );
}
