# Joystick virtual de 6 eixos para o FlowState

O FlowState (UPBGE) so le o sensor `Joystick` e espera 6 canais de
radio: yaw, throttle, roll, pitch, arm e reset. Este programa cria um
joystick virtual via `uinput` com esses 6 eixos, alimentado pelo
teclado, apresentando-se com os IDs do Xbox 360 Wireless Receiver
(presentes no `gamecontrollerdb.txt` do FlowState para Linux).

## Uso

```bash
cd ~/my_projects/virtual-joystick-flowstate
./run.sh
```

Deixe o terminal aberto, abra o FlowState no UPBGE e confira na tela
de configuracao do radio se os eixos respondem. `Ctrl+C` encerra e
remove o joystick virtual.

Nao precisa de sudo: na sessao grafica, o ACL do seat ja libera o
teclado (`/dev/input/event4`) e o `/dev/uinput` para o seu usuario.

## Controles

| Tecla | Canal | Comportamento |
|---|---|---|
| A / D | yaw | volta ao centro ao soltar |
| W / S | throttle | sobe/desce e segura a posicao |
| X | throttle | corta para o minimo |
| Setas esquerda/direita | roll | volta ao centro ao soltar |
| Setas cima/baixo | pitch | volta ao centro ao soltar |
| R | arm | liga/desliga |
| T | reset | ativo enquanto segurar |

## Ajustes

Se algum eixo ficar invertido no jogo, rode com a flag dele, por
exemplo `./run.sh --invert-pitch`. Velocidades: `--rate` (sticks) e
`--throttle-rate`. `./run.sh --check` so verifica teclado e uinput.
