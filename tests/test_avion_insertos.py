"""Insertos de latón donde se desmonta (F13.17 (insertos)).

Él, el 2026-12-01: «incluyelos en donde tenga sentido y haz una muesca para
que sea fácil meterle los insertos». Donde se aprieta y se suelta un M3 en
PETG: los dos del pilón de cada lado (eran tuercas cautivas), el que sujeta
el trozo de viga de la cola dentro de la góndola trasera (lo que se suelta
para desmontar la cola) y los dos de la panza, que se abre en cada vuelo para
cambiar la batería (iban de lado a lado con tuerca).

No donde no se puede meter: el M3 que sujeta cada ala entra por el borde de
ataque y rosca al otro lado del manguito, en un agujero ciego al que no llega
el soldador.

Los oráculos son las cotas del inserto (`INSERTO_M3`), puestas aquí a mano, y
la sección de la pieza construida, cortada con un plano a cada profundidad:
el radio del agujero sale de la malla, no del código que lo hizo.
**Supuestos del asistente** hasta medirlo en su impresora: Ø4,0 para un M3 ×
5,7 (los fabricantes dan de 4,0 a 4,2) y la muesca de Ø5,0.
"""

import json
import math
from pathlib import Path

import numpy as np
import pytest

from mech_toolkit import avion

D = json.loads(Path("scripts/avion_vtol.json").read_text(encoding="utf-8"))["diseno"]
DIAMETRO, HONDO, BOCA = 4.0, 6.5, 5.0
PARED_MIN = 1.2


def test_el_diseno_pide_insertos_y_el_kit_los_mide_asi():
    assert D.get("insertos")
    ins = avion.INSERTO_M3
    assert (ins["diametro"], ins["hondo"], ins["boca"]) == (DIAMETRO, HONDO, BOCA)


@pytest.fixture(scope="module")
def hechas(tmp_path_factory):
    from orchestrator.build import build_part
    from orchestrator.schemas.programa import Programa
    from tests.test_generators import _freecadcmd
    from tests.test_sondas import PERFIL
    if _freecadcmd() is None:
        pytest.skip("sin freecadcmd")
    base = tmp_path_factory.mktemp("insertos")
    ids = ["pilon-d", "gondola-d-detras"] + sorted({_celda_de(x) for x, _ in _panza_ejes()})
    out = {}
    for id_ in ids:
        codigo = (f"def construir(kit):\n    diseno = {D!r}\n"
                  f"    return kit.avion_pieza(diseno, {id_!r})\n")
        build_part(Programa(part=id_, codigo=codigo), None, base / id_, _freecadcmd(),
                   perfil=PERFIL)
        out[id_] = base / id_ / f"{id_}.stl"
    return out


def _radio(stl, punto, eje, t):
    """El radio del agujero de eje `eje` que pasa por `punto`, a la
    profundidad `t`: lo más cerca del eje que queda la pieza cortada por el
    plano perpendicular a él en `punto + t·eje` (solo lo de menos de 6 mm)."""
    from orchestrator.voladizos import _malla
    v, idx = _malla(stl)
    p = v[idx]
    e = np.array(eje, float) / np.linalg.norm(eje)
    c = np.array(punto, float) + t * e
    s = (p - c) @ e                                         # (n, 3)
    cruza = (s.min(1) < 0) & (s.max(1) > 0)
    mejor = math.inf
    for tri, ss in zip(p[cruza], s[cruza]):
        pts = []
        for i in range(3):
            a, b, sa, sb = tri[i], tri[(i + 1) % 3], ss[i], ss[(i + 1) % 3]
            if (sa < 0) != (sb < 0):
                pts.append(a + (b - a) * sa / (sa - sb))
        if len(pts) == 2:
            for f in np.linspace(0, 1, 9):
                q = pts[0] + (pts[1] - pts[0]) * f - c
                r = np.linalg.norm(q - (q @ e) * e)
                if r < 6:
                    mejor = min(mejor, r)
    return mejor


def _comprueba(stl, boca, eje, t_boca=0.1, agarre=HONDO - 0.5):
    for t in (1.0, agarre / 2, agarre):
        assert _radio(stl, boca, eje, t) == pytest.approx(DIAMETRO / 2, abs=0.15), t
    # La muesca: en la boca, más ancho (a 0,1 mm, Ø4,8 si la cara es plana).
    assert _radio(stl, boca, eje, t_boca) >= DIAMETRO / 2 + 0.3
    # No sigue más hondo: pasado el inserto, el agujero del tornillo, más
    # estrecho, o se acaba la pared.
    assert _radio(stl, boca, eje, HONDO + 1.0) != pytest.approx(DIAMETRO / 2, abs=0.15)


