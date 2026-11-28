import { urlMidia } from "../services/api";
import { hora, nomeAcao } from "../services/formato";
import type { Denuncia } from "../types/ouvidoria";
import LinhaDoTempo from "./LinhaDoTempo";
import { AvisoReroteamento, BadgeStatus, BadgeUrgencia, SeloIntegridade } from "./Selos";

export default function DetalheDenuncia({ d }: { d: Denuncia }) {
  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <BadgeUrgencia u={d.nivel_urgencia} /><BadgeStatus s={d.status} /><SeloIntegridade i={d.integridade} />
        <span className="text-xs text-slate-500">{hora(d.criado_em ?? d.timestamp_utc)}</span>
      </div>
      <div><b>Secretaria:</b> {d.esfera_final_roteada ?? "—"}<br /><b>Fatos:</b> {d.sintese_fatos ?? "—"}<br /><b>Local:</b> {d.localizacao_identificada ?? "—"}</div>
      <AvisoReroteamento d={d} />
      {d.orientacao_externa && <p className="rounded-lg bg-amber-50 p-2 text-amber-900">☎️ <b>{d.encaminhamento_externo}:</b> {d.orientacao_externa}</p>}
      {!!d.esferas_alerta?.length && <p className="text-slate-600">Também alertadas: {d.esferas_alerta.join(", ")}</p>}
      {d.status === "aguardando_gestor" && <p className="rounded-lg bg-amber-50 p-2 text-amber-900">⏳ {d.motivo_revisao_humana}</p>}
      {d.relato_texto && <p className="whitespace-pre-line text-slate-600"><b>Relato (sanitizado LGPD):</b> {d.relato_texto}</p>}
      {d.transcricao_audio && <p className="text-slate-600"><b>Transcrição do áudio:</b> {d.transcricao_audio}</p>}
      {d.descricao_imagem && <p className="text-slate-600"><b>O que a foto mostra:</b> {d.descricao_imagem}</p>}
      <p className="text-xs text-slate-500">
        {d.quando && <>Quando: {d.quando} · </>}{d.risco_imediato && <>Risco imediato: {d.risco_imediato} · </>}
        {d.identificado ? "👤 identificado" : "🕶️ anônimo"}
        {!!d.pii_mascarada?.length && <> · 🔒 {d.pii_mascarada.length} dado(s) pessoal(is) mascarado(s)</>}
        {d.exif_removido && " · 📍 EXIF removido"}
      </p>
      {d.tem_foto && <img src={urlMidia(d.protocolo, "foto")} alt="Foto da denúncia" className="max-h-64 rounded-lg" />}
      {d.tem_audio && <audio controls src={urlMidia(d.protocolo, "audio")} className="w-full" />}
      {!!d.linha_do_tempo?.length && <details><summary className="cursor-pointer text-sm font-semibold">Como o cidadão vê o andamento</summary><LinhaDoTempo passos={d.linha_do_tempo} /></details>}
      {d.trilha && (
        <div>
          <h4 className="mb-2 font-semibold">Trilha de decisões dos agentes</h4>
          <ol className="ml-2 space-y-2 border-l-2 border-slate-200 pl-4">
            {d.trilha.map((e) => {
              const humano = /Gestor|Governança/.test(e.agente);
              return (
                <li key={e.id} className="relative">
                  <span className={`absolute -left-[23px] top-1 h-3 w-3 rounded-full ${humano ? "bg-amber-500" : "bg-teal-600"}`} />
                  <b>{e.agente}</b> — {nomeAcao[e.acao] ?? e.acao} <span className="text-xs text-slate-500">{hora(e.criado_em)}</span>
                  {e.detalhe != null && (
                    <details><summary className="cursor-pointer text-xs text-slate-500">ver detalhes</summary>
                      <pre className="mt-1 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded bg-slate-50 p-2 text-xs">{JSON.stringify(e.detalhe, null, 2)}</pre>
                    </details>
                  )}
                </li>
              );
            })}
          </ol>
        </div>
      )}
    </div>
  );
}
