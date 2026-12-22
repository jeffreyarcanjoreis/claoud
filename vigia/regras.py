"""Regras que decidem quando alertar. Sem câmara nem rede, para serem fáceis de testar."""
from collections import namedtuple

import cv2
import numpy as np

Alerta = namedtuple("Alerta", "tipo texto critico")

SEGUNDOS_PROCURA = 15    # após armar, tempo até avisar que não encontra o veículo
SEGUNDOS_CONFIRMAR = 2   # tempo a ver o veículo parado até o dar como presente
SEGUNDOS_TAPADA = 5
FALHA_TOLERADA = 1.5     # falhas curtas da deteção não reiniciam a contagem


def _area(c):
    return max(0, c[2] - c[0]) * max(0, c[3] - c[1])


def _intersecao(a, b):
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def iou(a, b):
    i = _intersecao(a, b)
    return i / (_area(a) + _area(b) - i or 1)


def _recorte(imagem, caixa):
    h, w = imagem.shape[:2]
    x1, y1, x2, y2 = int(caixa[0] * w), int(caixa[1] * h), int(caixa[2] * w), int(caixa[3] * h)
    parte = imagem[y1:max(y2, y1 + 2), x1:max(x2, x1 + 2)]
    return cv2.resize(cv2.cvtColor(parte, cv2.COLOR_BGR2GRAY), (64, 64), interpolation=cv2.INTER_AREA)


def _semelhanca(a, b):
    return float(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0, 0])


class Veiculo:
    """Vigia um veículo: pessoas junto dele e o seu desaparecimento ou deslocação."""

    def __init__(self, nome, zona, cfg):
        self.nome, self.zona, self.cfg = nome, zona, cfg
        self.artigo = "o carro" if nome == "carro" else "a moto"
        self.estado = "a procurar"      # a procurar | presente | ausente
        self.inicio = None
        self.avisou_procura = False
        self.candidato = None           # (caixa, desde, última vez)
        self.caixa = self.referencia = None
        self.visto = None
        self.pessoa_desde = self.pessoa_visto = None
        self.ultimo_alerta = None

    def avaliar(self, imagem, detecoes, agora):
        if self.inicio is None:
            self.inicio = agora
        return self._pessoas(detecoes, agora) + self._presenca(imagem, detecoes, agora)

    def _pessoas(self, detecoes, agora):
        x1, y1, x2, y2 = self.zona
        mx, my = (x2 - x1) * 0.1, (y2 - y1) * 0.1
        perto = (x1 - mx, y1 - my, x2 + mx, y2 + my)
        if any(d.tipo == "pessoa" and _intersecao(d.caixa, perto) >= 0.3 * _area(d.caixa)
               for d in detecoes):
            if self.pessoa_desde is None or agora - self.pessoa_visto > FALHA_TOLERADA:
                self.pessoa_desde = agora
            self.pessoa_visto = agora
        else:
            return []
        em_pausa = (self.ultimo_alerta is not None
                    and agora - self.ultimo_alerta < self.cfg["pausa_alertas"])
        if agora - self.pessoa_desde < self.cfg["segundos_pessoa"] or em_pausa:
            return []
        self.ultimo_alerta = agora
        return [Alerta(f"pessoa-{self.nome}", f"⚠️ Pessoa junto d{self.artigo}", False)]

    def _presenca(self, imagem, detecoes, agora):
        caixas = [d.caixa for d in detecoes if d.tipo == self.nome]

        if self.estado == "presente":
            if any(iou(c, self.caixa) >= 0.5 for c in caixas):
                self.visto = agora
                self.referencia = _recorte(imagem, self.caixa)
            else:
                # A deteção pode falhar (noite, reflexos): se a imagem ali continua
                # igual, o veículo continua lá.
                atual = _recorte(imagem, self.caixa)
                igual = _semelhanca(atual, self.referencia)
                if igual >= 0.6:
                    self.visto = agora
                if igual >= 0.8:
                    self.referencia = atual
            if agora - self.visto >= self.cfg["segundos_ausencia"]:
                self.estado, self.candidato = "ausente", None
                return [Alerta(f"ausente-{self.nome}",
                               f"🚨 Deixei de ver {self.artigo} no lugar! "
                               "Pode ter sido levad" + self.artigo[0] + " ou estar tapad"
                               + self.artigo[0] + ".", True)]
            return []

        # A procurar, ou à espera que volte: tem de ficar parado na zona.
        melhor = max(caixas, key=lambda c: iou(c, self.zona), default=None)
        if melhor and iou(melhor, self.zona) >= 0.3:
            c = self.candidato
            if c and iou(c[0], melhor) >= 0.7 and agora - c[2] <= FALHA_TOLERADA:
                self.candidato = (c[0], c[1], agora)
            else:
                self.candidato = (melhor, agora, agora)
            if agora - self.candidato[1] >= SEGUNDOS_CONFIRMAR:
                voltou = self.estado == "ausente" or self.avisou_procura
                self.estado, self.caixa, self.visto = "presente", melhor, agora
                self.referencia = _recorte(imagem, melhor)
                if voltou:
                    return [Alerta(f"visto-{self.nome}", f"✅ Já vejo {self.artigo} no lugar.", False)]
                return []
        if (self.estado == "a procurar" and not self.avisou_procura
                and agora - self.inicio >= SEGUNDOS_PROCURA):
            self.avisou_procura = True
            return [Alerta(f"procura-{self.nome}",
                           f"ℹ️ Não consigo ver {self.artigo} na zona marcada, por isso não "
                           "avisarei se desaparecer. Verifique a zona e a luz.", False)]
        return []


class Vigilante:
    def __init__(self, cfg):
        self.cfg = cfg
        self.reiniciar()

    def reiniciar(self):
        """Chamado ao armar ou quando as zonas mudam."""
        self.veiculos = [Veiculo(n, z, self.cfg) for n, z in self.cfg["zonas"].items()]
        self.tapada_desde = None
        self.avisou_tapada = False

    def avaliar(self, imagem, detecoes, agora):
        cinza = cv2.cvtColor(cv2.resize(imagem, (160, 90)), cv2.COLOR_BGR2GRAY)
        if cinza.mean() < 12 or cinza.std() < 6:
            if self.tapada_desde is None:
                self.tapada_desde = agora
            if agora - self.tapada_desde >= SEGUNDOS_TAPADA and not self.avisou_tapada:
                self.avisou_tapada = True
                return [Alerta("camera-tapada", "🚨 A câmara está tapada ou demasiado às escuras. "
                               "Não consigo vigiar!", True)]
            return []
        alertas = []
        if self.tapada_desde is not None:
            # O tempo às escuras não conta como ausência do veículo.
            parado = agora - self.tapada_desde
            for v in self.veiculos:
                if v.visto is not None:
                    v.visto += parado
            if self.avisou_tapada:
                alertas.append(Alerta("camera-ok", "✅ A câmara voltou a ver.", False))
            self.tapada_desde, self.avisou_tapada = None, False
        for v in self.veiculos:
            alertas += v.avaliar(imagem, detecoes, agora)
        return alertas
