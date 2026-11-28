import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import ConsultaModal from "../components/ConsultaModal";
import { auth } from "../services/api";
import "../styles/landing.css";

function canalWhatsApp(value: string | undefined) {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && ["wa.me", "api.whatsapp.com"].includes(url.hostname) ? url.href : null;
  } catch {
    return null;
  }
}

const whatsapp = canalWhatsApp(import.meta.env.VITE_WHATSAPP_URL);

export default function Home() {
  const [consulta, setConsulta] = useState<"protocolo" | "selo" | null>(null);
  const navigate = useNavigate();
  const abrirGestor = () => navigate(auth.logado() ? "/painel" : "/denunciar?login=1");
  return (
    <>
      {/* landing:start */}
      <div className="fa-site">
        <a className="fa-skip" href="#conteudo">Ir para o conteúdo</a>
        <header className="fa-header">
          <div className="fa-wrap fa-header-row">
            <a className="fa-brand" href="/" aria-label="Fala Aí, início">
              <img src="/marca/fala-ai.svg" width="149" height="41" alt="Fala Aí" />
              <span>Ouvidoria Inteligente</span>
            </a>
            <nav className="fa-nav" aria-label="Navegação principal">
              <a href="#como-funciona">Como funciona</a>
              <a href="#transparencia">Transparência</a>
            </nav>
            <button id="home-manager" className="fa-link-button" type="button" onClick={abrirGestor}>Área do gestor</button>
          </div>
        </header>

        <main id="conteudo">
          <section className="fa-hero" aria-labelledby="fa-hero-title">
            <div className="fa-wrap fa-hero-grid">
              <div className="fa-hero-copy">
                <h1 id="fa-hero-title">Conte o que aconteceu <em>na cidade.</em></h1>
                <p>Escreva, grave um áudio, envie uma foto ou indique o local. Você pode registrar sem se identificar e acompanhar o atendimento pelo protocolo.</p>
                <div className="fa-actions">
                  <Link id="start" className="fa-button fa-button-primary" to="/denunciar">Registrar relato</Link>
                  <button id="home-lookup" className="fa-button fa-button-outline" type="button" onClick={() => setConsulta("protocolo")}>Consultar protocolo</button>
                </div>
              </div>
              <aside className="fa-ticket" aria-label="Exemplo de comprovante de atendimento">
                <div className="fa-ticket-header"><span>Comprovante de atendimento</span><span>Exemplo</span></div>
                <div className="fa-ticket-body">
                  <span className="fa-protocolo">DEN-2026-0001</span>
                  <h2>Recebido pela ouvidoria</h2>
                  <p>Rua do Catete · Rio de Janeiro</p>
                  <div className="fa-ticket-next">
                    <strong>Próximo passo</strong>
                    <p>A equipe vai revisar o relato e confirmar quem deve atender.</p>
                  </div>
                </div>
                <p className="fa-ticket-foot">Guarde o protocolo para acompanhar o atendimento.</p>
              </aside>
            </div>
          </section>

          <section id="como-funciona" className="fa-section fa-steps-section" aria-labelledby="fa-steps-title">
            <div className="fa-wrap">
              <h2 id="fa-steps-title">Como funciona</h2>
              <ol className="fa-steps">
                <li><h3>Conte o que aconteceu</h3><p>Descreva o problema e indique onde foi. Se ajudar, anexe uma foto, um áudio ou a localização.</p></li>
                <li><h3>A ouvidoria analisa o relato</h3><p>Você pode enviar mesmo sem saber qual secretaria ou prestadora é responsável.</p></li>
                <li><h3>Acompanhe pelo protocolo</h3><p>Guarde o número para consultar o andamento, o encaminhamento e o próximo passo.</p></li>
              </ol>
            </div>
          </section>

          <section id="transparencia" className="fa-section fa-proof-section" aria-labelledby="fa-proof-title">
            <div className="fa-wrap fa-proof-grid">
              <div>
                <h2 id="fa-proof-title">Seu relato tem um registro verificável.</h2>
                <p>Ao enviar, você recebe um protocolo e um código de verificação. O código permite conferir se o conteúdo protegido pelo selo continua igual ao registrado.</p>
                <button id="home-seal" className="fa-button fa-button-outline" type="button" onClick={() => setConsulta("selo")}>Verificar um selo</button>
                <details id="privacidade" className="fa-detail">
                  <summary>Privacidade do relato</summary>
                  <p>No texto, o sistema mascara padrões de CPF, telefone e e-mail. Use anexos que ajudem a esclarecer o problema e evite expor dados pessoais de terceiros.</p>
                </details>
              </div>
              <div className="fa-seal" aria-label="Exemplo de verificação">
                <div className="fa-ticket-header"><span>Código de verificação</span><span>Exemplo</span></div>
                <div className="fa-seal-body">
                  <p className="fa-protocolo">A1B2-C3D4-E5F6</p>
                  <span className="fa-status fa-status-ok">Integridade verificada</span>
                  <details className="fa-detail">
                    <summary>Como a verificação funciona</summary>
                    <p>O sistema recalcula o selo e compara com o registro original. A consulta do selo e o andamento da manifestação são informações diferentes.</p>
                  </details>
                </div>
              </div>
            </div>
          </section>

          <section className="fa-section fa-channels-section" aria-labelledby="fa-channels-title">
            <div className="fa-wrap">
              <h2 id="fa-channels-title">Por onde você prefere falar?</h2>
              <div className="fa-channels">
                <article>
                  <h3>Pelo site</h3>
                  <p>Converse no navegador e guarde o protocolo ao terminar.</p>
                  <Link id="start-web" className="fa-button fa-button-primary" to="/denunciar">Começar pelo site</Link>
                </article>
                <article>
                  <h3>Pelo WhatsApp</h3>
                  {/* whatsapp:start */}
                  {whatsapp ? (
                    <>
                      <p>Abra a conversa no canal oficial e conte o que aconteceu por lá.</p>
                      <a className="fa-button fa-button-outline" href={whatsapp}>Abrir WhatsApp</a>
                    </>
                  ) : (
                    <p>O link será exibido quando o canal oficial estiver configurado.</p>
                  )}
                  {/* whatsapp:end */}
                </article>
              </div>
            </div>
          </section>

          <section className="fa-section fa-manager-section" aria-labelledby="fa-manager-title">
            <div className="fa-wrap fa-manager-grid">
              <div>
                <h2 id="fa-manager-title">Veja o que precisa de atenção primeiro.</h2>
                <p>Acompanhe os relatos, confira a triagem e revise os encaminhamentos. Quando um caso exige atenção urgente, o sistema sinaliza para a equipe gestora.</p>
                <button id="home-manager-panel" className="fa-button fa-button-paper" type="button" onClick={abrirGestor}>Acessar painel do gestor</button>
              </div>
              <aside className="fa-queue" aria-label="Exemplo de fila do gestor">
                <div className="fa-ticket-header"><span>Fila de atendimento</span><span>Exemplo</span></div>
                <div className="fa-queue-body">
                  <span className="fa-status fa-status-urgent">Requer atenção imediata</span>
                  <h3>Buraco junto ao ponto de ônibus</h3>
                  <dl><div><dt>Situação</dt><dd>Aguardando revisão</dd></div><div><dt>Próximo responsável</dt><dd>Equipe gestora</dd></div></dl>
                </div>
              </aside>
            </div>
          </section>
        </main>

        <footer className="fa-footer">
          <div className="fa-wrap fa-footer-row">
            <div><strong>Fala Aí · Ouvidoria Inteligente</strong><span>Rio de Janeiro</span></div>
            <nav aria-label="Links do rodapé">
              <a href="#privacidade">Privacidade</a>
              <a href="#acessibilidade">Acessibilidade</a>
              <button id="footer-lookup" className="fa-link-button" type="button" onClick={() => setConsulta("protocolo")}>Consultar protocolo</button>
              <button id="footer-manager" className="fa-link-button" type="button" onClick={abrirGestor}>Área do gestor</button>
            </nav>
            <div id="acessibilidade" className="fa-accessibility">
              <h2>Acessibilidade</h2>
              <p>Use Tab para navegar, Enter para abrir uma ação e Esc para fechar a consulta.</p>
            </div>
          </div>
        </footer>
      </div>
      {/* landing:end */}
      {consulta && <ConsultaModal modo={consulta} onFechar={() => setConsulta(null)} />}
    </>
  );
}
