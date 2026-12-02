"""Cada pieza, colocada como se imprime (pedido por el usuario el 2026-12-01).

Las piezas se guardan como van en el invento, no como van en la cama: el primer
tramo del ala del avión (353 × 213 × 41 mm) solo entra en la cama de 300 × 300
de la CORE One L+ de pie y girado 45°, y al pasárselo sin girar preguntó si
era a propósito. Los oráculos son cajas y formas cuyas cuentas se hacen a mano.
"""

import math
import struct
from pathlib import Path

import numpy as np
import pytest

from orchestrator.en_la_cama import NoSeColoca, colocar, preparar

CAMA = (300.0, 300.0, 330.0)
PERFIL = {"overhang_max_deg": 45, "bridge_max_mm": 10, "layer_height_mm": 0.2}


def _caja(x0, y0, z0, x1, y1, z1):
    return [(x0, y0, z0, x1, y1, z1)]


def _solido(cajas):
    """La superficie cerrada de la unión de unas cajas: una rejilla con los
    planos de todas, y una cara donde una celda llena da a una vacía. Dos
    cajas sueltas que se tocan dejarían caras por dentro, que la medida de
    voladizos ve como techos en el aire."""
    ejes = [sorted({c[i] for c in cajas} | {c[i + 3] for c in cajas}) for i in range(3)]

    def llena(i, j, k):
        if not all(0 <= n < len(e) - 1 for n, e in zip((i, j, k), ejes)):
            return False
        m = [(e[n] + e[n + 1]) / 2 for n, e in zip((i, j, k), ejes)]
        return any(all(c[a] < m[a] < c[a + 3] for a in range(3)) for c in cajas)

    tri = []
    for i in range(len(ejes[0]) - 1):
        for j in range(len(ejes[1]) - 1):
            for k in range(len(ejes[2]) - 1):
                if not llena(i, j, k):
                    continue
                for eje in range(3):
                    for lado in (0, 1):
                        vecina = [i, j, k]
                        vecina[eje] += 1 if lado else -1
                        if llena(*vecina):
                            continue
                        lo = [ejes[a][n] for a, n in enumerate((i, j, k))]
                        hi = [ejes[a][n + 1] for a, n in enumerate((i, j, k))]
                        fijo = hi[eje] if lado else lo[eje]
                        u, w = [a for a in range(3) if a != eje]
                        esquinas = []
                        for du, dw in ((0, 0), (1, 0), (1, 1), (0, 1)):
                            p = [0.0, 0.0, 0.0]
                            p[eje] = fijo
                            p[u] = hi[u] if du else lo[u]
                            p[w] = hi[w] if dw else lo[w]
                            esquinas.append(tuple(p))
                        a, b, c, d = (np.array(e) for e in esquinas)
                        normal = np.zeros(3)
                        normal[eje] = 1 if lado else -1
                        if np.cross(b - a, c - a) @ normal < 0:
                            esquinas = esquinas[::-1]
                        a, b, c, d = esquinas
                        tri += [(a, b, c), (a, c, d)]
    return tri


def _stl(ruta: Path, triangulos) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    datos = bytearray(b"\0" * 80 + struct.pack("<I", len(triangulos)))
    for t in triangulos:
        datos += struct.pack("<3f", 0, 0, 0)
        for p in t:
            datos += struct.pack("<3f", *p)
        datos += b"\0\0"
    ruta.write_bytes(bytes(datos))
    return ruta


