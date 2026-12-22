"""Envio de alertas: Telegram (com comandos à distância) e sirene no computador."""
import io
import math
import queue
import secrets
import shutil
import struct
import subprocess
import sys
import threading
import time
import wave

import requests

API = "https://api.telegram.org"
AJUDA = ("Comandos:\n/armar - ligar a vigilância\n/desarmar - desligar\n"
         "/foto - ver a câmara agora\n/estado - ver o estado")


class Telegram:
    def __init__(self, cfg, comandos):
        """comandos: {"/armar": função que devolve texto ou bytes de uma foto}"""
        self.cfg, self.comandos = cfg, comandos
        self.fila = queue.Queue()
        self.codigo = None
        self.codigo_ate = 0
        self.erro = ""
        threading.Thread(target=self._enviar, daemon=True).start()
        threading.Thread(target=self._receber, daemon=True).start()

    def emparelhar(self, token):
        """Muda o bot e devolve o código que o dono tem de lhe enviar."""
        self.codigo, self.codigo_ate = f"{secrets.randbelow(10**6):06d}", time.time() + 600
        self.erro = ""
        self.cfg.mudar(telegram_token=token, telegram_chat=None)
        return self.codigo

    def enviar(self, texto, foto=None, video=None):
        if self.cfg["telegram_token"] and self.cfg["telegram_chat"]:
            self.fila.put((time.time(), texto, foto, video))

    def _chamar(self, metodo, espera=30, ficheiros=None, **dados):
        # As exceções do requests incluem o URL, e portanto o token: nunca as mostrar.
        r = requests.post(f"{API}/bot{self.cfg['telegram_token']}/{metodo}",
                          data=dados, files=ficheiros, timeout=espera)
        return r.status_code, r.json()

    def _enviar(self):
        while True:
            criado, texto, foto, video = self.fila.get()
            espera = 2
            while time.time() - criado < 6 * 3600:  # sem internet: insiste até 6 horas
                atraso = time.time() - criado
                nota = f"\n(alerta de há {int(atraso // 60)} min)" if atraso > 120 else ""
                chat = self.cfg["telegram_chat"]
                if not chat:
                    break
                try:
                    if video:
                        with open(video, "rb") as f:
                            codigo, r = self._chamar("sendVideo", 120, {"video": ("video.mp4", f)},
                                                     chat_id=chat, caption=texto + nota)
                    elif foto:
                        codigo, r = self._chamar("sendPhoto", 60, {"photo": ("foto.jpg", foto)},
                                                 chat_id=chat, caption=texto + nota)
                    else:
                        codigo, r = self._chamar("sendMessage", chat_id=chat, text=texto + nota)
                    if r.get("ok"):
                        self.erro = ""
                        break
                    self.erro = f"O Telegram recusou uma mensagem: {r.get('description', codigo)}"
                    print(self.erro)
                    if codigo != 429 and codigo < 500:
                        break
                    espera = max(espera, r.get("parameters", {}).get("retry_after", 0))
                except FileNotFoundError:
                    break
                except (requests.RequestException, ValueError) as e:
                    self.erro = f"Sem ligação ao Telegram ({type(e).__name__})"
                    print(self.erro)
                time.sleep(espera)
                espera = min(espera * 2, 60)

    def _receber(self):
        seguinte, token = 0, None
        while True:
            if not self.cfg["telegram_token"]:
                time.sleep(1)
                continue
            if token != self.cfg["telegram_token"]:
                token, seguinte = self.cfg["telegram_token"], 0
            try:
                codigo, r = self._chamar("getUpdates", 40, offset=seguinte, timeout=25)
                if not r.get("ok"):
                    self.erro = ("Token do Telegram inválido" if codigo in (401, 404)
                                 else f"Erro do Telegram: {r.get('description', codigo)}")
                    time.sleep(5)
                    continue
                self.erro = ""
                for u in r["result"]:
                    seguinte = u["update_id"] + 1
                    self._mensagem(u.get("message") or {})
            except (requests.RequestException, ValueError) as e:
                self.erro = f"Sem ligação ao Telegram ({type(e).__name__})"
                time.sleep(5)
            except Exception as e:
                print("Erro num comando do Telegram:", type(e).__name__)

    def _mensagem(self, m):
        chat, texto = m.get("chat", {}).get("id"), (m.get("text") or "").strip().lower()
        if self.codigo and time.time() < self.codigo_ate and texto == self.codigo:
            self.codigo = None
            self.cfg.mudar(telegram_chat=chat)
            self.enviar("✅ Ligado! Os alertas chegam aqui.\n\n" + AJUDA)
            return
        if not chat or chat != self.cfg["telegram_chat"]:
            return  # ignora desconhecidos
        comando = self.comandos.get(texto.split("@")[0])
        resposta = comando() if comando else AJUDA
        if isinstance(resposta, bytes):
            self.enviar("📷 Agora", foto=resposta)
        else:
            self.enviar(resposta)


def _som():
    taxa, saida = 22050, io.BytesIO()
    fase, amostras = 0.0, bytearray()
    for i in range(taxa * 6):
        fase += 2 * math.pi * (900 + 500 * math.sin(2 * math.pi * 2 * i / taxa)) / taxa
        amostras += struct.pack("<h", int(30000 * math.sin(fase)))
    with wave.open(saida, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(bytes(amostras))
    return saida.getvalue()


def sirene(pasta):
    def tocar():
        try:
            ficheiro = pasta / "eventos" / "sirene.wav"
            if not ficheiro.exists():
                ficheiro.parent.mkdir(parents=True, exist_ok=True)
                ficheiro.write_bytes(_som())
            if sys.platform == "win32":
                import winsound
                winsound.PlaySound(str(ficheiro), winsound.SND_FILENAME)
                return
            leitor = next((p for p in ("afplay", "paplay", "aplay") if shutil.which(p)), None)
            if leitor:
                subprocess.run([leitor, str(ficheiro)], capture_output=True, timeout=20)
            else:
                print("Sem leitor de som para a sirene.")
        except Exception as e:
            print("Não foi possível tocar a sirene:", e)
    threading.Thread(target=tocar, daemon=True).start()
