export const hora = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";

const esc = (s: string) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

/** Formatação estilo WhatsApp (*negrito*, _itálico_) para as falas do atendente. Escapa HTML antes. */
export function whats(t: string): string {
  return esc(t)
    .replace(/\*([^*\n]+)\*/g, "<b>$1</b>")
    .replace(/(^|\s)_([^_\n]+)_(?=\s|$|[.,!?])/g, "$1<i>$2</i>")
    .replace(/\n/g, "<br>");
}

/** Markdown simples para o orquestrador. Escapa HTML antes. */
export function md(t: string): string {
  let h = esc(t)
    .replace(/^### (.*)$/gm, "<h3>$1</h3>").replace(/^## (.*)$/gm, "<h2>$1</h2>").replace(/^# (.*)$/gm, "<h1>$1</h1>")
    .replace(/^---$/gm, "<hr class='my-2 border-slate-200'>")
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|[^*])\*(?!\s)(.+?)\*/g, "$1<i>$2</i>").replace(/`([^`]+)`/g, "<code>$1</code>");
  h = h.replace(/(?:^|\n)((?:\s*[-*] .*(?:\n|$))+)/g, (_m, b: string) =>
    "\n<ul>" + b.trim().split("\n").map((l) => "<li>" + l.replace(/^\s*[-*] /, "") + "</li>").join("") + "</ul>");
  h = h.replace(/(?:^|\n)((?:\s*\d+\. .*(?:\n|$))+)/g, (_m, b: string) =>
    "\n<ol>" + b.trim().split("\n").map((l) => "<li>" + l.replace(/^\s*\d+\. /, "") + "</li>").join("") + "</ol>");
  return h.replace(/\n{2,}/g, "<br>").replace(/\n/g, "<br>").replace(/<br>(<\/?(ul|ol|h\d|hr))/g, "$1").replace(/(<\/(ul|ol|h\d)>|<hr[^>]*>)<br>/g, "$1");
}

export const corUrgencia: Record<string, string> = {
  "CRÍTICO": "bg-red-600", "ALTO": "bg-orange-600", "MÉDIO": "bg-amber-600", "BAIXO": "bg-green-700",
};

export const nomeStatus: Record<string, string> = {
  aguardando_gestor: "aguardando gestor", encaminhada: "encaminhada", processando: "processando", erro: "erro",
};

export const nomeAcao: Record<string, string> = {
  analise_recebida: "Analisou o material", reclassificacao: "Reclassificou a secretaria",
  revisao_encaminhamento: "Revisou o encaminhamento", pedido_revisao_humana: "Pediu decisão do gestor",
  encaminhamento_automatico: "Encaminhou automaticamente", denuncia_recebida: "Denúncia recebida",
  decisao_humana_confirmar: "Gestor confirmou", decisao_humana_reencaminhar: "Gestor reencaminhou",
  erro_triagem: "Erro na triagem", sanitizacao: "Sanitizou dados pessoais e metadados",
  registro_selado: "Selou o registro (SHA-256 + HMAC)", pii_mascarada_saida_ia: "Mascarou dado pessoal na saída da IA",
};
