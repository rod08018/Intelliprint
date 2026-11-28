"""El enrollador del cable del horno y de la Instant Pot, A MANO y sin modelo.

Él lo pidió el 2026-11-21, con la foto de un «power cable holder» de
Printables: «tú diseña con freecad algo similar»; tiene un horno y una
Instant Pot Pro, «como son calientes no puede estar adherido a las
carcasas», y quiere «amarrar de alguna forma cómoda los power cables de
atrás de las máquinas para guardarlas de forma sencilla». **No es nota del
sistema**: la forma la escribió el asistente con el kit y el sistema solo la
construye y la mide (cama y voladizos).

El de la foto se atornilla a una base fija; aquí no hay dónde atornillarlo,
así que el enrollador viaja colgado del propio cable, lejos de la carcasa:

- Una placa en H, como un carrete de hilo de cometa: el cable da vueltas a
  lo largo, apoyado en la muesca de cada punta.
- Una pinza en C que abraza el cable cerca de la máquina y no se suelta
  (prieta: el enrollador no resbala).
- Otra pinza en C, más floja, en el canto contrario: ahí se encaja el cable
  justo detrás del enchufe al acabar de enrollar, y el enchufe no cuelga.

Las pinzas son anillos sueltos de la placa salvo por un cuello: sin ese
corte los labios serían rígidos y el cable no entraría sin pelarse.

Uso, desde el repo:
    MSYS_NO_PATHCONV=1 docker compose run --rm -T --entrypoint python3 suite - \\
        /workspace/projects/<carpeta> [diámetro del cable] < scripts/enrollador_cable_a_mano.py
"""
import json
import os
import shutil
import sys
from pathlib import Path

from orchestrator import cli
from orchestrator import obra as O
from orchestrator.medida import no_cabe_en_la_impresora
from orchestrator.schemas.obra import Obra
from orchestrator.voladizos import como_imprimir, zona_en_palabras
from tests.test_revalidar import _lista

raiz = cli._raiz()
os.chdir(raiz)
P = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/enrollador")
# Sin medir: el cable redondo de tres hilos de un electrodoméstico de
# 120 V (SJT 3 × 18 AWG) ronda los 7,5 mm. Se cambia con su medida.
CABLE = float(sys.argv[2]) if len(sys.argv) > 2 else 7.5
if P.exists() and not str(P).startswith("/tmp/"):
    raise SystemExit(f"{P} ya existe y no es temporal: no se toca")
shutil.rmtree(P, ignore_errors=True)
P.mkdir(parents=True)
os.environ["INTELLIPRINT_WORKSPACE"] = str(P.parent.parent)
CAMA = (300, 300, 330)   # la CORE One L+

PROGRAMA = f'''
def construir(kit):
    D = {CABLE!r}  # el diámetro del cable
    T = 7.0        # el grueso de la placa: se imprime tumbada
    L = 150.0      # de punta a punta
    W = 56.0       # de canto a canto
    NA = 26.0      # el ancho de la muesca de cada punta: tres cables de lado
    NF = 24.0      # y su fondo: tres capas de cable
    # Entre los fondos de las dos muescas quedan 102 mm: cada vuelta gasta
    # unos 22 cm de cable, y un cable de 1 m son cinco vueltas.
    placa = kit.caja(L, W, T, en=(-L / 2, -W / 2, 0))
    for s in (-1, 1):
        x0 = L / 2 - NF if s > 0 else -L / 2 - 1
        placa = placa - kit.caja(NF + 1, NA, T + 2, en=(x0, -NA / 2, -1))
    # Puntas de los cuernos y fondos de las muescas, redondos: el cable se
    # dobla ahí, y una esquina viva lo marca con el tiempo.
    placa = placa.redondear(6.0, aristas="verticales")

    # La pared del anillo: con 2,6 mm los dos redondeos de arriba de cada
    # brazo (1,5 + 1,5) no cabían en su canto y OCC dejaba aristas vivas y
    # un techo en el aire junto al cuello (primer intento, 2026-11-21).
    w = 3.0
    s = 1.6   # el corte que lo deja suelto de la placa
    # Cerca de la máquina, prieta: que no resbale por el cable. Detrás del
    # enchufe, floja: se mete y se saca a mano.
    pinzas = [(-30.0, 1, D - 0.4), (30.0, -1, D + 0.3)]
    for x, lado, d in pinzas:
        r = d / 2 + w
        placa = placa - kit.cilindro(2 * (r + s), T + 2, en=(x, lado * (W / 2 - r), -1))
    # La placa y los anillos se acaban por separado y se unen después:
    # acabados juntos, OCC no admitía 53 de 78 redondeos alrededor de las
    # pinzas y se quedaban vivas (2026-11-21).
    placa = placa.acabar(radio=1.0, chaflan_base=0.5)
    for x, lado, d in pinzas:
        r = d / 2 + w
        yc = lado * (W / 2 - r)
        anillo = kit.tubo(2 * r, d, T, en=(x, yc, 0))
        # La boca, al 78 % del cable: los brazos se abren 1 mm cada uno al
        # meterlo y lo sujetan al cerrarse.
        g = 0.78 * d
        y_boca = yc if lado > 0 else yc - r - 1
        anillo = anillo - kit.caja(g, r + 1, T + 2, en=(x - g / 2, y_boca, -1))
        # Y en V por fuera, para que el cable se centre solo al empujarlo.
        borde, dentro = yc + lado * (r + 1), yc + lado * (r - 2.2)
        anillo = anillo - kit.extruir(
            [(x - g / 2, dentro), (x + g / 2, dentro),
             (x + g / 2 + 2.2, borde), (x - g / 2 - 2.2, borde)], T + 2, desde=-1)
        # El cuello: lo único que une el anillo a la placa, en el lado
        # contrario a la boca, para que los dos brazos flexen.
        y0 = yc - lado * (r - 1)
        y1 = yc - lado * (r + s + 1)
        anillo = anillo + kit.caja(8.0, abs(y1 - y0), T, en=(x - 4.0, min(y0, y1), 0))
        placa = placa + anillo.acabar(radio=0.8, chaflan_base=0.4)
    return placa
'''

