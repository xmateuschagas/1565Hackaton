import { hora } from "../services/formato";
import type { PassoLinhaTempo } from "../types/ouvidoria";

export default function LinhaDoTempo({ passos }: { passos: PassoLinhaTempo[] }) {
  return (
    <div className="mt-3 rounded-xl bg-white p-3">
      <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Acompanhe sua denúncia</div>
      <ol className="relative ml-2 border-l-2 border-slate-200">
        {passos.map((p, i) => (
          <li key={i} className="relative mb-3 pl-5 last:mb-0">
            <span className={`absolute -left-[9px] top-0.5 flex h-4 w-4 items-center justify-center rounded-full text-[10px] text-white ${
              p.estado === "feito" ? "bg-teal-600" : p.estado === "atual" ? "animate-pulse bg-amber-500" : "border-2 border-slate-300 bg-white"}`}>
              {p.estado === "feito" ? "✓" : ""}
            </span>
            <div className={`text-sm ${p.estado === "pendente" ? "text-slate-400" : p.estado === "atual" ? "font-semibold text-amber-800" : "text-slate-800"}`}>{p.titulo}</div>
            {p.quando ? <div className="text-xs text-slate-500">{hora(p.quando)}</div>
              : p.estado === "atual" ? <div className="text-xs text-amber-700">em andamento</div> : null}
          </li>
        ))}
      </ol>
    </div>
  );
}
