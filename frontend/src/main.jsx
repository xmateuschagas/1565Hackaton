import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'

const api = async (url, options) => {
  const response = await fetch(url, options)
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.detail || response.statusText)
  return data
}

const formatDate = iso => iso ? new Date(iso).toLocaleString('pt-BR', {
  timeZone: 'America/Sao_Paulo', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit'
}) : ''

const labels = {
  aguardando_gestor: 'Aguardando gestor', encaminhada: 'Encaminhada', processando: 'Processando', erro: 'Erro',
}

function Icon({ name, size = 20 }) {
  const paths = {
    chat: <><path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z"/><path d="M8 9h8M8 13h5"/></>,
    file: <><path d="M6 2h8l4 4v16H6z"/><path d="M14 2v5h5M9 12h6M9 16h6"/></>,
    shield: <><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></>,
    send: <><path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/></>,
    user: <><circle cx="12" cy="8" r="4"/><path d="M4 22a8 8 0 0 1 16 0"/></>,
    building: <><path d="M3 21h18M6 21V7l6-4 6 4v14M9 10h1M14 10h1M9 14h1M14 14h1"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    search: <><circle cx="11" cy="11" r="8"/><path d="m21 21-4-4"/></>,
    refresh: <><path d="M20 11a8 8 0 1 0-2 5"/><path d="M20 4v7h-7"/></>,
    lock: <><rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></>,
    upload: <><path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 20h16"/></>,
    mic: <><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5"/></>,
  }
  return <svg className="icon" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>
}

function Status({ value }) {
  return <span className={`status status-${value}`}>{labels[value] || value}</span>
}

function Urgency({ value }) {
  return value ? <span className={`urgency urgency-${value}`}>{value}</span> : null
}

function Integrity({ data }) {
  const ok = data?.status_auditoria === 'INTEGRO'
  return <span className={`integrity ${ok ? 'ok' : 'bad'}`}><Icon name={ok ? 'shield' : 'clock'} size={15}/>{ok ? 'Íntegro' : 'Não verificado'}</span>
}