def test_el_pilon_lleva_un_inserto_en_cada_m3_desde_su_cara_de_arriba(hechas):
    """El tornillo baja desde el ala: el inserto, en la cara de arriba del
    pilón, que copia la de abajo del ala 0,4 mm por debajo."""
    for x, y in avion._tornillos_pilon_en(D):
        arriba, abajo = avion._caras_en(D, y)
        z = avion._z_cara(abajo, x) - avion.HOLGURA_PILON
        _comprueba(hechas["pilon-d"], (x, y, z), (0, 0, -1))


def test_la_gondola_trasera_lleva_el_inserto_del_m3_que_suelta_la_cola(hechas):
    """El M3 cruza la góndola, la viga, su empalme y el trozo de la cola, a
    media góndola por detrás del motor (x + 20), y rosca en el inserto de la
    pared de fuera; a la viga le quedan más de 1,2 mm de pared."""
    ro = D["rotores"]
    x, y, zv = ro["x"][1] + avion.MEDIO_LARGO_GONDOLA / 2, ro["y"], avion._z_viga(D)
    fuera = y + 17.0                      # la góndola mide 34 de ancho ahí
    _comprueba(hechas["gondola-d-detras"], (x, fuera, zv), (0, -1, 0))
    viga = (ro["viga"] + 0.3) / 2
    assert (fuera - HONDO) - (y + viga) >= PARED_MIN
    # Y el tornillo pasa: del lado de dentro, el agujero de Ø3,3 hasta la
    # viga. El bloque de la pata lo rellenaba de y − 12 a la viga.
    dentro = y - 17.0
    for t in (1.0, 17.0 - viga - 1.0):
        assert _radio(hechas["gondola-d-detras"], (x, dentro, zv), (0, 1, 0), t) == \
            pytest.approx(3.3 / 2, abs=0.15), t


def _panza_ejes():
    x0, x1, zc = avion.panza(D)
    return [(x, zc + avion.ALTO_LABIO / 2) for x in (x0 + 20, x1 - 20)]


def _celda_de(x):
    return next(k for k, (a, b, _, _) in avion._celdas(D).items()
                if k.startswith("centro") and a <= x < b)


def test_la_panza_rosca_en_un_inserto_de_la_pared_izquierda(hechas):
    """Cada M3 entra por la derecha, cruza el fuselaje y rosca en el inserto
    de la pared izquierda, metido desde fuera; su boca, en la piel."""
    for x, z in _panza_ejes():
        stl = hechas[_celda_de(x)]
        # La piel, en la malla: por el eje mismo está el agujero; la media de
        # 3 mm por encima y por debajo (4 por debajo es el corte de la panza).
        y = (_piel(stl, x, z - 3) + _piel(stl, x, z + 3)) / 2
        # En la piel curva esa media cae ~0,1 mm por dentro de la boca de
        # verdad (a 0,1 mm daba Ø4,58, con Ø4,6 de límite): la muesca se mide
        # en la boca estimada.
        # La pared (1,2 + 3 del marco, normal a la piel) mide a lo largo del
        # tornillo de 5,3 a 7,5 mm: donde es más fina, lo que asoma del
        # inserto de 5,7 entra en el paso de Ø5,2 de la pestaña. Que agarre
        # al menos 5 mm es **criterio del asistente**.
        _comprueba(stl, (x, y, z), (0, 1, 0), t_boca=0.0, agarre=5.0)


def _piel(stl, x, z):
    """La y más a la izquierda en la que la recta (x, ·, z) entra en la pieza."""
    from orchestrator.voladizos import _malla
    v, idx = _malla(stl)
    p = v[idx]
    # La recta a lo largo de y, por (x, z): un triángulo la corta si (x, z)
    # cae dentro de su sombra en el plano xz.
    a, b, c = p[:, 0][:, [0, 2]], p[:, 1][:, [0, 2]], p[:, 2][:, [0, 2]]
    q = np.array([x, z])

    def lado(u, w):
        return (w[:, 0] - u[:, 0]) * (q[1] - u[:, 1]) - (w[:, 1] - u[:, 1]) * (q[0] - u[:, 0])
    s1, s2, s3 = lado(a, b), lado(b, c), lado(c, a)
    dentro = ((s1 >= 0) & (s2 >= 0) & (s3 >= 0)) | ((s1 <= 0) & (s2 <= 0) & (s3 <= 0))
    area = s1 + s2 + s3
    ok = dentro & (np.abs(area) > 1e-12)
    w1, w2, w3 = s2[ok] / area[ok], s3[ok] / area[ok], s1[ok] / area[ok]
    ys = w1 * p[ok][:, 0, 1] + w2 * p[ok][:, 1, 1] + w3 * p[ok][:, 2, 1]
    return float(ys.min())
