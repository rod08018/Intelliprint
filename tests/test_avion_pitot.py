"""El tubo del pitot entra por el morro (F13.18 (pitot)).

Desde el 2026-11-17 se arrastraba: el sensor de velocidad estaba en la lista
de compras y el morro no tenía por dónde meter su tubo. Con viento importa
(él, el 2026-12-01: «mas si hay viento donde voy a hacer pruebas»): PX4 decide
la transición y la pérdida por la velocidad del aire, y la del suelo engaña.

El oráculo es la malla de la pieza construida, cortada a cada profundidad: el
agujero sale de ella, no del código que lo hizo. **Supuesto del asistente**
hasta que él lo mida: el tubo, de Ø5 (el anuncio no se dejó leer).
"""

import json
from pathlib import Path

import pytest

from mech_toolkit import avion

D = json.loads(Path("scripts/avion_vtol.json").read_text(encoding="utf-8"))["diseno"]


def test_el_diseno_lleva_pitot():
    assert D.get("pitot", {}).get("diametro") == 5.0


def test_el_tubo_no_choca_con_lo_de_dentro():
    """Del morro al final del agujero, el tubo no entra en ninguna caja de lo
    de dentro (la electrónica, la batería, la carga)."""
    (x0, y, z), (x1, _, _) = avion.extremos_pitot(D)
    r = D["pitot"]["diametro"] / 2
    for c in D["dentro"]:
        if "caja" not in c:
            continue
        (cx, cy, cz), (lx, ly, lz) = c["en"], c["caja"]
        en_x = x1 > cx - lx / 2 and x0 < cx + lx / 2
        en_y = abs(y - cy) < ly / 2 + r
        en_z = abs(z - cz) < lz / 2 + r
        assert not (en_x and en_y and en_z), c["id"]


@pytest.fixture(scope="module")
def morro(tmp_path_factory):
    from orchestrator.build import build_part
    from orchestrator.schemas.programa import Programa
    from tests.test_generators import _freecadcmd
    from tests.test_sondas import PERFIL
    if _freecadcmd() is None:
        pytest.skip("sin freecadcmd")
    base = tmp_path_factory.mktemp("pitot")
    x_morro = D["fuselaje"][0][0]
    id_ = next(k for k, (a, b, _, _) in avion._celdas(D).items()
               if k.startswith("centro") and a <= x_morro < b)
    codigo = (f"def construir(kit):\n    diseno = {D!r}\n"
              f"    return kit.avion_pieza(diseno, {id_!r})\n")
    build_part(Programa(part=id_, codigo=codigo), None, base / id_, _freecadcmd(), perfil=PERFIL)
    return base / id_ / f"{id_}.stl"


def test_el_morro_tiene_el_agujero_del_tubo_hasta_el_hueco(morro):
    """Por el eje del tubo, desde la punta del morro: el agujero, de Ø5 con
    0,3 de holgura, hasta que sale al hueco del fuselaje, donde ya no hay
    pared a menos de 4 mm."""
    from tests.test_avion_insertos import _radio
    (x0, y, z), (x1, _, _) = avion.extremos_pitot(D)
    punta = (D["fuselaje"][0][0], y, z)
    r = (D["pitot"]["diametro"] + 0.3) / 2
    for t in (1.0, 4.0):
        assert _radio(morro, punta, (1, 0, 0), t) == pytest.approx(r, abs=0.15), t
    radios = [_radio(morro, punta, (1, 0, 0), t) for t in range(1, int(x1 - punta[0]))]
    assert max(radios) > 4.0, "el agujero no llega al hueco"