function Citizen({ spheres }) {
  const [result, setResult] = useState(null)
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const [identified, setIdentified] = useState(false)
  const [recording, setRecording] = useState(false)
  const [audio, setAudio] = useState(null)
  const recorder = useRef(null)

  const fetchProtocol = async value => {
    let protocol = value.trim()
    if (!protocol) return
    if (!/^DEN-/i.test(protocol)) protocol = (await api(`/api/verificar/${encodeURIComponent(protocol)}`)).protocolo
    setResult(await api(`/api/denuncias/${encodeURIComponent(protocol)}`))
  }

  const submit = async event => {
    event.preventDefault(); setLoading(true)
    try {
      const form = new FormData(event.currentTarget)
      const risk = form.get('risco_sn'); form.delete('risco_sn')
      form.set('risco_imediato', `${risk}${form.get('risco_detalhe') ? `: ${form.get('risco_detalhe')}` : ''}`)
      form.delete('risco_detalhe')
      if (!identified) form.delete('contato')
      if (audio && !form.get('audio')?.size) form.set('audio', audio, 'gravacao.webm')
      const response = await api('/api/denuncias', { method: 'POST', body: form })
      await fetchProtocol(response.protocolo)
      event.currentTarget.reset(); setAudio(null)
    } catch (error) { setResult({ error: error.message }) }
    finally { setLoading(false) }
  }

  const record = async () => {
    if (recording) { recorder.current.stop(); setRecording(false); return }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const chunks = []
      recorder.current = new MediaRecorder(stream)
      recorder.current.ondataavailable = e => chunks.push(e.data)
      recorder.current.onstop = () => { setAudio(new Blob(chunks, { type: recorder.current.mimeType })); stream.getTracks().forEach(t => t.stop()) }
      recorder.current.start(); setRecording(true)
    } catch { setAudio(null) }
  }

  return <div className="workspace citizen-workspace">
    <aside className="process-panel">
      <div className="panel-heading"><span className="eyebrow">Atendimento digital</span><h2>Nova manifestação</h2><p>Registre uma situação para análise da ouvidoria municipal.</p></div>
      <div className="steps">
        {['Identificação', 'Relato e evidências', 'Local e urgência', 'Protocolo e acompanhamento'].map((step, i) => <div className="step" key={step}><span>{i + 1}</span><div><b>{step}</b><small>{i === 3 ? 'Após o envio' : 'Preencha ao lado'}</small></div></div>)}
      </div>
      <div className="privacy-note"><Icon name="shield"/><div><b>Seus dados são protegidos</b><p>Dados pessoais são mascarados antes da análise por IA.</p></div></div>
    </aside>

    <main className="conversation-panel">
      <div className="conversation-header"><div className="agent-avatar"><Icon name="building"/></div><div><h1>Assistente da Ouvidoria</h1><p><span className="online-dot"/> Atendimento digital disponível</p></div></div>
      <div className="conversation-body">
        <div className="message assistant"><div className="message-label">OUVIDORIA MUNICIPAL</div><p>Olá! Vou ajudar você a registrar sua manifestação. Conte o que aconteceu e, se puder, envie fotos ou áudio como evidência.</p></div>
        <form className="intake-card" onSubmit={submit}>
          <section><div className="section-title"><span>1</span><div><h3>Como deseja registrar?</h3><p>Você pode permanecer anônimo.</p></div></div>
            <div className="choice-grid"><label className={!identified ? 'selected' : ''}><input type="radio" checked={!identified} onChange={() => setIdentified(false)}/><Icon name="lock"/><div><b>Anônimo</b><small>Não pediremos seus dados</small></div></label><label className={identified ? 'selected' : ''}><input type="radio" checked={identified} onChange={() => setIdentified(true)}/><Icon name="user"/><div><b>Quero retorno</b><small>Informe um contato</small></div></label></div>
            {identified && <input name="contato" placeholder="Telefone ou e-mail para retorno"/>}
          </section>
          <section><div className="section-title"><span>2</span><div><h3>Conte o que aconteceu</h3><p>Não se preocupe em escolher a área certa, nós conferimos.</p></div></div>
            <label className="field-label">Área relacionada</label><select name="esfera" required><option>Não sei</option>{spheres.map(s => <option key={s}>{s}</option>)}</select>
            <label className="field-label">Descrição da situação</label><textarea name="texto" placeholder="Descreva os fatos com suas palavras..."/>
            <div className="attachments"><label><Icon name="upload"/><span><b>Adicionar foto</b><small>JPG, PNG ou WEBP</small></span><input name="imagem" type="file" accept="image/*"/></label><button type="button" className={recording ? 'recording' : ''} onClick={record}><Icon name="mic"/><span><b>{recording ? 'Parar gravação' : audio ? 'Áudio gravado' : 'Gravar áudio'}</b><small>{audio ? 'Pronto para enviar' : 'Use o microfone'}</small></span></button></div>
          </section>
          <section><div className="section-title"><span>3</span><div><h3>Local e urgência</h3><p>Essas informações ajudam a priorizar o atendimento.</p></div></div>
            <div className="two-cols"><div><label className="field-label">Onde aconteceu?</label><input name="onde" placeholder="Rua, bairro ou referência"/></div><div><label className="field-label">Quando?</label><select name="quando"><option>Agora</option><option>Hoje mais cedo</option><option>Ontem</option><option>Há alguns dias</option><option>Acontece sempre</option></select></div></div>
            <label className="field-label">Há alguém em perigo agora?</label><div className="inline-fields"><label><input type="radio" name="risco_sn" value="Não" defaultChecked/> Não</label><label><input type="radio" name="risco_sn" value="Sim"/> Sim</label><input name="risco_detalhe" placeholder="Se sim, descreva brevemente"/></div>
          </section>
          <button className="primary-button" disabled={loading}><Icon name="send"/>{loading ? 'Analisando manifestação...' : 'Enviar manifestação'}</button>
        </form>
      </div>
    </main>

    <aside className="context-panel">
      <div className="context-header"><h2>Acompanhar protocolo</h2><p>Consulte uma manifestação já registrada.</p></div>
      <div className="search-box"><Icon name="search"/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Protocolo ou código"/><button onClick={() => fetchProtocol(query)}>Consultar</button></div>
      {!result && <div className="empty-state"><div><Icon name="file" size={28}/></div><h3>Nenhum protocolo selecionado</h3><p>Após enviar uma manifestação, o comprovante e a trilha de análise aparecerão aqui.</p></div>}
      {result?.error && <div className="error-box">{result.error}</div>}
      {result && !result.error && <ProtocolCard data={result}/>} 
    </aside>
  </div>
}

