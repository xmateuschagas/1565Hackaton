import { useEffect, useId, useRef, type ReactNode } from "react";

export default function Modal({ titulo, onFechar, children }: { titulo: string; onFechar: () => void; children: ReactNode }) {
  const dialogo = useRef<HTMLDialogElement>(null);
  const tituloId = useId();

  useEffect(() => {
    const elemento = dialogo.current;
    if (!elemento) return;
    const origem = document.activeElement;
    elemento.showModal();
    elemento.querySelector<HTMLElement>("[data-foco-inicial]")?.focus();
    return () => {
      elemento.close();
      if (origem instanceof HTMLElement && origem.isConnected) origem.focus();
    };
  }, []);

  return (
    <dialog ref={dialogo} aria-labelledby={tituloId} className="fa-modal"
      onCancel={(evento) => { evento.preventDefault(); onFechar(); }}>
      <div className="fa-modal-head">
        <h2 id={tituloId}>{titulo}</h2>
        <button type="button" onClick={onFechar} className="fa-button fa-button-outline">Fechar</button>
      </div>
      {children}
    </dialog>
  );
}
