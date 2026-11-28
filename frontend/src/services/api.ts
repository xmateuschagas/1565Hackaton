const CHAVE_TOKEN = "falaai.token";
const CHAVE_USUARIO = "falaai.usuario";

function ler(chave: string): string | null {
  try { return localStorage.getItem(chave); } catch { return null; }
}
function gravar(chave: string, valor: string | null) {
  try { valor === null ? localStorage.removeItem(chave) : localStorage.setItem(chave, valor); } catch { /* modo privado */ }
}

export const auth = {
  token: () => ler(CHAVE_TOKEN),
  usuario: () => ler(CHAVE_USUARIO),
  logado: () => !!ler(CHAVE_TOKEN),
  salvar: (token: string, usuario: string) => { gravar(CHAVE_TOKEN, token); gravar(CHAVE_USUARIO, usuario); },
  sair: () => { gravar(CHAVE_TOKEN, null); gravar(CHAVE_USUARIO, null); },
};

export class ErroApi extends Error {
  constructor(public status: number, message: string) { super(message); }
}

/** fetch que injeta o Bearer do gestor e, em 401, limpa o token e manda para o login. */
export async function api<T>(url: string, opts: RequestInit = {}): Promise<T> {
  const headers = new Headers(opts.headers);
  const token = auth.token();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (opts.body && !(opts.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const r = await fetch(url, { ...opts, headers });
  const corpo = await r.json().catch(() => ({}));
  if (r.status === 401 && !url.startsWith("/api/auth/")) {
    auth.sair();
    if (window.location.pathname.startsWith("/painel")) window.location.assign("/denunciar?login=1");
  }
  if (!r.ok) {
    const det = (corpo as { detail?: unknown }).detail;
    throw new ErroApi(r.status, typeof det === "string" ? det : r.statusText || "Erro na requisição");
  }
  return corpo as T;
}

export const postJson = <T,>(url: string, dados: unknown) => api<T>(url, { method: "POST", body: JSON.stringify(dados) });

/** URL de mídia protegida (img/audio não enviam header, então o token vai na query). */
export const urlMidia = (protocolo: string, tipo: "foto" | "audio") =>
  `/api/denuncias/${encodeURIComponent(protocolo)}/midia/${tipo}?token=${encodeURIComponent(auth.token() ?? "")}`;

export function novoSessionId(): string {
  const c = globalThis.crypto;
  if (c?.randomUUID) return c.randomUUID();
  return Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
}
