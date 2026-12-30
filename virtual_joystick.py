#!/usr/bin/env python3
"""Joystick virtual de 6 eixos (uinput) alimentado pelo teclado.

Feito para o FlowState (UPBGE), que le apenas o sensor Joystick e espera
6 canais de radio: yaw, throttle, roll, pitch, arm e reset.

O dispositivo se apresenta com os IDs do Xbox 360 Wireless Receiver,
que constam no gamecontrollerdb.txt do FlowState para Linux, com os
eixos a0..a5 na ordem dos canais acima.

Controles:
  A / D          yaw esquerda / direita        (volta ao centro)
  W / S          throttle sobe / desce         (segura a posicao)
  X              throttle no minimo
  Setas esq/dir  roll                          (volta ao centro)
  Setas cima/baixo pitch                       (volta ao centro)
  R              arm / disarm (liga/desliga)
  T              reset (enquanto segurar)
  Ctrl+C         encerra e remove o joystick virtual
"""
import argparse
import os
import select
import sys
import time

from evdev import InputDevice, UInput, ecodes, list_devices

# O UPBGE expoe os eixos na ordem SDL GameController:
# leftx, lefty, rightx, righty, lefttrigger, righttrigger.
# No gamecontrollerdb (Xbox 360, Linux) isso corresponde aos eixos
# fisicos a0, a1, a3, a4, a2, a5. Para os canais do FlowState
# (yaw, throttle, roll, pitch, arm, reset) cairem nos indices
# 0..5 de axisValues, os codigos ABS precisam seguir esta ordem:
AXIS_CODES = [
    ecodes.ABS_X,   # canal 1: yaw      (leftx, a0)
    ecodes.ABS_Y,   # canal 2: throttle (lefty, a1)
    ecodes.ABS_RX,  # canal 3: roll     (rightx, a3)
    ecodes.ABS_RY,  # canal 4: pitch    (righty, a4)
    ecodes.ABS_Z,   # canal 5: arm      (lefttrigger, a2)
    ecodes.ABS_RZ,  # canal 6: reset    (righttrigger, a5)
]
AXIS_MIN, AXIS_MAX = -32767, 32767

KEYS = {
    "yaw_left": ecodes.KEY_A,
    "yaw_right": ecodes.KEY_D,
    "throttle_up": ecodes.KEY_W,
    "throttle_down": ecodes.KEY_S,
    "throttle_cut": ecodes.KEY_X,
    "roll_left": ecodes.KEY_LEFT,
    "roll_right": ecodes.KEY_RIGHT,
    "pitch_up": ecodes.KEY_UP,
    "pitch_down": ecodes.KEY_DOWN,
    "arm_toggle": ecodes.KEY_R,
    "reset": ecodes.KEY_T,
}


def find_keyboards():
    """Teclados de verdade: dispositivos com teclas de letras e espaco."""
    keyboards = []
    for path in list_devices():
        try:
            dev = InputDevice(path)
        except OSError:
            continue
        caps = dev.capabilities().get(ecodes.EV_KEY, [])
        if ecodes.KEY_A in caps and ecodes.KEY_W in caps and ecodes.KEY_SPACE in caps:
            keyboards.append(dev)
        else:
            dev.close()
    return keyboards


def clamp(v, lo=-1.0, hi=1.0):
    return max(lo, min(hi, v))


