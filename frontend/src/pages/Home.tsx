import { Link, useNavigate } from "react-router-dom";
import { auth } from "../services/api";

const Icone = ({ nome }: { nome: "chat" | "shield" | "route" | "check" | "file" | "clock" }) => {
  const paths = {
    chat: <><path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z"/><path d="M8 9h8M8 13h5"/></>,
    shield: <><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></>,
    route: <><circle cx="6" cy="19" r="2"/><circle cx="18" cy="5" r="2"/><path d="M8 19h2a3 3 0 0 0 3-3V8a3 3 0 0 1 3-3"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    file: <><path d="M6 2h8l4 4v16H6z"/><path d="M14 2v5h5M9 12h6M9 16h6"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  };
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="h-6 w-6" aria-hidden="true">{paths[nome]}</svg>;
};

const etapas = [
  ["Conte o que aconteceu", "Converse com o atendente e envie texto, foto, áudio ou sua localização."],
  ["A triagem encontra o destino", "Agentes analisam os fatos, a urgência e encaminham para a área responsável."],
  ["Acompanhe pelo protocolo", "Você recebe um comprovante digital para consultar o andamento e a integridade do registro."],
];

export default function Home() {
  const navigate = useNavigate();
  const abrirGestor = () => navigate(auth.logado() ? "/painel" : "/denunciar?login=1");

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-white/10 bg-navy-900 text-white">
        <div className="mx-auto flex max-w-7xl items-center gap-4 px-5 py-4">
          <Link to="/" className="flex items-center gap-3" aria-label="Fala Aí — página inicial">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-teal-400 font-black text-navy-900">FA</span>
            <span className="flex flex-col"><b className="leading-tight">Fala Aí</b><small className="text-xs text-slate-300">Ouvidoria Inteligente</small></span>
          </Link>
          <nav className="ml-auto hidden items-center gap-7 text-sm text-slate-300 md:flex" aria-label="Navegação principal">
            <a href="#como-funciona" className="hover:text-white">Como funciona</a>
            <a href="#seguranca" className="hover:text-white">Privacidade e segurança</a>
            <Link to="/denunciar" className="hover:text-white">Consultar protocolo</Link>
          </nav>
          <button onClick={abrirGestor} className="ml-2 rounded-lg border border-white/20 px-3 py-2 text-sm font-semibold hover:bg-white/10">Acesso do gestor</button>
        </div>
      </header>

      <main>
        <section className="relative overflow-hidden bg-navy-900 text-white">
          <div className="absolute inset-0 opacity-40" aria-hidden="true">
            <div className="absolute -right-32 top-16 h-96 w-96 rounded-full bg-teal-400/20 blur-3xl" />
            <div className="absolute -left-24 bottom-0 h-72 w-72 rounded-full bg-blue-500/20 blur-3xl" />
          </div>
          <div className="relative mx-auto grid max-w-7xl items-center gap-12 px-5 py-16 md:py-24 lg:grid-cols-[1.05fr_.95fr] lg:py-28">
            <div>
              <span className="inline-flex items-center gap-2 rounded-full border border-teal-300/30 bg-teal-300/10 px-3 py-1.5 text-sm font-semibold text-teal-200">
                <span className="h-2 w-2 rounded-full bg-teal-300" /> Canal digital de atendimento municipal
              </span>
              <h1 className="mt-6 max-w-3xl text-4xl font-black leading-[1.08] tracking-tight sm:text-5xl lg:text-6xl">Sua voz encontra o caminho certo.</h1>
              <p className="mt-6 max-w-2xl text-lg leading-8 text-slate-300">Relate problemas da cidade de forma simples. O Fala Aí organiza as informações, protege seus dados e encaminha a manifestação para quem pode agir.</p>
              <div className="mt-8 flex flex-col gap-3 sm:flex-row">
                <Link to="/denunciar" className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-teal-400 px-6 py-3 font-bold text-navy-900 shadow-lg shadow-teal-950/20 hover:bg-teal-300"><Icone nome="chat" />Fazer uma manifestação</Link>
                <Link to="/denunciar" className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border border-white/20 bg-white/5 px-6 py-3 font-semibold hover:bg-white/10"><Icone nome="file" />Consultar protocolo</Link>
              </div>
              <p className="mt-5 flex items-center gap-2 text-sm text-slate-400"><Icone nome="shield" /> Você pode usar o serviço de forma anônima.</p>
            </div>

            <div className="relative mx-auto w-full max-w-lg" aria-label="Exemplo do atendimento digital">
              <div className="rounded-3xl border border-white/15 bg-white p-3 shadow-2xl shadow-black/30">
                <div className="rounded-2xl bg-slate-50 p-5 text-slate-900">
                  <div className="flex items-center gap-3 border-b border-slate-200 pb-4">
                    <span className="flex h-10 w-10 items-center justify-center rounded-full bg-teal-600 font-bold text-white">FA</span>
                    <div><b className="block text-sm">Assistente da Ouvidoria</b><span className="flex items-center gap-1.5 text-xs text-emerald-700"><i className="h-2 w-2 rounded-full bg-emerald-500" />Disponível agora</span></div>
                  </div>
                  <div className="space-y-4 py-5 text-sm leading-6">
                    <div className="max-w-[88%] rounded-2xl rounded-tl-sm border border-slate-200 bg-white p-3 shadow-sm">Olá! Conte com suas palavras o que está acontecendo. Você também pode enviar uma foto ou áudio.</div>
                    <div className="ml-auto max-w-[82%] rounded-2xl rounded-tr-sm bg-teal-700 p-3 text-white">Há um bueiro aberto perto da escola do bairro e a rua está alagando.</div>
                    <div className="max-w-[88%] rounded-2xl rounded-tl-sm border border-slate-200 bg-white p-3 shadow-sm">Entendi. Para localizar a equipe responsável, pode informar o endereço ou enviar sua localização?</div>
                  </div>
                  <div className="flex items-center gap-2 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-400"><span className="flex-1">Escreva sua mensagem...</span><span className="text-lg">◉</span><span className="flex h-8 w-8 items-center justify-center rounded-full bg-teal-700 text-white">›</span></div>
                </div>
              </div>
              <div className="absolute -bottom-5 -left-5 hidden items-center gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700 shadow-xl sm:flex"><span className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-50 text-emerald-700"><Icone nome="check" /></span><span><b className="block">Registro protegido</b><small className="text-slate-500">Comprovante verificável</small></span></div>
            </div>
          </div>
        </section>

        <section id="como-funciona" className="scroll-mt-20 bg-white py-20">
          <div className="mx-auto max-w-7xl px-5">
            <div className="max-w-2xl"><span className="text-sm font-bold uppercase tracking-widest text-teal-700">Atendimento guiado</span><h2 className="mt-3 text-3xl font-black tracking-tight text-navy-900 sm:text-4xl">Você relata. O sistema organiza. A prefeitura acompanha.</h2><p className="mt-4 leading-7 text-slate-600">Não é necessário saber qual secretaria atende o problema. O fluxo coleta as informações essenciais e direciona o caso.</p></div>
            <div className="mt-12 grid gap-5 md:grid-cols-3">
              {etapas.map(([titulo, texto], i) => <article key={titulo} className="relative rounded-2xl border border-slate-200 bg-slate-50 p-6"><span className="mb-6 flex h-11 w-11 items-center justify-center rounded-xl bg-navy-900 text-lg font-black text-white">{i + 1}</span><h3 className="text-lg font-bold text-navy-900">{titulo}</h3><p className="mt-3 leading-7 text-slate-600">{texto}</p>{i < 2 && <span className="absolute -right-3 top-10 z-10 hidden h-px w-6 bg-slate-300 md:block" />}</article>)}
            </div>
          </div>
        </section>

        <section id="seguranca" className="scroll-mt-20 border-y border-slate-200 bg-slate-100 py-20">
          <div className="mx-auto grid max-w-7xl gap-12 px-5 lg:grid-cols-[.8fr_1.2fr] lg:items-center">
            <div><span className="text-sm font-bold uppercase tracking-widest text-teal-700">Confiança desde o envio</span><h2 className="mt-3 text-3xl font-black tracking-tight text-navy-900 sm:text-4xl">Privacidade, integridade e decisão humana.</h2><p className="mt-5 leading-7 text-slate-600">O uso de inteligência artificial auxilia a triagem, mas casos críticos, inconsistentes ou de baixa confiança ficam sujeitos à revisão do gestor.</p></div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-2xl border border-slate-200 bg-white p-5"><span className="flex h-11 w-11 items-center justify-center rounded-xl bg-teal-50 text-teal-700"><Icone nome="shield" /></span><h3 className="mt-4 font-bold text-navy-900">Proteção de dados</h3><p className="mt-2 text-sm leading-6 text-slate-600">CPF, telefone, e-mail e placas no relato são mascarados antes da análise automatizada.</p></div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5"><span className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-blue-700"><Icone nome="file" /></span><h3 className="mt-4 font-bold text-navy-900">Comprovante digital</h3><p className="mt-2 text-sm leading-6 text-slate-600">Cada manifestação recebe protocolo e código para verificação da integridade do registro.</p></div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5"><span className="flex h-11 w-11 items-center justify-center rounded-xl bg-amber-50 text-amber-700"><Icone nome="route" /></span><h3 className="mt-4 font-bold text-navy-900">Encaminhamento inteligente</h3><p className="mt-2 text-sm leading-6 text-slate-600">A secretaria responsável é definida a partir dos fatos, sem depender do conhecimento do cidadão.</p></div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5"><span className="flex h-11 w-11 items-center justify-center rounded-xl bg-violet-50 text-violet-700"><Icone nome="clock" /></span><h3 className="mt-4 font-bold text-navy-900">Trilha de decisões</h3><p className="mt-2 text-sm leading-6 text-slate-600">Análises, encaminhamentos e decisões do gestor ficam registrados para consulta.</p></div>
            </div>
          </div>
        </section>

        <section className="bg-white py-20">
          <div className="mx-auto max-w-7xl px-5">
            <div className="grid overflow-hidden rounded-3xl bg-navy-900 text-white lg:grid-cols-[1fr_auto] lg:items-center">
              <div className="p-8 sm:p-12"><span className="text-sm font-bold uppercase tracking-widest text-teal-300">Canal oficial de escuta</span><h2 className="mt-3 text-3xl font-black tracking-tight sm:text-4xl">Tem algo acontecendo na sua rua ou no seu bairro?</h2><p className="mt-4 max-w-2xl leading-7 text-slate-300">Inicie uma conversa, envie as informações que tiver e receba um protocolo para acompanhar.</p></div>
              <div className="px-8 pb-8 sm:px-12 lg:pb-0 lg:pl-0"><Link to="/denunciar" className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-teal-400 px-6 py-3 font-bold text-navy-900 hover:bg-teal-300 sm:w-auto"><Icone nome="chat" />Iniciar atendimento</Link></div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-200 bg-slate-50">
        <div className="mx-auto flex max-w-7xl flex-col gap-5 px-5 py-8 text-sm text-slate-600 sm:flex-row sm:items-center">
          <div className="flex items-center gap-3"><span className="flex h-9 w-9 items-center justify-center rounded-lg bg-navy-900 text-xs font-black text-white">FA</span><span><b className="block text-navy-900">Fala Aí</b><small>Ouvidoria Inteligente</small></span></div>
          <p className="sm:ml-auto">Atendimento digital para manifestações municipais.</p>
          <button onClick={abrirGestor} className="text-left font-semibold text-navy-900 hover:text-teal-700">Acesso do gestor</button>
        </div>
      </footer>
    </div>
  );
}
