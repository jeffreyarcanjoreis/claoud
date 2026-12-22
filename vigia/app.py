"""Vigia: guarda o carro e a moto com a câmara do computador."""
import json
import shutil
import threading
import time
import webbrowser
from datetime import datetime

import cv2

from alertas import Telegram, sirene
from camera import Camera
from config import Config
from detector import Detector
from painel import servir
from regras import Alerta, Vigilante

INTERVALO = 0.25           # segundos entre análises
CAMERA_PARADA = 10         # segundos sem imagem até alertar
CORES = {"pessoa": (60, 60, 255), "carro": (80, 200, 80), "moto": (255, 170, 60)}


class Vigia:
    def __init__(self, cfg):
        self.cfg = cfg
        self.eventos = cfg.pasta / "eventos"
        self.eventos.mkdir(exist_ok=True)
        self.detector = Detector(cfg.pasta)
        self.vigilante = Vigilante(cfg)
        self.camera = Camera(cfg)
        self._reiniciar = threading.Event()
        self.telegram = Telegram(cfg, {
            "/armar": lambda: self.armar(True),
            "/desarmar": lambda: self.armar(False),
            "/estado": self.resumo,
            "/foto": self.foto,
        })

    # --- ações (painel e Telegram) ---
    def armar(self, ligar):
        if ligar and not self.cfg["zonas"]:
            return "Primeiro marque no painel onde está o carro ou a moto."
        self.cfg.mudar(armado=ligar)
        self._reiniciar.set()
        return "🔒 Vigilância ligada." if ligar else "🔓 Vigilância desligada."

    def mudar_zonas(self, zonas):
        self.cfg.mudar(zonas=zonas, armado=self.cfg["armado"] and bool(zonas))
        self._reiniciar.set()

    def camera_ok(self):
        return self.camera.imagem is not None and self.camera.parada_ha() < CAMERA_PARADA

    def foto(self):
        return self.camera.jpeg if self.camera_ok() else "A câmara não está a dar imagem."

    def veiculos(self):
        return {v.nome: v.estado for v in self.vigilante.veiculos}

    def resumo(self):
        linhas = ["🔒 Vigilância ligada" if self.cfg["armado"] else "🔓 Vigilância desligada",
                  "Câmara: " + ("a funcionar" if self.camera_ok() else "SEM IMAGEM")]
        if self.cfg["armado"]:
            linhas += [f"{n.capitalize()}: {e}" for n, e in self.veiculos().items()]
        return "\n".join(linhas)

    # --- ciclo principal ---
    def correr(self):
        camera_avisada, proxima_limpeza, ultima = False, 0, None
        while True:
            inicio = time.monotonic()
            try:
                if inicio >= proxima_limpeza:
                    proxima_limpeza = inicio + 3600
                    self._limpar()
                if self._reiniciar.is_set():
                    self._reiniciar.clear()
                    self.vigilante.reiniciar()
                    camera_avisada = False
                if self.cfg["armado"]:
                    if self.camera.parada_ha() >= CAMERA_PARADA:
                        if not camera_avisada:
                            camera_avisada = True
                            self._alertar(Alerta("camera-parada", "🚨 A câmara deixou de dar imagem! "
                                                 "Pode ter sido desligada.", True), None, [])
                    elif self.camera.imagem is not None and self.camera.hora != ultima:
                        ultima, imagem = self.camera.hora, self.camera.imagem
                        if camera_avisada:
                            camera_avisada = False
                            self.vigilante.reiniciar()
                            self._alertar(Alerta("camera-ok", "✅ A câmara voltou a dar imagem.", False),
                                          imagem, [])
                        detecoes = self.detector.detetar(imagem)
                        alertas = self.vigilante.avaliar(imagem, detecoes, inicio)
                        # Pode ter sido desarmado enquanto a imagem era analisada
                        if self.cfg["armado"] and not self._reiniciar.is_set():
                            for alerta in alertas:
                                self._alertar(alerta, imagem, detecoes)
            except Exception as e:
                print("Erro na vigilância:", repr(e))
                time.sleep(1)
            time.sleep(max(0.02, INTERVALO - (time.monotonic() - inicio)))

    def _alertar(self, alerta, imagem, detecoes):
        agora = datetime.now()
        print(f"[{agora:%d/%m %H:%M:%S}] {alerta.texto}")
        if alerta.critico and self.cfg["sirene"]:
            sirene(self.cfg.pasta)
        texto = f"{alerta.texto}\n🕒 {agora:%d/%m/%Y %H:%M:%S}"

        foto = None
        if imagem is not None:
            marcada = imagem.copy()
            h, w = marcada.shape[:2]
            for d in detecoes:
                x1, y1, x2, y2 = (int(v * m) for v, m in zip(d.caixa, (w, h, w, h)))
                cv2.rectangle(marcada, (x1, y1), (x2, y2), CORES[d.tipo], 2)
                cv2.putText(marcada, d.tipo, (x1 + 4, y1 + 22), cv2.FONT_HERSHEY_SIMPLEX,
                            0.7, CORES[d.tipo], 2)
            ok, dados = cv2.imencode(".jpg", marcada)
            foto = dados.tobytes() if ok else None
        # Primeiro o aviso; um disco cheio não o pode impedir
        self.telegram.enviar(texto, foto=foto)

        pasta = self.eventos / f"{agora:%Y%m%d-%H%M%S-%f}"
        pasta.mkdir()
        (pasta / "evento.json").write_text(json.dumps(
            {"hora": agora.isoformat(timespec="seconds"), "texto": alerta.texto,
             "critico": alerta.critico}, ensure_ascii=False), "utf-8")
        if foto:
            (pasta / "foto.jpg").write_bytes(foto)
        if alerta.critico or alerta.tipo.startswith("pessoa"):
            self.camera.gravar(pasta / "video.mp4",
                               lambda v: self.telegram.enviar("🎥 " + texto, video=v))

    def lista_eventos(self, maximo=50):
        lista = []
        for pasta in sorted((p for p in self.eventos.iterdir() if p.is_dir()), reverse=True)[:maximo]:
            try:
                e = json.loads((pasta / "evento.json").read_text("utf-8"))
            except (OSError, ValueError):
                continue
            e.update(id=pasta.name, foto=(pasta / "foto.jpg").exists(),
                     video=(pasta / "video.mp4").exists())
            lista.append(e)
        return lista

    def _limpar(self):
        limite = time.time() - self.cfg["dias_guardar"] * 86400
        for pasta in self.eventos.iterdir():
            if pasta.is_dir() and pasta.stat().st_mtime < limite:
                shutil.rmtree(pasta, ignore_errors=True)


def main():
    cfg = Config()
    vigia = Vigia(cfg)
    servir(vigia)
    endereco = f"http://localhost:{cfg['porta']}"
    print(f"\nVigia a funcionar. Painel: {endereco}\nPara terminar: Ctrl+C\n")
    webbrowser.open(endereco)
    try:
        vigia.correr()
    except KeyboardInterrupt:
        print("Vigia terminado.")


if __name__ == "__main__":
    main()