obra = Obra(titulo="Enrollador del cable, a mano y sin modelo",
            nodos=[{"id": "enrollador", "nombre": "Enrollador",
                    "que_hace": "Lleva el cable enrollado, colgado del propio cable y "
                                "lejos de la carcasa caliente"}])
O.guardar(P, obra, por="mano")

(P / "request.md").write_text(
    "Enrollador para el cable de corriente del horno y de la Instant Pot Pro, «algo similar» "
    "al «Power cable (extension cord) holder» de Printables que él mandó. **Diseñado a mano "
    "por el asistente el 2026-11-21, no por el modelo** (`scripts/enrollador_cable_a_mano.py`).\n\n"
    "- Las máquinas se calientan: **no se pega ni se atornilla a la carcasa**. Va colgado "
    "del propio cable, a un palmo de la máquina.\n"
    "- Placa en H de 150 × 56 × 7 mm: el cable da vueltas a lo largo, en las muescas de "
    "las puntas (26 × 24 mm). Cada vuelta, unos 22 cm de cable.\n"
    f"- Una pinza prieta (Ø{CABLE - 0.4:g}) que se queda en el cable junto a la máquina, y "
    f"una floja (Ø{CABLE + 0.3:g}) en el otro canto para encajar el cable detrás del "
    "enchufe al terminar.\n"
    f"- Para un cable de Ø{CABLE:g} mm (**supuesto del asistente, sin medir**: lo normal "
    "en un cable redondo de tres hilos). Se imprimen dos, uno por máquina.\n"
    "- PETG (o ASA): aguanta la parte de atrás tibia de la máquina; el PLA se ablanda a "
    "unos 55 °C.\n", encoding="utf-8")

_lista(P, "enrollador", PROGRAMA)
parte = O._pieza_construida(P / O.NODOS / "enrollador")
env = json.loads((parte / "envolvente.json").read_text(encoding="utf-8"))
mide = [round(b - a, 1) for a, b in zip(env["min"], env["max"])]
[stl] = list(parte.glob("*.stl"))
postura, zonas = como_imprimir(stl, 45, 10)
print(f"mide {mide}; {'cabe' if not no_cabe_en_la_impresora(mide, CAMA) else 'NO CABE'}; "
      f"{'sin soportes, ' + str(postura) if postura else 'PIDE SOPORTES'}", flush=True)
if not postura:
    mejor = min(zonas, key=lambda q: sum(z.area_mm2 for z in zonas[q]))
    for z in zonas[mejor][:4]:
        print(f"    {mejor}: {zona_en_palabras(z)}", flush=True)

from orchestrator.vista import dibujar_montado  # noqa: E402
print("VISTA:", dibujar_montado(P, P / "vista.png"), flush=True)
