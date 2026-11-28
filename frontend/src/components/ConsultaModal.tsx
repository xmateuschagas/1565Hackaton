import { useState } from "react";
import { api } from "../services/api";
import type { Denuncia, Verificacao } from "../types/ouvidoria";
import ComprovanteCard from "./ComprovanteCard";
import Modal from "./Modal";

export default function ConsultaModal({ onFechar }: { onFechar: () => void }) {
  const [valor, setValor] = useState("");
  const [d, setD] = useState<Denuncia | null>(null);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(false);

  async function consultar(e: React.FormEvent) {
    e.preventDefault();
    let p = valor.trim();
    if (!p) return;
    setErro(""); setD(null); setCarregando(true);
    try {
      const selo = /^DEN-/i.test(p) ? null : await api<Verificacao>(`/api/verificar/${encodeURIComponent(p)}`);
      if (selo) p = selo.protocolo;
      const denuncia = await api<Denuncia>(`/api/denuncias/${encodeURIComponent(p)}`);
      setD(selo ? { ...denuncia, integridade: selo } : denuncia);
    } catch {
      setErro("Não encontramos esse protocolo ou código.");
    } finally {
      setCarregando(false);
    }
  }

  return (
    <Modal titulo="Consultar denúncia" onFechar={onFechar}>
      <form onSubmit={consultar} className="flex gap-2">
        <input autoFocus value={valor} onChange={(e) => setValor(e.target.value)} placeholder="DEN-2026-0001 ou A1B2-C3D4-E5F6"
          className="min-w-0 flex-1 rounded-xl border border-slate-300 px-3 py-2 text-base outline-none focus:border-teal-600" />
        <button disabled={carregando} className="rounded-xl bg-teal-700 px-4 font-semibold text-white disabled:opacity-50">
          {carregando ? "…" : "Consultar"}
        </button>
      </form>
      <p className="mt-2 text-xs text-slate-500">Com o código de 12 dígitos qualquer pessoa confere se a denúncia continua igual ao que foi enviado.</p>
      {erro && <p className="mt-3 text-sm text-red-700">{erro}</p>}
      {d && <div className="mt-4 flex justify-center"><ComprovanteCard d={d} /></div>}
    </Modal>
  );
}
