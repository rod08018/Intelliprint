"""La pata delantera del avión: que aguante un aterrizaje (F13.15 (patas)).

Pedido por él el 2026-11-19: «¿por qué no tubos de carbono en vez de las
patas de delante?». Cuentas a mano de ese día, antes de tocar nada: un tubo
redondo de Ø8 sumaba ~0,9 N de resistencia a los 4,5 N del crucero, y
adelgazar la pata con el mismo perfil (NACA 0008 de 60 → 40) la dejaba
pandear con la cuarta parte de un aterrizaje a 2 g. La de entonces (NACA 0008
de 90 → 60) ya iba justa. Eligió «una pata más rígida y un poco más ligera»:
un perfil más grueso y más corto.

El oráculo es la columna de Euler empotrada abajo y libre arriba, con la
inercia de la cáscara impresa (dos perímetros de 0,45 mm) sobre el perfil
NACA de cuatro cifras, sacado de su fórmula y no de lo que dibuja el kit.
**Supuestos del asistente:** el PETG impreso de pie a 1 500 MPa, aterrizar a
2 g y un 30 % de margen.
"""

import json
import math
import struct
from pathlib import Path

import pytest

from mech_toolkit import avion
from orchestrator.build import build_part
from orchestrator.schemas.programa import Programa
from tests.test_generators import _freecadcmd
from tests.test_sondas import PERFIL

R = json.loads(Path("scripts/avion_vtol.json").read_text(encoding="utf-8"))
D = R["diseno"]
E_PETG = 1500.0          # MPa, de pie: supuesto del asistente
PARED = 0.45 + 0.45      # dos perímetros, los del perfil de impresión
N_ATERRIZAR = 2.0        # supuesto del asistente
MARGEN = 1.3             # supuesto del asistente


def _naca(tc, n=400):
    """(x, semiespesor) del NACA 00xx de cuerda 1, con su fórmula."""
    xs = [(1 - math.cos(math.pi * k / (n - 1))) / 2 for k in range(n)]
    return [(x, 5 * tc * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2
                          + 0.2843 * x ** 3 - 0.1036 * x ** 4)) for x in xs]


def _inercia_cascara(c, tc):
    """mm⁴ de una cáscara de PARED sobre el perfil, respecto a su cuerda (la
    flexión de lado), sin pasar de la del perfil macizo."""
    p = [(x * c, y * c) for x, y in _naca(tc)]
    cascara = maciza = 0.0
    for (x0, y0), (x1, y1) in zip(p, p[1:]):
        ds = math.hypot(x1 - x0, y1 - y0)
        ym = (y0 + y1) / 2
        cascara += 2 * ym ** 2 * ds * PARED
        maciza += (2 * ym) ** 3 / 12 * (x1 - x0)
    return min(cascara, maciza)


def _tc(perfil):
    assert perfil.startswith("naca00"), perfil
    return int(perfil[-2:]) / 100


def _pata():
    pata = D.get("pata", {})
    return pata.get("cuerda", list(avion.PATA_CUERDA)), _tc(pata.get("perfil", "naca0008"))


def _alto_pata():
    """Con cola en V (F13.16 (cola), 2026-12-01) la pata dice su alto; sin
    ella era el de la deriva."""
    return D["pata"]["alto"] if "alto" in D["pata"] else D["deriva"]["alto"]


def test_la_pata_delantera_aguanta_un_aterrizaje_a_2_g():
    (c0, c1), tc = _pata()
    largo = _alto_pata() - D["rotores"]["viga"] / 2
    # Cuánto carga cada pata: la de delante va centrada en el motor de
    # delante, la deriva en el de atrás, y el CG entre los dos.
    xd, xt = D["rotores"]["x"]
    x_cg = R["equilibrio"]["cg_x_m"] * 1000
    reparto = (xt - x_cg) / (xt - xd) / 2
    carga = R["masa_kg"]["total"] * 9.81 * reparto * N_ATERRIZAR
    # Cónica: la media geométrica de la inercia de la raíz y de la punta.
    inercia = math.sqrt(_inercia_cascara(c0, tc) * _inercia_cascara(c1, tc))
    pandeo = math.pi ** 2 * E_PETG * inercia / (4 * largo ** 2)
    assert pandeo >= MARGEN * carga, (
        f"la pata ({c0}→{c1} mm, {tc:.0%}) pandea a {pandeo:.1f} N; "
        f"a {N_ATERRIZAR} g carga {carga:.1f} N")


def _triangulos(stl):
    b = Path(stl).read_bytes()
    n = struct.unpack("<I", b[80:84])[0]
    return [[struct.unpack("<3f", b[84 + k * 50 + 12 + v * 12:84 + k * 50 + 24 + v * 12])
             for v in range(3)] for k in range(n)]


def _corte(stl, z):
    """Los puntos (x, y) donde los triángulos cruzan el plano `z`."""
    puntos = []
    for t in _triangulos(stl):
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            if (a[2] - z) * (b[2] - z) < 0:
                f = (z - a[2]) / (b[2] - a[2])
                puntos.append((a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])))
    return puntos


@pytest.fixture(scope="module")
def gondola(tmp_path_factory):
    if _freecadcmd() is None:
        pytest.skip("sin freecadcmd")
    carpeta = tmp_path_factory.mktemp("pata") / "gondola-d-delante"
    codigo = (f"def construir(kit):\n    diseno = {D!r}\n"
              f'    return kit.avion_pieza(diseno, "gondola-d-delante")\n')
    build_part(Programa(part="gondola-d-delante", codigo=codigo), None, carpeta,
               _freecadcmd(), perfil=PERFIL)
    return next(carpeta.glob("*.stl"))


def test_la_gondola_con_la_pata_corta_se_imprime_sin_soportes(gondola):
    """Con 70 mm de cuerda, el pie de la pata es más corto que la góndola
    (80): en sus 5 mm de cada punta quedaban en el aire los bordes y el
    agujero de la viga sin tejado (versión 12, 2026-12-01)."""
    from orchestrator.voladizos import como_imprimir
    postura, zonas = como_imprimir(gondola, PERFIL["overhang_max_deg"], PERFIL["bridge_max_mm"])
    assert postura is not None, {k: [round(z.area_mm2) for z in v] for k, v in zonas.items()}


def test_la_pata_construida_tiene_la_cuerda_y_el_grueso_de_su_perfil(gondola):
    """A media pata, lo construido mide lo que dice el diseño: la cuerda,
    interpolada entre la raíz y la punta, y el grueso, el de su NACA."""
    (c0, c1), tc = _pata()
    zv, dv, alto = avion._z_viga(D), D["rotores"]["viga"], _alto_pata()
    arriba, abajo = zv - dv / 2, zv - alto
    z = (arriba + abajo) / 2
    cuerda = c0 + (c1 - c0) * (arriba - z) / (arriba - abajo)
    p = _corte(gondola, z)
    assert p, f"nada de la pieza a z = {z:.1f}"
    xs, ys = [q[0] for q in p], [q[1] for q in p]
    assert max(xs) - min(xs) == pytest.approx(cuerda, abs=1.0)
    assert max(ys) - min(ys) == pytest.approx(tc * cuerda, abs=0.3)
