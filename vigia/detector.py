"""Deteção de pessoas e veículos com YOLOX-s (licença Apache 2.0), localmente no CPU."""
import hashlib
import os
from collections import namedtuple

import cv2
import numpy as np
import onnxruntime as ort
import requests

URL = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx"
SHA256 = "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"
LADO = 640
# Classes COCO que interessam
CLASSES = {0: "pessoa", 1: "moto", 2: "carro", 3: "moto", 5: "carro", 7: "carro"}

Detecao = namedtuple("Detecao", "tipo confianca caixa")  # caixa em 0..1: (x1, y1, x2, y2)


def obter_modelo(pasta):
    destino = pasta / "modelo" / "yolox_s.onnx"
    if not destino.exists():
        print("A descarregar o modelo de deteção (36 MB, só na primeira vez)...")
        destino.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(URL, timeout=120)
        r.raise_for_status()
        if hashlib.sha256(r.content).hexdigest() != SHA256:
            raise RuntimeError("O modelo descarregado está corrompido. Tente de novo.")
        tmp = destino.with_suffix(".tmp")
        tmp.write_bytes(r.content)
        os.replace(tmp, destino)
    return destino


def _nms(caixas, pontos, limite=0.45):
    ordem, manter = pontos.argsort()[::-1], []
    areas = (caixas[:, 2] - caixas[:, 0]) * (caixas[:, 3] - caixas[:, 1])
    while ordem.size:
        i, resto = ordem[0], ordem[1:]
        manter.append(i)
        a = np.maximum(caixas[i, :2], caixas[resto, :2])
        b = np.minimum(caixas[i, 2:], caixas[resto, 2:])
        inter = np.clip(b - a, 0, None).prod(axis=1)
        ordem = resto[inter / (areas[i] + areas[resto] - inter) < limite]
    return manter


class Detector:
    def __init__(self, pasta, minimo=0.4):
        self.minimo = minimo
        self.sessao = ort.InferenceSession(
            str(obter_modelo(pasta)), providers=["CPUExecutionProvider"])
        self.entrada = self.sessao.get_inputs()[0].name
        grelhas, passos = [], []
        for passo in (8, 16, 32):
            n = LADO // passo
            x, y = np.meshgrid(np.arange(n), np.arange(n))
            grelhas.append(np.stack((x, y), 2).reshape(-1, 2))
            passos.append(np.full((n * n, 1), passo))
        self.grelha, self.passo = np.concatenate(grelhas), np.concatenate(passos)

    def detetar(self, imagem):
        h, w = imagem.shape[:2]
        escala = min(LADO / h, LADO / w)
        nw, nh = int(w * escala), int(h * escala)
        tela = np.full((LADO, LADO, 3), 114, np.uint8)
        tela[:nh, :nw] = cv2.resize(imagem, (nw, nh))
        entrada = tela.transpose(2, 0, 1)[None].astype(np.float32)
        p = self.sessao.run(None, {self.entrada: entrada})[0][0]

        centro = (p[:, :2] + self.grelha) * self.passo
        meio = np.exp(p[:, 2:4]) * self.passo / 2
        caixas = np.concatenate((centro - meio, centro + meio), 1) / [nw, nh, nw, nh]
        caixas = caixas.clip(0, 1)
        pontos = p[:, 4:5] * p[:, 5:]

        resultado = []
        for tipo in ("pessoa", "carro", "moto"):
            ids = [i for i, t in CLASSES.items() if t == tipo]
            melhor = pontos[:, ids].max(axis=1)
            sel = melhor >= self.minimo
            c, s = caixas[sel], melhor[sel]
            resultado += [Detecao(tipo, float(s[i]), tuple(map(float, c[i]))) for i in _nms(c, s)]
        return resultado
