import { useState } from "react";
import { auth, postJson } from "../services/api";
import Modal from "./Modal";

export default function LoginModal({ onFechar, onEntrou }: { onFechar: () => void; onEntrou: () => void }) {
  const [usuario, setUsuario] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(false);

  async function entrar(e: React.FormEvent) {
    e.preventDefault();
    setErro(""); setCarregando(true);
    try {
      const r = await postJson<{ access_token: string; usuario: string }>("/api/auth/login", { usuario, senha });
      auth.salvar(r.access_token, r.usuario);
      onEntrou();
    } catch {
      setErro("Usuário ou senha inválidos.");
    } finally {
      setCarregando(false);
    }
  }

  return (
    <Modal titulo="Área do Gestor" onFechar={onFechar}>
      <form onSubmit={entrar} className="space-y-3">
        <input autoFocus value={usuario} onChange={(e) => setUsuario(e.target.value)} placeholder="Usuário" autoComplete="username"
          className="w-full rounded-xl border border-slate-300 px-3 py-2 text-base outline-none focus:border-teal-600" />
        <input type="password" value={senha} onChange={(e) => setSenha(e.target.value)} placeholder="Senha" autoComplete="current-password"
          className="w-full rounded-xl border border-slate-300 px-3 py-2 text-base outline-none focus:border-teal-600" />
        {erro && <p className="text-sm text-red-700">{erro}</p>}
        <button disabled={carregando || !usuario || !senha} className="w-full rounded-xl bg-navy-900 py-2.5 font-semibold text-white disabled:opacity-50">
          {carregando ? "Entrando…" : "Entrar"}
        </button>
      </form>
    </Modal>
  );
}
