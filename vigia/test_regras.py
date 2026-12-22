import numpy as np
import pytest

from config import PADRAO
from detector import Detecao
from painel import validar_zonas
from regras import Vigilante

CARRO = (0.3, 0.4, 0.6, 0.7)
RUIDO = np.random.default_rng(1)
RUA = RUIDO.integers(40, 200, (90, 160, 3), np.uint8).repeat(4, 0).repeat(4, 1)
OUTRA = RUIDO.integers(40, 200, (90, 160, 3), np.uint8).repeat(4, 0).repeat(4, 1)


def carro(caixa=CARRO):
    return Detecao("carro", 0.9, caixa)


def pessoa(x=0.4):
    return Detecao("pessoa", 0.9, (x, 0.4, x + 0.05, 0.7))


class Cena:
    def __init__(self, **cfg):
        self.v = Vigilante({**PADRAO, "zonas": {"carro": CARRO}, **cfg})
        self.t = 0.0

    def passar(self, segundos, *detecoes, imagem=RUA):
        tipos = []
        for _ in range(int(segundos * 4)):
            tipos += [a.tipo for a in self.v.avaliar(imagem, detecoes, self.t)]
            self.t += 0.25
        return tipos


@pytest.fixture
def cena():
    c = Cena()
    assert c.passar(20, carro()) == []
    assert c.v.veiculos[0].estado == "presente"
    return c


def test_quem_passa_nao_alerta_quem_fica_alerta(cena):
    assert cena.passar(2, carro(), pessoa()) == []
    assert cena.passar(5, carro()) == []
    assert cena.passar(4, carro(), pessoa()) == ["pessoa-carro"]


def test_pessoa_longe_nao_alerta(cena):
    assert cena.passar(30, carro(), pessoa(0.8)) == []


def test_pausa_entre_alertas(cena):
    assert cena.passar(50, carro(), pessoa()) == ["pessoa-carro"]
    assert cena.passar(20, carro(), pessoa()) == ["pessoa-carro"]


def test_carro_desaparece_e_volta(cena):
    assert cena.passar(7, imagem=OUTRA) == []
    assert cena.passar(20, imagem=OUTRA) == ["ausente-carro"]
    assert cena.passar(5, carro()) == ["visto-carro"]
    assert cena.passar(10, imagem=OUTRA) == ["ausente-carro"]


def test_carro_deslocado(cena):
    assert cena.passar(10, carro((0.5, 0.4, 0.8, 0.7)), imagem=OUTRA)[0] == "ausente-carro"


def test_falha_da_detecao_com_imagem_igual_nao_alerta(cena):
    assert cena.passar(60) == []


def test_tapar_a_vista_por_momentos_nao_alerta(cena):
    assert cena.passar(5, imagem=OUTRA) == []
    assert cena.passar(5, carro()) == []


def test_avisa_se_nao_encontra_o_veiculo():
    c = Cena()
    assert c.passar(30) == ["procura-carro"]
    assert c.passar(5, carro()) == ["visto-carro"]


def test_camera_tapada(cena):
    preto = np.zeros_like(RUA)
    assert cena.passar(30, imagem=preto) == ["camera-tapada"]
    # e, ao destapar, continua a saber que o carro devia lá estar
    assert cena.passar(20, imagem=OUTRA) == ["camera-ok", "ausente-carro"]


def test_validar_zonas():
    assert validar_zonas({"carro": [-1, 0, 0.5, 2]}) == {"carro": [0, 0, 0.5, 1]}
    with pytest.raises(ValueError):
        validar_zonas({"moto": [0.5, 0.5, 0.5, 0.5]})
