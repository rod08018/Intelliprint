"""La misma misión con viento y sin pitot (F13.16 (cola), F13.18 (pitot)).

Él, el 2026-12-01: «por estabilidad que es importante durante el vuelo mas si
hay viento donde voy a hacer pruebas». En el mundo `windy` de PX4 sopla un
viento fijo de 5,4 m/s (5 al este y 2 al norte: unos 19 km/h), y el plugin
de aerodinámica de Gazebo 8 lo resta de la velocidad del avión.

Los pitots simulados no lo restan (leído en el código de PX4 y de Gazebo el
2026-12-01), así que aquí PX4 vuela sin pitot, como si se le rompiera: la
velocidad del aire es la del suelo menos el viento que estima por el derrape
(lo pone la aeronave, `sim/generar.py`). Es más difícil que con el pitot de
verdad. Lo esperado sale del dimensionado (la pérdida) y de la misión.

La misión sale de cara al viento, como se despega un VTOL de verdad. Con el
primer tramo al norte (viento cruzado, de 248°) el avión subió y no pudo girar:
la cola en V y las derivas lo dejan de cara al viento como una veleta, y en
vuelo vertical el par de los motores no lo saca de ahí (se quedó entre −90 y
−106° con el rumbo pedido en 0°; PX4: «unable to reach heading within
timeout», 2026-12-01). **Con viento de lado no puede girar en vuelo vertical.**

Volar en Gazebo no es volar: con viento fijo, sin ráfagas ni turbulencia.
"""

import math
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mision import ALTURA, DESPEGUE, EN_TIERRA, FW, MC, conectar, distancia, volar  # noqa: E402

SIM = Path(os.environ.get("INTELLIPRINT_SIM", "/sim"))
REGISTROS = SIM / "registros" / "viento"


def _de_donde_sopla():
    """El rumbo del que viene el viento, leído del mundo `windy` de PX4
    (`<linear_velocity>` hacia dónde va, en ENU: este y norte)."""
    mundo = Path(os.environ["PX4_DIR"]) / "Tools/simulation/gz/worlds/windy.sdf"
    este, norte = map(float, re.search(r"<wind>\s*<linear_velocity>(\S+) (\S+)",
                                         mundo.read_text()).groups())
    return math.degrees(math.atan2(-este, -norte)) % 360


@pytest.fixture(scope="module")
def vuelo():
    REGISTROS.mkdir(parents=True, exist_ok=True)
    salida = open(REGISTROS / "px4.txt", "w", encoding="utf-8")
    px4 = subprocess.Popen(["bash", str(SIM / "volar.sh")], stdout=salida,
                           stderr=subprocess.STDOUT, start_new_session=True,
                           env=dict(os.environ, PX4_GZ_WORLD="windy"))
    try:
        v = conectar()
        volar(v, rumbo=_de_donde_sopla())
        yield v
    finally:
        os.killpg(px4.pid, signal.SIGTERM)
        try:
            px4.wait(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(px4.pid, signal.SIGKILL)
        salida.close()
        if "v" in locals():
            v.guardar(REGISTROS)


def _en(v, estado):
    return [s for s in v.muestras if s["vtol"] == estado and s["armado"]]


def test_con_viento_despega_y_pasa_a_avion(vuelo):
    subida = [s for s in _en(vuelo, MC) if s["item"] <= 0]
    assert max(s["alt"] for s in subida) > DESPEGUE * 0.8
    avion = _en(vuelo, FW)
    assert avion, f"nunca pasó a avión; PX4 dijo: {vuelo.textos[-10:]}"
    assert avion[-1]["t"] - avion[0]["t"] > 60


def test_con_viento_no_baja_de_la_mision_ni_se_estrella(vuelo):
    avion = _en(vuelo, FW)
    crucero = [s for s in avion if s["t"] > avion[0]["t"] + 30]
    assert min(s["alt"] for s in crucero) > ALTURA - 15
    assert not [s for s in avion if s["alt"] < 2], "se estrelló en modo avión"


def test_con_viento_vuelve_y_aterriza_donde_salio(vuelo):
    final = vuelo.muestras[-1]
    assert final["suelo"] == EN_TIERRA
    assert distancia(vuelo.casa, (final["lat"], final["lon"])) < 10