def move_towards(value, target, rate, dt):
    step = rate * dt
    if value < target:
        return min(target, value + step)
    return max(target, value - step)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="so verifica teclado e /dev/uinput, sem criar o joystick")
    parser.add_argument("--invert-yaw", action="store_true")
    parser.add_argument("--invert-throttle", action="store_true")
    parser.add_argument("--invert-roll", action="store_true")
    parser.add_argument("--invert-pitch", action="store_true")
    parser.add_argument("--rate", type=float, default=4.0,
                        help="velocidade dos sticks yaw/roll/pitch (padrao 4/s)")
    parser.add_argument("--throttle-rate", type=float, default=0.9,
                        help="velocidade do throttle com W/S (padrao 0.9/s)")
    args = parser.parse_args()

    keyboards = find_keyboards()
    if not keyboards:
        print("Nenhum teclado acessivel encontrado em /dev/input.", file=sys.stderr)
        print("Rode como seu usuario na sessao grafica (o ACL do seat libera o teclado).",
              file=sys.stderr)
        return 1
    for kb in keyboards:
        print(f"Teclado: {kb.path} ({kb.name})")

    if not os.access("/dev/uinput", os.W_OK):
        print("/dev/uinput sem permissao de escrita para este usuario.", file=sys.stderr)
        return 1
    if args.check:
        print("OK: teclado acessivel e /dev/uinput gravavel.")
        return 0

    capabilities = {
        ecodes.EV_KEY: [ecodes.BTN_A, ecodes.BTN_B, ecodes.BTN_X, ecodes.BTN_Y,
                        ecodes.BTN_TL, ecodes.BTN_TR, ecodes.BTN_SELECT,
                        ecodes.BTN_START],
        ecodes.EV_ABS: [(code, (0, AXIS_MIN, AXIS_MAX, 0, 0, 0))
                        for code in AXIS_CODES],
    }
    ui = UInput(capabilities,
                name="Xbox 360 Wireless Receiver (XBOX)",
                vendor=0x045E, product=0x02A1, version=0x0114,
                bustype=ecodes.BUS_USB)
    print("Joystick virtual criado: 6 eixos (yaw, throttle, roll, pitch, arm, reset)")
    print("A/D yaw | W/S throttle | X corta throttle | setas roll/pitch | "
          "R arm/disarm | T reset | Ctrl+C sai")

    pressed = set()
    yaw = roll = pitch = 0.0
    throttle = 0.0
    armed = False
    last_sent = None
    last_time = time.monotonic()
    fds = {kb.fd: kb for kb in keyboards}

    try:
        while True:
            readable, _, _ = select.select(fds, [], [], 0.01)
            for fd in readable:
                for event in fds[fd].read():
                    if event.type != ecodes.EV_KEY:
                        continue
                    if event.value == 1:      # press
                        pressed.add(event.code)
                        if event.code == KEYS["arm_toggle"]:
                            armed = not armed
                            print("ARM" if armed else "DISARM")
                        if event.code == KEYS["throttle_cut"]:
                            throttle = 0.0
                    elif event.value == 0:    # release
                        pressed.discard(event.code)

            now = time.monotonic()
            dt = min(now - last_time, 0.05)
            last_time = now

            def axis_value(neg_key, pos_key, current):
                target = (1.0 if KEYS[pos_key] in pressed else 0.0) \
                       - (1.0 if KEYS[neg_key] in pressed else 0.0)
                rate = args.rate if target != 0 else args.rate * 1.5
                return move_towards(current, target, rate, dt)

            yaw = axis_value("yaw_left", "yaw_right", yaw)
            roll = axis_value("roll_left", "roll_right", roll)
            # Seta para cima = stick para frente = valor negativo do eixo.
            pitch = axis_value("pitch_up", "pitch_down", pitch)

            if KEYS["throttle_up"] in pressed:
                throttle = clamp(throttle + args.throttle_rate * dt)
            if KEYS["throttle_down"] in pressed:
                throttle = clamp(throttle - args.throttle_rate * dt)

            values = [
                -yaw if args.invert_yaw else yaw,
                -throttle if args.invert_throttle else throttle,
                -roll if args.invert_roll else roll,
                -pitch if args.invert_pitch else pitch,
                1.0 if armed else -1.0,
                1.0 if KEYS["reset"] in pressed else -1.0,
            ]
            raw = tuple(int(round(clamp(v) * AXIS_MAX)) for v in values)
            if raw != last_sent:
                for code, value in zip(AXIS_CODES, raw):
                    ui.write(ecodes.EV_ABS, code, value)
                ui.syn()
                last_sent = raw
    except KeyboardInterrupt:
        print("\nEncerrando joystick virtual.")
    finally:
        ui.close()
        for kb in keyboards:
            kb.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