function ProtocolCard({ data, compact = false }) {
  const integrity = data.integridade || {}
  return <div className={`protocol-card ${compact ? 'compact' : ''}`}>
    <div className="protocol-top"><span className="eyebrow">Protocolo digital</span><Integrity data={integrity}/></div>
    <h2>{data.protocolo}</h2><p className="code">{integrity.codigo_verificacao}</p>
    <div className="protocol-meta"><div><small>Status</small><Status value={data.status}/></div><div><small>Urgência</small><Urgency value={data.nivel_urgencia}/></div></div>
    <div className="protocol-info"><small>Secretaria responsável</small><b>{data.esfera_final_roteada || 'Em análise'}</b><small>Resumo</small><p>{data.sintese_fatos || data.motivo_revisao_humana || 'Aguardando processamento.'}</p></div>
    {data.houve_reroteamento && <div className="reroute"><Icon name="refresh"/><span><b>Encaminhamento corrigido</b>De {data.esfera_informada_cidadao} para {data.esfera_final_roteada}</span></div>}
    {data.trilha?.length > 0 && <div className="timeline"><h3>Trilha de análise</h3>{data.trilha.map((event, index) => <div className="timeline-item" key={event.id || index}><span/><div><b>{event.agente}</b><p>{event.acao.replaceAll('_', ' ')}</p><small>{formatDate(event.criado_em)}</small></div></div>)}</div>}
  </div>
}

