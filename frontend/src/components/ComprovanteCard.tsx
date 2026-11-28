import type { Denuncia } from "../types/ouvidoria";
import LinhaDoTempo from "./LinhaDoTempo";
import { BadgeUrgencia, SeloIntegridade } from "./Selos";

export default function ComprovanteCard({ d, onNova }: { d: Denuncia; onNova?: () => void }) {
  const i = d.integridade;
  const [aviso, setAviso] = useState("");
  const etapa = {
    processando: ["Recebido", "A ouvidoria está analisando o relato."],
    aguardando_gestor: ["Aguardando revisão", "A equipe da ouvidoria vai revisar o encaminhamento."],
    encaminhada: ["Encaminhado", "Consulte este protocolo para acompanhar novas atualizações."],
    erro: ["Triagem indisponível", "Consulte novamente pelo protocolo para acompanhar o atendimento."],
  }[d.status];
  const passosComData = d.linha_do_tempo?.filter((passo) => passo.quando) ?? [];
  const ultimaData = passosComData[passosComData.length - 1]?.quando;

  async function copiar() {
    try {
      await navigator.clipboard.writeText(d.protocolo);
      setAviso("Protocolo copiado.");
    } catch {
      setAviso("Selecione e copie o número exibido acima.");
    }
  }

  return (
    <div className="fa-ticket w-full max-w-xl">
      <div className="fa-ticket-header"><span>Comprovante de atendimento</span><span>{etapa[0]}</span></div>
      <div className="fa-ticket-body">
      <div className="flex flex-wrap items-center gap-3">
        <span className="fa-protocolo">{d.protocolo}</span>
        <BadgeUrgencia u={d.nivel_urgencia} />
        <button type="button" className="fa-button fa-button-outline" onClick={copiar}>Copiar protocolo</button>
      </div>
      {aviso && <p className="mt-2 text-secundario" role="status">{aviso}</p>}
      <p className="fa-ticket-next"><strong>Próximo passo</strong><br />{etapa[1]}</p>
      {ultimaData && <p className="mt-2 text-secundario">Última atualização {hora(ultimaData)}</p>}
      <dl className="mt-3 space-y-1">
        <div><dt className="inline font-semibold">Secretaria: </dt><dd className="inline">{d.esfera_final_roteada ?? "em definição"}</dd></div>
        {d.sintese_fatos && <div><dt className="inline font-semibold">Fatos: </dt><dd className="inline">{d.sintese_fatos}</dd></div>}
      </dl>
      {d.encaminhamento_externo && d.orientacao_externa && (
        <div className={`mt-3 rounded-lg border-2 p-3 text-sm ${d.orientacao_externa.includes("ATENÇÃO") ? "border-red-500 bg-red-50 text-red-900" : "border-amber-400 bg-amber-50 text-amber-900"}`}>
          <div className="font-bold">☎️ Atendido diretamente por {d.encaminhamento_externo}</div>
          <p className="mt-1">{d.orientacao_externa.split(" ATENÇÃO:")[0]}</p>
          {d.orientacao_externa.includes("ATENÇÃO:") && <p className="mt-2 font-semibold">⚡ {d.orientacao_externa.split("ATENÇÃO:")[1].trim()}</p>}
        </div>
      )}
      {d.status === "encaminhada" && d.esfera_final_roteada && !d.encaminhamento_externo && (
        <div className="mt-3 rounded-lg border border-teal-200 bg-white p-3 text-sm text-teal-900">
          📨 Encaminhamos sua denúncia para a secretaria de <b>{d.esfera_final_roteada}</b>, que é a responsável por esse tipo de caso.
        </div>
      )}
      {!!d.linha_do_tempo?.length && <LinhaDoTempo passos={d.linha_do_tempo} />}
      {d.nivel_urgencia === "CRÍTICO" && !d.encaminhamento_externo && (
        <p className="mt-2 text-sm font-medium text-red-700">⚠️ Se há risco à vida agora, ligue 190 (polícia) ou 192 (SAMU).</p>
      )}
      {d.email_enviado_para && <p className="mt-2 text-sm text-teal-800">📧 Protocolo e resumo enviados para <b>{d.email_enviado_para}</b>. Se não chegar em alguns minutos, confira a caixa de spam ou lixo eletrônico.</p>}
      {i && <details className="fa-detail">
        <summary>Verificação do selo</summary>
        <SeloIntegridade i={i} />
        {i.codigo_verificacao && <p className="fa-protocolo mt-2">{i.codigo_verificacao}</p>}
        {i.hash_registro && <p className="mt-2 break-all text-secundario">SHA-256 {i.hash_registro}</p>}
      </details>}
      {onNova && (
        <button onClick={onNova} className="fa-button fa-button-primary mt-3">
          Registrar outro relato
        </button>
      )}
      </div>
    </div>
  );
}
import { useState } from "react";
import { hora } from "../services/formato";
