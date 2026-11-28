import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import AudioRecorder from "../components/AudioRecorder";
import ChatBubble, { type MensagemChat } from "../components/ChatBubble";
import ConsultaModal from "../components/ConsultaModal";
import Icone from "../components/Icone";
import LoginModal from "../components/LoginModal";
import { api, novoSessionId, postJson } from "../services/api";
import type { RespostaAtendente } from "../types/ouvidoria";

const CHAVE_SESSAO = "falaai.session";
const hora = new Date().toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo", hour: "numeric", hour12: false });
const h = parseInt(hora, 10);
const SAUDACAO = h >= 5 && h < 12 ? "Bom dia" : h >= 12 && h < 18 ? "Boa tarde" : "Boa noite";
const BOAS_VINDAS = `${SAUDACAO}! 😊 Aqui é a assistente virtual do *Fala Aí*, a ouvidoria da prefeitura.\nCom quem eu falo? E *como posso te ajudar hoje?*\n_Pode escrever, mandar foto ou áudio. Para cancelar, digite #sair._`;

function sessaoAtual(): string {
  try {
    let s = localStorage.getItem(CHAVE_SESSAO);
    if (!s) { s = novoSessionId(); localStorage.setItem(CHAVE_SESSAO, s); }
    return s;
  } catch { return novoSessionId(); }
}

const id = () => Math.random().toString(36).slice(2);
const inicial = (): MensagemChat[] => [{ id: id(), autor: "agente", texto: BOAS_VINDAS }];

