import { useId, useState } from "react";
import { api, ErroApi } from "../services/api";
import type { Denuncia, Verificacao } from "../types/ouvidoria";
import ComprovanteCard from "./ComprovanteCard";
import Modal from "./Modal";

export default function ConsultaModal({ onFechar, modo = "protocolo" }: {
  onFechar: () => void;
  modo?: "protocolo" | "selo";
}) {
  const campo = useId();
  const [valor, setValor] = useState("");
  const [d, setD] = useState<Denuncia | null>(null);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(false);

  async function consultar(e: React.FormEvent) {
    e.preventDefault();
    const consulta = valor.trim().toUpperCase();
    if (!consulta || carregando) return;
    const codigo = consulta.replace(/-/g, "");
    const protocolo = /^DEN-\d{4}-\d+$/.test(consulta);
    setD(null);
    if ((modo === "selo" || !protocolo) && !/^[\dA-F]{12}$/.test(codigo)) {
      setErro(modo === "selo" ? "Informe o código de 12 caracteres do comprovante."
        : "Informe um protocolo como DEN-2026-0001 ou um código de verificação de 12 caracteres.");
      return;
    }
    setErro(""); setD(null); setCarregando(true);
    try {
      const selo = protocolo ? null : await api<Verificacao>(`/api/verificar/${encodeURIComponent(codigo)}`);
      const id = selo?.protocolo ?? consulta;
      const denuncia = await api<Denuncia>(`/api/denuncias/${encodeURIComponent(id)}`);
      setD(selo ? { ...denuncia, integridade: selo } : denuncia);
    } catch (erro) {
      setErro(erro instanceof ErroApi && erro.status === 404
        ? "Não encontramos esse protocolo ou código. Confira o comprovante e tente novamente."
        : "A consulta está indisponível agora. Tente novamente em instantes.");
    } finally {
      setCarregando(false);
    }
  }

  return (
    <Modal titulo={modo === "selo" ? "Verificar um selo" : "Consultar protocolo"} onFechar={onFechar}>
      <form onSubmit={consultar} className="fa-consulta-form" aria-busy={carregando}>
        <label htmlFor={campo}>{modo === "selo" ? "Código de verificação" : "Protocolo ou código de verificação"}</label>
        <div className="fa-consulta-controls">
          <input id={campo} data-foco-inicial value={valor} onChange={(e) => setValor(e.target.value)}
            placeholder={modo === "selo" ? "A1B2-C3D4-E5F6" : "DEN-2026-0001"}
            maxLength={32} required aria-invalid={Boolean(erro)} aria-describedby={campo + "-estado"} />
          <button type="submit" disabled={carregando} className="fa-button fa-button-primary">
            {carregando ? "Consultando…" : modo === "selo" ? "Verificar" : "Consultar"}
          </button>
        </div>
      </form>
      <p id={campo + "-estado"} role="status" className={erro ? "fa-consulta-status text-urgencia" : "fa-consulta-status"}>
        {erro || (carregando ? "Consultando o registro…" : d ? "Registro encontrado." : "Use o número que aparece no seu comprovante.")}
      </p>
      {d && <div className="mt-4 flex justify-center"><ComprovanteCard d={d} /></div>}
    </Modal>
  );
}
