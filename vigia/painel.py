"""Painel web, acessível apenas neste computador."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGINA = Path(__file__).with_name("painel.html")
TIPOS = {".jpg": "image/jpeg", ".mp4": "video/mp4"}


def validar_zonas(zonas):
    limpas = {}
    for nome in ("carro", "moto"):
        if zonas.get(nome):
            x1, y1, x2, y2 = (min(1.0, max(0.0, float(v))) for v in zonas[nome])
            if x2 - x1 < 0.02 or y2 - y1 < 0.02:
                raise ValueError("zona demasiado pequena")
            limpas[nome] = [x1, y1, x2, y2]
    return limpas


def servir(vigia):
    cfg = vigia.cfg
    porta = cfg["porta"]
    anfitrioes = {f"localhost:{porta}", f"127.0.0.1:{porta}"}

    class Pedido(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _responder(self, dados, tipo="application/json", codigo=200):
            if not isinstance(dados, bytes):
                dados = json.dumps(dados, ensure_ascii=False).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(dados)

        def _erro(self, codigo, texto):
            self._responder({"erro": texto}, codigo=codigo)

        def do_GET(self):
            # Impede que um site externo aponte o seu domínio para este computador
            if self.headers.get("Host") not in anfitrioes:
                return self._erro(403, "acesso recusado")
            caminho = self.path.split("?")[0]
            if caminho == "/":
                return self._responder(PAGINA.read_bytes(), "text/html; charset=utf-8")
            if caminho == "/frame.jpg":
                jpeg = vigia.camera.jpeg
                if not jpeg or not vigia.camera_ok():
                    return self._erro(503, "sem imagem")
                return self._responder(jpeg, "image/jpeg")
            if caminho == "/estado":
                t = vigia.telegram
                return self._responder({
                    "armado": cfg["armado"], "camera_ok": vigia.camera_ok(),
                    "zonas": cfg["zonas"], "veiculos": vigia.veiculos(),
                    "definicoes": {k: cfg[k] for k in ("camera", "segundos_pessoa", "sirene")},
                    "telegram": {"ligado": bool(cfg["telegram_chat"]), "codigo": t.codigo,
                                 "erro": t.erro},
                    "eventos": vigia.lista_eventos()})
            m = re.fullmatch(r"/eventos/([\d-]+)/((?:foto\.jpg)|(?:video\.mp4))", caminho)
            if m:
                ficheiro = vigia.eventos / m[1] / m[2]
                if ficheiro.is_file():
                    return self._responder(ficheiro.read_bytes(), TIPOS[ficheiro.suffix])
            self._erro(404, "não existe")

        def do_POST(self):
            # Exigir JSON impede que outros sites abertos no navegador deem ordens
            if (self.headers.get("Host") not in anfitrioes
                    or self.headers.get("Content-Type") != "application/json"):
                return self._erro(403, "acesso recusado")
            try:
                tamanho = int(self.headers.get("Content-Length", 0))
                if tamanho > 10_000:
                    return self._erro(413, "pedido demasiado grande")
                d = json.loads(self.rfile.read(tamanho))
                if self.path == "/armar":
                    return self._responder({"texto": vigia.armar(bool(d["armado"]))})
                if self.path == "/zonas":
                    vigia.mudar_zonas(validar_zonas(d))
                    return self._responder({"texto": "Zonas guardadas."})
                if self.path == "/definicoes":
                    fonte = str(d["camera"]).strip()
                    cfg.mudar(camera=int(fonte) if fonte.isdigit() else fonte,
                              segundos_pessoa=min(60.0, max(0.0, float(d["segundos_pessoa"]))),
                              sirene=bool(d["sirene"]))
                    return self._responder({"texto": "Definições guardadas."})
                if self.path == "/telegram":
                    token = str(d["token"]).strip()
                    if not re.fullmatch(r"\d+:[\w-]{30,}", token, re.ASCII):
                        return self._erro(400, "Esse token não parece correto.")
                    return self._responder({"codigo": vigia.telegram.emparelhar(token)})
                if self.path == "/teste":
                    if not cfg["telegram_chat"]:
                        return self._erro(400, "Ligue primeiro o Telegram.")
                    vigia.telegram.enviar("🔔 Alerta de teste.", foto=vigia.camera.jpeg)
                    return self._responder({"texto": "Alerta de teste enviado."})
            except (ValueError, KeyError, TypeError, AttributeError):
                return self._erro(400, "Dados inválidos.")
            self._erro(404, "não existe")

    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    servidor.daemon_threads = True
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor
