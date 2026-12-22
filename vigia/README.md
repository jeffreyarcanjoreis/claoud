# Vigia

Guarda o carro e a moto com a câmara ligada ao computador. A análise é feita no próprio
computador; as imagens só saem dele nos alertas enviados para o seu Telegram.

| Situação | O que acontece |
|---|---|
| Alguém fica 3 segundos junto ao carro ou à moto | Foto e vídeo no telemóvel |
| O carro ou a moto sai do lugar ou deixa de se ver durante 8 segundos | Foto, vídeo e sirene no computador |
| A câmara é tapada, desligada ou fica às escuras | Alerta e sirene |

## Instalar

1. Instale o [Python](https://www.python.org/downloads/) (3.11 a 3.13).
2. Descarregue esta pasta para o computador que tem a câmara.
3. **Windows:** duplo clique em `iniciar.bat`. **Mac/Linux:** `./iniciar.sh` no terminal.

Na primeira vez demora alguns minutos. Depois abre o painel em <http://localhost:8765>.

## Configurar

1. **Câmara:** se aparecer a câmara errada, mude o número nas definições (0, 1, 2…).
2. **Zonas:** carregue em "Marcar carro" e arraste um retângulo justo à volta dele. Repita para a moto.
3. **Telegram:** no Telegram, fale com o **@BotFather**, envie `/newbot` e siga os passos. Cole no
   painel o token que ele lhe der e envie ao seu novo bot o código que aparece no painel.
4. Carregue em "Enviar alerta de teste" e depois em "Ligar vigilância".

Se estacionar noutro sítio, marque as zonas de novo.

## No telemóvel

`/armar` · `/desarmar` · `/foto` · `/estado`

Envie `/desarmar` antes de ir buscar o carro ou a moto.

## Para funcionar sempre

- Desative a suspensão do computador (o ecrã pode desligar).
- Para arrancar com o Windows: `Win+R`, escreva `shell:startup` e ponha lá um atalho para `iniciar.bat`.
  A vigilância volta ligada se estava ligada.
- Aponte a câmara de modo a ver os veículos inteiros. Através de um vidro, à noite, encoste-a ao
  vidro e apague a luz de dentro, para evitar reflexos.

## Limites

- É um aviso, não impede um roubo. Se o computador ficar sem luz, não há alertas; sem internet,
  chegam quando ela voltar.
- Precisa de luz na rua. Faça um teste à noite antes de confiar nele.
- Um camião parado à frente do carro também dá alerta, porque o carro deixa de se ver.
- Um carro igual, que ocupe o mesmo lugar em menos de 8 segundos, não é distinguido do seu.
- Filmar a via pública tem regras. Em Portugal e na UE é bastante restrito para particulares;
  aponte a câmara só para os seus veículos e informe-se das regras locais.
- As gravações são apagadas ao fim de 7 dias (`dias_guardar` em `config.json`).
- `config.json` contém o token do Telegram: não o partilhe.

## Testes

```bash
pip install pytest && python -m pytest
```