export default function CidadaoChat() {
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const [sessao, setSessao] = useState(sessaoAtual);
  const [msgs, setMsgs] = useState<MensagemChat[]>(inicial);
  const [texto, setTexto] = useState("");
  const [foto, setFoto] = useState<File | null>(null);
  const [previa, setPrevia] = useState<string | null>(null);
  const [audioAnexo, setAudio] = useState<File | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [consulta, setConsulta] = useState(false);
  const [login, setLogin] = useState(params.get("login") === "1");
  const fim = useRef<HTMLDivElement>(null);
  const inputFoto = useRef<HTMLInputElement>(null);

  // rolagem suave até a última mensagem, depois que o novo balão termina de aparecer
  useEffect(() => {
    const t = window.setTimeout(() => fim.current?.scrollIntoView({ behavior: "smooth", block: "end" }), 60);
    return () => window.clearTimeout(t);
  }, [msgs, ocupado]);
  useEffect(() => () => { if (previa) URL.revokeObjectURL(previa); }, [previa]);

  function escolherFoto(f: File | undefined) {
    if (!f) return;
    setFoto(f);
    setPrevia(URL.createObjectURL(f));
  }

  function enviarLocalizacao() {
    if (ocupado) return;
    if (!navigator.geolocation) {
      setMsgs((m) => [...m, { id: id(), autor: "agente", texto: "Seu aparelho não permite enviar a localização. Pode *digitar o endereço*? (rua, número ou ponto de referência, e bairro)" }]);
      return;
    }
    setOcupado(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => { setOcupado(false); enviar("", { lat: pos.coords.latitude, lon: pos.coords.longitude }); },
      () => {
        setOcupado(false);
        setMsgs((m) => [...m, { id: id(), autor: "agente", texto: "Não consegui pegar a localização (talvez a permissão tenha sido negada). Pode *digitar o endereço*? (rua, número ou ponto de referência, e bairro)" }]);
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 },
    );
  }

  async function enviar(textoForcado?: string, local?: { lat: number; lon: number }, audioDireto?: File) {
    const t = (textoForcado ?? texto).trim();
    const audio = audioDireto ?? audioAnexo;
    if (ocupado || (!t && !foto && !audio && !local)) return;
    const fd = new FormData();
    fd.set("session_id", sessao);
    fd.set("mensagem", t);
    if (local) { fd.set("lat", String(local.lat)); fd.set("lon", String(local.lon)); }
    if (foto) fd.set("imagem", foto);
    if (audio) fd.set("audio", audio);
    setMsgs((m) => [...m, { id: id(), autor: "cidadao", texto: local ? "📍 Localização enviada" : t, anexos: foto || audio ? { foto: previa ?? undefined, audio: !!audio } : undefined }]);
    setTexto(""); setFoto(null); setPrevia(null); setAudio(null);
    setOcupado(true);
    try {
      const r = await api<RespostaAtendente>("/api/cidadao/chat", { method: "POST", body: fd });
      // com comprovante, o cartão mostra os dados; o balão fica só com o aviso de e-mail e a pergunta final
      const textoFinal = r.denuncia
        ? r.resposta.split("\n").filter((l) => /^(📧|📝)|Posso ajudar/.test(l)).join("\n")
        : r.resposta;
      setMsgs((m) => [...m, { id: id(), autor: "agente", texto: textoFinal, opcoes: r.opcoes_rapidas, denuncia: r.denuncia }]);
      if (r.status === "encerrada" || t.toLowerCase() === "#sair" || t.toLowerCase() === "#cancelar") {
        // encerrar é encerrar: despede, limpa a conversa e volta para a página inicial
        novaConversa(false);
        window.setTimeout(() => nav("/"), 2500);
      }
    } catch (e) {
      setMsgs((m) => [...m, { id: id(), autor: "agente", texto: `Tive um problema para processar: ${(e as Error).message}. Pode tentar de novo?` }]);
    } finally {
      setOcupado(false);
    }
  }

  function novaConversa(limparTela = true) {
    postJson("/api/cidadao/chat/reset", { session_id: sessao }).catch(() => undefined);
    const s = novoSessionId();
    try { localStorage.setItem(CHAVE_SESSAO, s); } catch { /* sem storage */ }
    setSessao(s);
    if (limparTela) setMsgs(inicial());
  }

  function opcao(o: string) {
    if (o === "Fazer nova denúncia" || o === "Fazer outra denúncia") { novaConversa(); return; }
    if (o.includes("localização")) { enviarLocalizacao(); return; }
    enviar(o);
  }

  return (
    <div className="flex h-[100dvh] flex-col bg-papel">
      <header className="shrink-0 bg-navy-900 text-white shadow">
        <div className="mx-auto flex max-w-3xl items-center gap-3 px-4 py-3">
          <button onClick={() => nav("/")} aria-label="Voltar para a página inicial" title="Página inicial"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white/10 text-lg hover:bg-white/20">‹</button>
          <img src="/marca/fala-ai-icone.svg" width="40" height="40" alt="" />
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-base font-bold leading-tight">Fala Aí · Ouvidoria Inteligente</h1>
            <p className="flex items-center gap-1.5 text-xs text-emerald-300"><span className="h-2 w-2 rounded-full bg-emerald-400" />Agente Online</p>
          </div>
          <button onClick={() => setConsulta(true)} className="flex items-center gap-1 rounded-lg bg-white/10 px-2.5 py-1.5 text-xs font-medium transition hover:bg-white/20 sm:text-sm"><Icone nome="search" className="!text-[20px]" />Consultar protocolo</button>
        </div>
      </header>

      <main className="flex-1 overflow-y-auto scroll-smooth">
        <div className="mx-auto flex max-w-3xl flex-col gap-4 px-4 py-5">
          <p className="mx-auto rounded-full bg-white px-3 py-1 text-center text-[11px] text-slate-500 shadow-sm">
            🔒 CPF, telefone, e-mail e placas são mascarados antes de chegar à IA · GPS da foto é removido
          </p>
          {msgs.map((m, i) => (
            <ChatBubble key={m.id} m={m} ultima={i === msgs.length - 1} ocupado={ocupado} onOpcao={opcao} onNova={() => novaConversa()} />
          ))}
          {ocupado && (
            <div className="flex items-center gap-2 self-start rounded-2xl border border-slate-200 bg-white px-4 py-2.5 text-sm text-slate-600 shadow-sm">
              <span className="flex gap-1"><span className="h-2 w-2 animate-bounce rounded-full bg-teal-600" /><span className="h-2 w-2 animate-bounce rounded-full bg-teal-600 [animation-delay:150ms]" /><span className="h-2 w-2 animate-bounce rounded-full bg-teal-600 [animation-delay:300ms]" /></span>
              Agente analisando...
            </div>
          )}
          <div ref={fim} />
        </div>
      </main>

      <footer className="shrink-0 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)]">
        <div className="mx-auto max-w-3xl px-3 py-2">
          {(previa || audioAnexo) && (
            <div className="mb-2 flex items-center gap-3">
              {previa && (
                <div className="relative">
                  <img src={previa} alt="Prévia da foto" className="h-16 w-16 rounded-lg object-cover" />
                  <button onClick={() => { setFoto(null); setPrevia(null); }} aria-label="Remover foto" className="absolute -right-2 -top-2 h-6 w-6 rounded-full bg-slate-800 text-xs text-white">×</button>
                </div>
              )}
              {audioAnexo && (
                <span className="flex items-center gap-2 rounded-full bg-teal-50 px-3 py-1 text-sm text-teal-800">
                  🎙️ Áudio pronto ({Math.max(1, Math.round(audioAnexo.size / 1024))} KB)
                  <button onClick={() => setAudio(null)} aria-label="Remover áudio" className="font-bold">×</button>
                </span>
              )}
            </div>
          )}
          <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); enviar(); }}>
            <button type="button" onClick={() => inputFoto.current?.click()} disabled={ocupado} aria-label="Anexar foto"
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xl hover:bg-slate-200 disabled:opacity-40"><Icone nome="photo_camera" className="text-slate-700" /></button>
            <button type="button" onClick={enviarLocalizacao} disabled={ocupado} aria-label="Enviar minha localização" title="Enviar minha localização"
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xl hover:bg-slate-200 disabled:opacity-40"><Icone nome="location_on" className="text-slate-700" /></button>
            <input ref={inputFoto} type="file" accept="image/*" className="hidden" onChange={(e) => { escolherFoto(e.target.files?.[0]); e.target.value = ""; }} />
            <textarea value={texto} onChange={(e) => setTexto(e.target.value)} rows={1} placeholder="Escreva sua mensagem…"
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); enviar(); } }}
              className="max-h-32 min-h-[44px] flex-1 resize-none rounded-2xl border border-slate-300 bg-slate-50 px-4 py-2.5 text-base outline-none focus:border-teal-600" />
            <AudioRecorder desabilitado={ocupado} onGravado={(f) => enviar(undefined, undefined, f)} />
            <button disabled={ocupado || (!texto.trim() && !foto && !audioAnexo)} aria-label="Enviar"
              className="flex h-12 w-12 shrink-0 items-center justify-center rounded-controle bg-terracota text-lg text-superficie hover:bg-terracota-hover disabled:opacity-40"><Icone nome="send" /></button>
          </form>
        </div>
      </footer>

      {consulta && <ConsultaModal onFechar={() => setConsulta(false)} />}
      {login && (
        <LoginModal onFechar={() => { setLogin(false); if (params.has("login")) setParams({}); }}
          onEntrou={() => { setLogin(false); nav("/painel"); }} />
      )}
    </div>
  );
}
