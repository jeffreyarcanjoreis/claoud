"""Leitura contínua da câmara, com religação automática e gravação de clipes."""
import os
import subprocess
import sys
import threading
import time
from collections import deque

import cv2
import imageio_ffmpeg

FPS = 10
ANTES, DEPOIS = 5, 12  # segundos gravados antes e depois do alerta


class Camera:
    def __init__(self, cfg):
        self.cfg = cfg
        self.imagem = None
        self.hora = time.monotonic()    # momento da última imagem recebida
        self.jpeg = None
        self._anel = deque(maxlen=FPS * ANTES)
        self._gravacoes = []
        self._lock = threading.Lock()
        threading.Thread(target=self._ler, daemon=True).start()

    def parada_ha(self):
        return time.monotonic() - self.hora

    def _abrir(self, fonte):
        if isinstance(fonte, int) and sys.platform == "win32":
            cap = cv2.VideoCapture(fonte, cv2.CAP_DSHOW)  # abre muito mais depressa
        else:
            cap = cv2.VideoCapture(fonte)
        if isinstance(fonte, int):
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cfg["largura"])
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cfg["altura"])
        return cap

    def _ler(self):
        while True:
            fonte = self.cfg["camera"]
            cap = None
            try:
                cap = self._abrir(fonte)
                espera = 0
                if isinstance(fonte, str) and os.path.exists(fonte):
                    espera = 1 / (cap.get(cv2.CAP_PROP_FPS) or 25)
                proxima = 0
                while fonte == self.cfg["camera"]:
                    ok, imagem = cap.read()
                    if not ok:
                        break
                    agora = time.monotonic()
                    self.imagem, self.hora = imagem, agora
                    if agora >= proxima:
                        proxima = max(proxima + 1 / FPS, agora - 1 / FPS)
                        self._guardar(imagem, agora)
                    if espera:
                        time.sleep(espera)
            except Exception as e:
                print("Erro na câmara:", e)
            finally:
                if cap is not None:
                    cap.release()
            time.sleep(2)

    def _guardar(self, imagem, agora):
        ok, dados = cv2.imencode(".jpg", imagem, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            return
        self.jpeg = dados.tobytes()
        with self._lock:
            self._anel.append((agora, self.jpeg))
            for g in self._gravacoes:
                g.append((agora, self.jpeg))

    def gravar(self, destino, ao_terminar):
        """Grava os segundos antes e depois deste instante, sem bloquear."""
        with self._lock:
            quadros = list(self._anel)
            self._gravacoes.append(quadros)

        def terminar():
            time.sleep(DEPOIS)
            with self._lock:
                self._gravacoes[:] = [g for g in self._gravacoes if g is not quadros]
            try:
                if len(quadros) < 2:
                    return
                escrever_video(quadros, destino)
            except Exception as e:
                print("Não foi possível gravar o vídeo:", e)
                return
            ao_terminar(destino)

        threading.Thread(target=terminar, daemon=True).start()


def escrever_video(quadros, destino):
    fps = max(1, (len(quadros) - 1) / max(0.1, quadros[-1][0] - quadros[0][0]))
    # H.264, para abrir em qualquer telemóvel
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
         "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", f"{fps:.2f}", "-i", "-",
         "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destino)],
        input=b"".join(j for _, j in quadros), check=True, timeout=120)
