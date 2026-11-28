import { useEffect, useRef, useState } from "react";
import Icone from "./Icone";

interface Props {
  desabilitado?: boolean;
  onGravado: (arquivo: File) => void;
}

/** Grava com MediaRecorder (exige HTTPS). Sem suporte, abre o gravador nativo do celular via input. */
export default function AudioRecorder({ desabilitado, onGravado }: Props) {
  const [gravando, setGravando] = useState(false);
  const [segundos, setSegundos] = useState(0);
  const rec = useRef<MediaRecorder | null>(null);
  const partes = useRef<Blob[]>([]);
  const timer = useRef<number | undefined>(undefined);
  const inputNativo = useRef<HTMLInputElement>(null);

  useEffect(() => () => window.clearInterval(timer.current), []);

  async function alternar() {
    if (gravando) { rec.current?.stop(); return; }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      inputNativo.current?.click();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      partes.current = [];
      const r = new MediaRecorder(stream);
      r.ondataavailable = (e) => e.data.size && partes.current.push(e.data);
      r.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        window.clearInterval(timer.current);
        setGravando(false);
        const tipo = r.mimeType || "audio/webm";
        const ext = tipo.includes("mp4") ? "m4a" : tipo.includes("ogg") ? "ogg" : "webm";
        const blob = new Blob(partes.current, { type: tipo });
        if (blob.size > 0) onGravado(new File([blob], `gravacao.${ext}`, { type: tipo }));
      };
      rec.current = r;
      r.start();
      setSegundos(0);
      setGravando(true);
      timer.current = window.setInterval(() => setSegundos((s) => s + 1), 1000);
    } catch {
      inputNativo.current?.click();
    }
  }

  return (
    <>
      <button type="button" onClick={alternar} disabled={desabilitado}
        aria-label={gravando ? "Parar gravação" : "Gravar áudio"}
        className={`flex h-11 shrink-0 items-center justify-center gap-1 rounded-full px-3 text-white transition disabled:opacity-40 ${gravando ? "animate-pulse bg-red-600" : "bg-slate-700 hover:bg-slate-800"}`}>
        {gravando ? <><Icone nome="pause" /> <span className="font-mono text-sm">{String(Math.floor(segundos / 60)).padStart(2, "0")}:{String(segundos % 60).padStart(2, "0")}</span></> : <Icone nome="mic" />}
      </button>
      <input ref={inputNativo} type="file" accept="audio/*" capture className="hidden"
        onChange={(e) => { const f = e.target.files?.[0]; if (f) onGravado(f); e.target.value = ""; }} />
    </>
  );
}