function Manager({ spheres }) {
  const [items, setItems] = useState([]), [pending, setPending] = useState([]), [plans, setPlans] = useState([])
  const [selected, setSelected] = useState(null), [messages, setMessages] = useState([]), [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false), [audit, setAudit] = useState(null)
  const load = async () => { const [all, pend, plan] = await Promise.all([api('/api/denuncias?horas=24'), api('/api/denuncias?status=aguardando_gestor'), api('/api/planos')]); setItems(all); setPending(pend); setPlans(plan) }
  useEffect(() => { load() }, [])
  const open = async protocol => setSelected(await api(`/api/denuncias/${protocol}`))
  const decide = async (protocol, action, sphere) => { await api(`/api/denuncias/${protocol}/decisao`, { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({ acao: action, esfera: sphere || null }) }); await load(); if (selected?.protocolo === protocol) open(protocol) }
  const ask = async text => { text = (text || question).trim(); if (!text) return; setQuestion(''); setMessages(m => [...m, { role:'user', text }]); setBusy(true); try { const history = messages.map(m => ({ role: m.role, text: m.text })); const response = await api('/api/chat', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ mensagem:text, historico:history }) }); setMessages(m => [...m, { role:'model', text:response.resposta, tools:response.ferramentas }]); if (response.ferramentas?.some(t => t.ferramenta === 'propor_plano_acao')) load() } catch(e) { setMessages(m => [...m, { role:'model', text:e.message, error:true }]) } finally { setBusy(false) } }
  const runAudit = async () => setAudit(await api('/api/auditoria'))

  return <div className="manager-layout">
    <aside className="manager-sidebar"><div className="sidebar-title"><span>GESTÃO</span><h2>Painel da Ouvidoria</h2></div><nav><button className="active"><Icon name="chat"/>Assistente gestor</button><button><Icon name="file"/>Manifestações <span>{items.length}</span></button><button><Icon name="clock"/>Pendências <span>{pending.length}</span></button><button><Icon name="shield"/>Auditoria</button></nav><div className="sidebar-footer"><div className="manager-avatar">GO</div><div><b>Gestor da Ouvidoria</b><small>Ambiente administrativo</small></div></div></aside>
    <section className="manager-main"><header><div><span className="eyebrow">Visão operacional</span><h1>Assistente de gestão pública</h1><p>Consulte manifestações, identifique prioridades e prepare planos de ação.</p></div><button className="outline-button" onClick={load}><Icon name="refresh"/>Atualizar dados</button></header>
      <div className="metrics"><div><span className="metric-icon blue"><Icon name="file"/></span><div><small>Últimas 24 horas</small><strong>{items.length}</strong></div></div><div><span className="metric-icon amber"><Icon name="clock"/></span><div><small>Aguardando decisão</small><strong>{pending.length}</strong></div></div><div><span className="metric-icon red"><Icon name="shield"/></span><div><small>Casos críticos</small><strong>{items.filter(i=>i.nivel_urgencia==='CRÍTICO').length}</strong></div></div><div><span className="metric-icon green"><Icon name="check"/></span><div><small>Planos aprovados</small><strong>{plans.filter(p=>p.status==='aprovado').length}</strong></div></div></div>
      <div className="manager-grid"><div className="chat-card"><div className="chat-card-head"><div className="agent-avatar"><Icon name="building"/></div><div><h2>Analista de Ouvidoria</h2><p><span className="online-dot"/> Conectado à base de manifestações</p></div></div><div className="chat-messages"><div className="message assistant"><div className="message-label">ASSISTENTE</div><p>Olá! Posso preparar um briefing, localizar casos críticos ou propor um plano de ação baseado nas manifestações registradas.</p></div>{messages.map((m,i)=><div key={i} className={`message ${m.role==='user'?'user':'assistant'} ${m.error?'error':''}`}><p>{m.text}</p>{m.tools?.length>0&&<small>{m.tools.length} consulta(s) à base realizadas</small>}</div>)}{busy&&<div className="message assistant typing">Consultando dados<span>•••</span></div>}</div><div className="quick-actions"><button onClick={()=>ask('Me dê o briefing das últimas 24h, ranqueado por criticidade, com um plano de ação.')}>Briefing das últimas 24h</button><button onClick={()=>ask('Quais casos estão esperando a minha decisão e por quê?')}>Pendências para decisão</button><button onClick={()=>ask('Quais denúncias foram reroteadas e por quê?')}>Analisar reroteamentos</button></div><form className="chat-input" onSubmit={e=>{e.preventDefault();ask()}}><textarea value={question} onChange={e=>setQuestion(e.target.value)} placeholder="Pergunte sobre as manifestações..."/><button disabled={busy}><Icon name="send"/></button></form></div>
        <div className="manager-right"><div className="list-card"><div className="list-card-head"><div><h2>Requer atenção</h2><p>Casos aguardando decisão humana</p></div><span>{pending.length}</span></div>{pending.length===0?<div className="small-empty"><Icon name="check"/><p>Nenhuma pendência no momento.</p></div>:pending.map(item=><div className="case-item" key={item.protocolo} onClick={()=>open(item.protocolo)}><div className="case-line"><b>{item.protocolo}</b><Urgency value={item.nivel_urgencia}/></div><p>{item.sintese_fatos}</p><small>{item.esfera_final_roteada} · {formatDate(item.criado_em)}</small><div className="case-actions"><button onClick={e=>{e.stopPropagation();decide(item.protocolo,'confirmar')}}>Confirmar</button><select onClick={e=>e.stopPropagation()} onChange={e=>decide(item.protocolo,'reencaminhar',e.target.value)} defaultValue=""><option value="" disabled>Reencaminhar</option>{spheres.map(s=><option key={s}>{s}</option>)}</select></div></div>)}</div>
          <div className="list-card"><div className="list-card-head"><div><h2>Integridade da base</h2><p>Verificação SHA-256 e HMAC</p></div></div>{audit?<div className={`audit-result ${audit.cadeia_integra?'success':'failure'}`}><Icon name="shield"/><div><b>{audit.cadeia_integra?'Cadeia íntegra':'Inconsistência detectada'}</b><p>{audit.integros}/{audit.total} registros verificados</p></div></div>:<button className="audit-button" onClick={runAudit}><Icon name="shield"/>Executar auditoria</button>}</div>
        </div></div>
    </section>
    {selected&&<div className="drawer-backdrop" onClick={()=>setSelected(null)}><aside className="detail-drawer" onClick={e=>e.stopPropagation()}><button className="drawer-close" onClick={()=>setSelected(null)}>Fechar</button><ProtocolCard data={selected}/>{selected.tem_foto&&<img className="evidence" src={`/api/denuncias/${selected.protocolo}/midia/foto`}/>} {selected.tem_audio&&<audio controls src={`/api/denuncias/${selected.protocolo}/midia/audio`}/>}</aside></div>}
  </div>
}

function App() {
  const [mode, setMode] = useState(location.hash === '#gestor' ? 'manager' : 'citizen')
  const [spheres, setSpheres] = useState([])
  useEffect(() => { api('/api/esferas').then(d => setSpheres(d.esferas)) }, [])
  const changeMode = next => { setMode(next); location.hash = next === 'manager' ? 'gestor' : 'cidadao' }
  return <><header className="topbar"><div className="brand"><div className="brand-mark">FA</div><div><b>Fala Aí</b><span>Ouvidoria Inteligente</span></div></div><div className="mode-switch"><button className={mode==='citizen'?'active':''} onClick={()=>changeMode('citizen')}><Icon name="user"/>Portal do cidadão</button><button className={mode==='manager'?'active':''} onClick={()=>changeMode('manager')}><Icon name="building"/>Ambiente do gestor</button></div><div className="gov-sign"><span>GOVERNO MUNICIPAL</span><b>Serviços digitais</b></div></header>{mode === 'citizen' ? <Citizen spheres={spheres}/> : <Manager spheres={spheres}/>}</>
}

createRoot(document.getElementById('root')).render(<App />)
