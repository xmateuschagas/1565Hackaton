const CHAVE_TOKEN = "falaai.token";
const CHAVE_USUARIO = "falaai.usuario";

function ler(chave: string): string | null {
  try { return sessionStorage.getItem(chave); } catch { return null; }
}
function gravar(chave: string, valor: string | null) {
  try { valor === null ? sessionStorage.removeItem(chave) : sessionStorage.setItem(chave, valor); } catch { /* modo privado */ }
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
async function requisitar(url: string, opts: RequestInit = {}): Promise<Response> {
  const headers = new Headers(opts.headers);
  const token = auth.token();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (opts.body && !(opts.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const r = await fetch(url, { ...opts, headers });
  if (r.status === 401 && !url.startsWith("/api/auth/")) {
    auth.sair();
    if (window.location.pathname.startsWith("/painel")) window.location.assign("/?login=1");
  }
  if (!r.ok) {
    const corpo = await r.json().catch(() => ({}));
    const det = (corpo as { detail?: unknown }).detail;
    throw new ErroApi(r.status, typeof det === "string" ? det : r.statusText || "Erro na requisição");
  }
  return r;
}

export async function api<T>(url: string, opts: RequestInit = {}): Promise<T> {
  return (await requisitar(url, opts)).json() as Promise<T>;
}

export const postJson = <T,>(url: string, dados: unknown) => api<T>(url, { method: "POST", body: JSON.stringify(dados) });

export async function baixarMidia(protocolo: string, tipo: "foto" | "audio", signal: AbortSignal) {
  return (await requisitar("/api/denuncias/" + encodeURIComponent(protocolo) + "/midia/" + tipo, { signal })).blob();
}

export function novoSessionId(): string {
  const c = globalThis.crypto;
  if (c?.randomUUID) return c.randomUUID();
  return Array.from(c.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
}
