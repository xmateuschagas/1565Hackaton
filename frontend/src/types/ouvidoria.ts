export type Urgencia = "BAIXO" | "MÉDIO" | "ALTO" | "CRÍTICO";
export type StatusDenuncia = "processando" | "encaminhada" | "aguardando_gestor" | "erro";

export interface Integridade {
  status_auditoria: "INTEGRO" | "VIOLADO" | "SEM_SELO";
  problemas: string[];
  hash_anterior?: string;
  hash_registro?: string;
  assinatura_hmac?: string;
  codigo_verificacao?: string;
}

export interface EventoTrilha {
  id: number;
  criado_em: string;
  agente: string;
  acao: string;
  detalhe: unknown;
}

export interface Denuncia {
  protocolo: string;
  status: StatusDenuncia;
  esfera_informada_cidadao: string;
  esfera_final_roteada: string | null;
  houve_reroteamento: boolean;
  motivo_roteamento: string | null;
  esferas_alerta: string[] | null;
  nivel_urgencia: Urgencia | null;
  sintese_fatos: string | null;
  localizacao_identificada: string | null;
  transcricao_audio: string | null;
  descricao_imagem: string | null;
  confianca: number | null;
  motivo_revisao_humana: string | null;
  onde: string | null;
  quando: string | null;
  risco_imediato: string | null;
  pii_mascarada: string[] | null;
  exif_removido: boolean;
  timestamp_utc: string;
  criado_em?: string;
  relato_sanitizado_lgpd: string | null;
  relato_texto?: string | null;
  identificado: boolean;
  integridade?: Integridade;
  tem_audio?: boolean;
  tem_foto?: boolean;
  trilha?: EventoTrilha[];
  email_enviado_para?: string | null;
  encaminhamento_externo?: string | null;
  orientacao_externa?: string | null;
  linha_do_tempo?: PassoLinhaTempo[];
}

export interface RespostaAtendente {
  session_id: string;
  resposta: string;
  opcoes_rapidas: string[];
  status: "coletando" | "finalizada" | "encerrada";
  protocolo: string | null;
  dados: Record<string, unknown>;
  denuncia: Denuncia | null;
}

export interface Ferramenta {
  ferramenta: string;
  args: Record<string, unknown>;
  resultado: string;
}

export interface RespostaOrquestrador {
  resposta: string;
  ferramentas: Ferramenta[];
  perfil: PerfilGestor;
}

export interface PerfilGestor {
  nome: string | null;
  cargo: string | null;
  tom: string | null;
}

export interface PlanoAcao {
  id: number;
  criado_em: string;
  status: "rascunho" | "aprovado" | "rejeitado";
  titulo: string;
  protocolos: string[];
  problema: string;
  causa: string;
  risco: string;
  frentes: string[];
  decidido_por: string | null;
  decidido_em: string | null;
  nota_gestor: string | null;
}

export interface Auditoria {
  total: number;
  integros: number;
  violados: (Integridade & { protocolo: string })[];
  cadeia_integra: boolean;
}

export interface Verificacao extends Integridade {
  protocolo: string;
  criado_em: string;
}

export interface AlertaSentinela {
  id: number;
  criado_em: string;
  tipo: "sla_critico" | "padrao" | "risco_cruzado";
  severidade: Urgencia;
  titulo: string;
  mensagem: string;
  acao_sugerida: string | null;
  protocolos: string[];
  status: "novo" | "reconhecido" | "descartado" | "substituido";
  decidido_por: string | null;
  decidido_em: string | null;
  nota_gestor: string | null;
}

export interface PassoLinhaTempo {
  titulo: string;
  quando: string | null;
  estado: "feito" | "atual" | "pendente";
}
