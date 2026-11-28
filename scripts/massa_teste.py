"""Envia 4 denúncias simuladas para a API (a triagem roda de verdade no modelo).
Inclui uma denúncia de violência enviada de propósito como Saúde (reroteamento)\ne uma com CPF/telefone (mascaramento LGPD).

Uso: python scripts/massa_teste.py https://seu-dominio
"""
import json
import sys
import urllib.request
import uuid

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")

CASOS = [
    ("Saúde",  # errada de propósito: é violência
     "Agora há pouco dois homens armados assaltaram um ônibus na Av. Brasil, altura da passarela 10. "
     "Uma senhora levou coronhada e está sangrando no ponto. Os caras fugiram a pé pra comunidade."),
    ("Obras e Infraestrutura",  # errada: é meio ambiente com alerta à saúde
     "Jogaram várias caixas de seringa e agulha usadas na margem do Córrego Central, altura do nº 400 da "
     "Rua das Flores, do lado da Escola Municipal. As crianças passam ali todo dia."),
    ("Obras e Infraestrutura",  # correta
     "Buraco enorme na Rua Barão de Mesquita em frente ao nº 820, Tijuca. Já tem uns 2 metros e "
     "os carros desviam pra contramão. Está assim há duas semanas."),
    ("Não sei",  # contém CPF e telefone: prova o mascaramento LGPD
     "Meu nome é Carlos, CPF 123.456.789-09, telefone (21) 98877-6655. A Clínica da Família do Méier está "
     "sem pediatra desde segunda e mandam as crianças voltarem outro dia."),
]


def enviar(esfera, texto):
    b = uuid.uuid4().hex
    corpo = "".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
                    for k, v in (("esfera", esfera), ("texto", texto))) + f"--{b}--\r\n"
    req = urllib.request.Request(f"{BASE}/api/denuncias", data=corpo.encode(),
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}",
                                          "User-Agent": "falaai-massa-teste/1.0"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)


CASOS.append(
    ("Não sei",  # concessionária: deve ir para a Light, com alerta de emergência e urgência CRÍTICA
     "Caiu um poste na Rua Barão de Mesquita 500, Tijuca, o bairro está sem luz e tem fio solto dando faísca na calçada."),
)

for esfera, texto in CASOS:
    d = enviar(esfera, texto)
    print(f"{d['protocolo']}: {d['esfera_informada_cidadao']} -> {d['esfera_final_roteada']} "
          f"| {d['nivel_urgencia']} | {d['status']} | reroteada={d['houve_reroteamento']}"
          + (f" | externo={d['encaminhamento_externo']}" if d.get("encaminhamento_externo") else ""))
