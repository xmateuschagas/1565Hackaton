import type { Denuncia } from "../types/ouvidoria";
import { whats } from "../services/formato";
import ComprovanteCard from "./ComprovanteCard";

export interface MensagemChat {
  id: string;
  autor: "cidadao" | "agente";
  texto: string;
  opcoes?: string[];
  denuncia?: Denuncia | null;
  anexos?: { foto?: string; audio?: boolean };
}

interface Props {
  m: MensagemChat;
  ultima: boolean;
  ocupado: boolean;
  onOpcao: (t: string) => void;
  onNova: () => void;
}

export default function ChatBubble({ m, ultima, ocupado, onOpcao, onNova }: Props) {
  const eu = m.autor === "cidadao";
  return (
    <div className={`surgir flex flex-col ${eu ? "items-end" : "items-start"} gap-2`}>
      {!eu && <span className="ml-1 text-[11px] font-semibold text-teal-700">Agente Fala Aí</span>}
      {(m.texto || m.anexos) && (
        <div className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed shadow-sm ${eu ? "rounded-br-md bg-teal-700 text-white" : "rounded-bl-md border border-slate-200 bg-white text-slate-900"}`}>
          {m.anexos?.foto && <img src={m.anexos.foto} alt="Foto enviada" className="mb-2 max-h-56 rounded-lg" />}
          {m.anexos?.audio && <div className={`mb-1 text-sm ${eu ? "text-teal-50" : ""}`}>🎙️ Áudio enviado</div>}
          {m.texto && <div dangerouslySetInnerHTML={{ __html: whats(m.texto) }} />}
        </div>
      )}
      {m.denuncia && <ComprovanteCard d={m.denuncia} onNova={ultima && !m.opcoes?.length ? onNova : undefined} />}
      {ultima && m.opcoes && m.opcoes.length > 0 && (
        <div className="surgir flex max-w-[90%] flex-wrap gap-2" style={{ animationDelay: "120ms" }}>
          {m.opcoes.map((o) => (
            <button key={o} disabled={ocupado} onClick={() => onOpcao(o)}
              className="rounded-full border border-teal-600 bg-white px-3 py-1.5 text-sm font-medium text-teal-800 transition duration-200 hover:bg-teal-50 active:scale-95 disabled:opacity-50">
              {o}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