def _vertices(ruta: Path) -> np.ndarray:
    datos = ruta.read_bytes()
    n = struct.unpack("<I", datos[80:84])[0]
    t = np.frombuffer(datos[84:84 + 50 * n], dtype=np.dtype(
        [("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    return t["v"].reshape(-1, 3).astype(float)


def _dentro_de_la_cama(v):
    assert v[:, 2].min() == pytest.approx(0, abs=0.01)
    assert v[:, 2].max() <= CAMA[2] + 0.01
    assert v[:, :2].min() >= -0.01
    assert v[:, 0].max() <= CAMA[0] + 0.01 and v[:, 1].max() <= CAMA[1] + 0.01


def test_una_tabla_mas_larga_que_la_cama_se_coloca_en_diagonal(tmp_path):
    # 350 × 40 × 200: recta no entra en 300; a 45° la huella mide
    # (350 + 40) / √2 = 275,8 mm de lado, calculado a mano.
    stl = _stl(tmp_path / "tabla.stl", _solido(_caja(0, 0, 0, 350, 40, 200)))
    destino = tmp_path / "cama.stl"
    c = colocar(stl, destino, CAMA, PERFIL)
    v = _vertices(destino)
    _dentro_de_la_cama(v)
    assert v[:, 2].max() == pytest.approx(200, abs=0.01)
    lado = (350 + 40) / math.sqrt(2)
    assert np.ptp(v[:, 0]) == pytest.approx(lado, abs=0.5)
    assert np.ptp(v[:, 1]) == pytest.approx(lado, abs=0.5)
    assert c.giro_deg == pytest.approx(45, abs=0.5)
    # Lo que dice que mide es lo que ocupa ya girada, no antes de girarla.
    assert c.mide_mm[:2] == pytest.approx((lado, lado), abs=0.5)
    # Girar no deforma: las esquinas siguen a la misma distancia entre sí.
    o = _vertices(stl)
    assert np.allclose(np.linalg.norm(v[0] - v[1:], axis=1),
                       np.linalg.norm(o[0] - o[1:], axis=1), atol=0.01)


def test_una_seta_se_imprime_con_el_sombrero_en_la_cama(tmp_path):
    # Un pie de 20 × 20 × 60 con un sombrero de 80 × 80 × 10 encima: como se
    # dibuja, el sombrero vuela 30 mm a cada lado; boca abajo apoya en la cama.
    stl = _stl(tmp_path / "seta.stl",
               _solido(_caja(30, 30, 0, 50, 50, 60) + _caja(0, 0, 60, 80, 80, 70)))
    destino = tmp_path / "cama.stl"
    c = colocar(stl, destino, CAMA, PERFIL)
    v = _vertices(destino)
    _dentro_de_la_cama(v)
    assert c.postura == "+z"
    abajo = v[v[:, 2] < 1]
    assert np.ptp(abajo[:, 0]) == pytest.approx(80, abs=0.5)    # el sombrero


def test_si_donde_cabe_pide_soportes_y_donde_no_pide_no_cabe_se_dice(tmp_path):
    # Una columna de 20 × 20 × 340 con una base de 60 × 60 × 5: de pie, sin
    # soportes, mide 345 de alto (la cama, 330); tumbada cabe, pero la columna
    # queda 20 mm sobre la cama a lo largo de 340. Medir por separado si cabe y
    # si pide soportes daba las dos cosas por buenas.
    stl = _stl(tmp_path / "farola.stl",
               _solido(_caja(0, 0, 0, 60, 60, 5) + _caja(20, 20, 5, 40, 40, 345)))
    with pytest.raises(NoSeColoca, match="345"):
        colocar(stl, tmp_path / "cama.stl", CAMA, PERFIL)


def test_preparar_coloca_cada_pieza_del_proyecto_y_dice_como(tmp_path):
    proyecto = tmp_path / "invento"
    _stl(proyecto / "nodos" / "tabla" / "parts" / "tabla" / "tabla.stl",
         _solido(_caja(0, 0, 0, 350, 40, 200)))
    _stl(proyecto / "nodos" / "farola" / "parts" / "farola" / "farola.stl",
         _solido(_caja(0, 0, 0, 60, 60, 5) + _caja(20, 20, 5, 40, 40, 345)))
    hechas, fallan = preparar(proyecto, CAMA, PERFIL)
    assert [c.pieza for c in hechas] == ["tabla"]
    assert list(fallan) == ["farola"]
    assert (proyecto / "imprimir" / "tabla.stl").exists()
    assert not (proyecto / "imprimir" / "farola.stl").exists()
    leeme = (proyecto / "imprimir" / "LEEME.md").read_text(encoding="utf-8")
    assert "tabla" in leeme and "45" in leeme and "farola" in leeme
