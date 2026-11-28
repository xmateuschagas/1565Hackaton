"""Utilitário de operação do conector WhatsApp (rodar dentro do container do app).

  python -m app.waha_admin status      # estado da sessão
  python -m app.waha_admin iniciar     # inicia a sessão 'default'
  python -m app.waha_admin qr ARQ.png  # salva o QR de pareamento
"""
import json
import os
import sys
import urllib.error
import urllib.request

K = os.environ.get("WAHA_API_KEY", "")
U = os.environ.get("WAHA_URL", "http://waha:3000").rstrip("/")


def call(path, data=None, bruto=False):
    req = urllib.request.Request(U + path, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"X-Api-Key": K, "Content-Type": "application/json", "Accept": "image/png" if bruto else "application/json"},
                                 method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            corpo = r.read()
            return r.status, corpo if bruto else corpo.decode()[:600]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:600]


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        print(call("/api/sessions?all=true"))
    elif cmd == "iniciar":
        print(call("/api/sessions/start", {"name": "default"}))
    elif cmd == "qr":
        st, corpo = call("/api/default/auth/qr?format=image", bruto=True)
        if st == 200 and isinstance(corpo, bytes):
            open(sys.argv[2], "wb").write(corpo)
            print("qr salvo", len(corpo))
        else:
            print(st, corpo)
