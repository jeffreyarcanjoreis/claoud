"""Configuração guardada em config.json (contém o token do Telegram: não partilhar)."""
import json
import os
import threading
from pathlib import Path

PASTA = Path(os.environ.get("VIGIA_DADOS", Path(__file__).parent))

PADRAO = {
    "camera": 0,               # 0, 1, 2... ou endereço rtsp:// / ficheiro de vídeo
    "largura": 1280,
    "altura": 720,
    "armado": False,
    "zonas": {},               # {"carro": [x1, y1, x2, y2], "moto": [...]}, valores de 0 a 1
    "segundos_pessoa": 3,      # tempo junto ao veículo até alertar
    "segundos_ausencia": 8,    # tempo sem ver o veículo até alertar
    "pausa_alertas": 60,       # intervalo mínimo entre alertas de pessoa por veículo
    "sirene": True,            # som no computador, só nos alertas críticos
    "dias_guardar": 7,
    "porta": 8765,
    "telegram_token": "",
    "telegram_chat": None,
}


class Config:
    def __init__(self, pasta=PASTA):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.ficheiro = self.pasta / "config.json"
        self._lock = threading.Lock()
        self._dados = dict(PADRAO)
        if self.ficheiro.exists():
            self._dados.update(json.loads(self.ficheiro.read_text("utf-8")))

    def __getitem__(self, chave):
        with self._lock:
            return self._dados[chave]

    def mudar(self, **novos):
        with self._lock:
            self._dados.update(novos)
            tmp = self.pasta / "config.tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self._dados, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.ficheiro)
