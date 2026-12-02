"""La cola en V invertida del avión (F13.16 (cola)).

Decidida por él el 2026-12-01: «hagámoslo por estabilidad, que es importante
durante el vuelo, más si hay viento donde voy a hacer pruebas». Una Λ que une
los extremos de las dos vigas, detrás del disco de los rotores traseros.

Los oráculos son cuentas a mano sobre las cifras del diseño, no lo que
devuelve el dimensionado: dónde está el disco de un rotor (su centro y su
radio), el volumen de cola de una V con las proyecciones de Purser y
Campbell (horizontal S·cos²Γ, vertical S·sin²Γ) y el criterio de guiñada que
ya tenía el ala volante. **Supuestos del asistente:** volumen de cola
horizontal 0,35, vertical 0,03 como poco y el margen estático del 10 %.
"""

import json
import math
from pathlib import Path

import pytest

R = json.loads(Path("scripts/avion_vtol.json").read_text(encoding="utf-8"))
D = R["diseno"]
VH_MINIMO, VV_MINIMO = 0.33, 0.03
CN_BETA_MINIMO = 0.001 * 180 / math.pi      # 0,001 por grado, el del ala volante


def test_el_avion_lleva_la_cola_y_ya_no_las_derivas():
    assert "cola" in D, "el diseño no tiene cola"
    assert "deriva" not in D, "con cola, las góndolas traseras llevan pata, no deriva"


def test_la_cola_empieza_detras_del_disco_de_los_rotores_traseros():
    """Si no, la cola, que sube desde la viga, corta el disco de la hélice
    de atrás (la Λ cruza la altura del disco a unos 65 mm de la viga)."""
    c, ro = D["cola"], D["rotores"]
    disco_acaba = ro["x"][1] + ro["helice"] / 2
    assert c["x"] >= disco_acaba + 15, (c["x"], disco_acaba)


def _geometria():
    c, ro = D["cola"], D["rotores"]
    largo = math.hypot(c["alto"], ro["y"])
    gamma = math.atan2(c["alto"], ro["y"])
    s = 2 * largo * c["cuerda"] / 1e6
    brazo = (c["x"] + c["cuerda"] / 4) / 1000 - R["equilibrio"]["cg_x_m"]
    return s, gamma, brazo


def test_la_cola_tiene_volumen_de_cola_horizontal_y_vertical():
    s, gamma, brazo = _geometria()
    vh = s * math.cos(gamma) ** 2 * brazo / (R["area_alar_m2"] * R["cuerda_media_m"])
    vv = s * math.sin(gamma) ** 2 * brazo / (R["area_alar_m2"] * R["envergadura_m"])
    assert vh >= VH_MINIMO, f"volumen horizontal {vh:.3f}"
    assert vv >= VV_MINIMO, f"volumen vertical {vv:.3f}"


def test_la_v_va_a_unos_40_grados():
    _, gamma, _ = _geometria()
    assert math.degrees(gamma) == pytest.approx(40, abs=1.5)


def test_con_cola_es_estable_y_esta_equilibrado():
    eq = R["equilibrio"]
    assert eq["Cn_beta"] >= CN_BETA_MINIMO
    assert eq["margen"] == pytest.approx(0.10, abs=0.005)
    assert abs(eq["Cm"]) < 0.005
    for caso in ("con_carga", "sin_carga"):
        assert eq[caso]["margen"] == pytest.approx(0.10, abs=0.01), caso


def test_las_patas_de_atras_son_como_las_de_delante():
    """Sin derivas, la góndola trasera lleva una pata: la cuerda y el perfil
    de la de delante, y el alto de tren (la hélice de empuje a 30 mm del
    suelo, como antes)."""
    pata = D["pata"]
    assert "alto" in pata
    re = D["empuje"]["helice"] / 2
    from mech_toolkit import avion
    suelo = avion._z_viga(D) - pata["alto"]
    assert D["z_fuselaje"] - re - suelo == pytest.approx(30, abs=3)


# --- Las piezas de la cola, construidas -------------------------------------
# Cada lado son dos paneles (de pie sobre su junta no cabe uno de 477 mm en
# los 330 de alto de la CORE One L+), el timón y la tapa de su servo; la
# góndola trasera lleva pata en vez de deriva.

PIEZAS_COLA = ("cola-d-1", "cola-d-2", "timon-d", "tapa-servo-d-cola")
CAMA = (300.0, 300.0, 330.0)


def test_cada_lado_lleva_dos_paneles_el_timon_y_la_tapa_de_su_servo():
    from mech_toolkit import avion
    ids = {p[0] for p in avion.piezas(D)}
    for lado in "di":
        for id_ in PIEZAS_COLA:
            assert id_.replace("-d", f"-{lado}", 1) in ids, id_
    assert not [i for i in ids if i.startswith("deriva")]


@pytest.fixture(scope="module")
def hechas(tmp_path_factory):
    from orchestrator.build import build_part
    from orchestrator.schemas.programa import Programa
    from tests.test_generators import _freecadcmd
    from tests.test_sondas import PERFIL
    if _freecadcmd() is None:
        pytest.skip("sin freecadcmd")
    base = tmp_path_factory.mktemp("cola")
    out = {}
    for id_ in (*PIEZAS_COLA, "gondola-d-detras"):
        codigo = (f"def construir(kit):\n    diseno = {D!r}\n"
                  f"    return kit.avion_pieza(diseno, {id_!r})\n")
        build_part(Programa(part=id_, codigo=codigo), None, base / id_, _freecadcmd(),
                   perfil=PERFIL)
        out[id_] = base / id_ / f"{id_}.stl"
    return out


def _vertices(stl):
    from orchestrator.voladizos import _malla
    return _malla(stl)[0]


def test_cada_pieza_de_la_cola_se_imprime_sin_soportes_y_cabe_en_su_postura(hechas):
    """La postura sale de la forma (`voladizos.como_imprimir`); lo que mide
    la pieza en ella, de proyectar sus vértices: el alto a lo largo de la
    caída y la huella en el plano de la cama, girada si hace falta."""
    import numpy as np
    from orchestrator.medida import no_cabe_en_la_impresora
    from orchestrator.voladizos import como_imprimir, direccion
    from tests.test_sondas import PERFIL
    for id_ in (*PIEZAS_COLA, "gondola-d-detras"):
        postura, zonas = como_imprimir(hechas[id_], PERFIL["overhang_max_deg"],
                                       PERFIL["bridge_max_mm"])
        assert postura is not None, (id_, {k: [round(z.area_mm2) for z in v][:3]
                                           for k, v in zonas.items()})
        g = np.array(direccion(postura))
        u = np.cross(g, [1.0, 0, 0] if abs(g[0]) < 0.9 else [0, 1.0, 0])
        u /= np.linalg.norm(u)
        w = np.cross(g, u)
        v = _vertices(hechas[id_])
        mide = [float(np.ptp(v @ e)) for e in (u, w, g)]
        assert no_cabe_en_la_impresora(mide, CAMA) == [], (id_, postura, mide)


def test_los_paneles_se_imprimen_de_pie_sobre_su_junta(hechas):
    """La cara de apoyo es la junta: su normal va a lo largo del panel, a
    40° de la horizontal."""
    from orchestrator.voladizos import como_imprimir, direccion
    from tests.test_sondas import PERFIL
    for id_ in ("cola-d-1", "cola-d-2"):
        postura, _ = como_imprimir(hechas[id_], PERFIL["overhang_max_deg"],
                                   PERFIL["bridge_max_mm"])
        g = direccion(postura)
        assert abs(g[0]) < 0.01 and math.degrees(math.atan2(abs(g[2]), abs(g[1]))) == \
            pytest.approx(40, abs=1.5), (id_, postura)


def test_el_pie_abraza_el_final_de_la_viga(hechas):
    """En el panel de abajo, alrededor del eje de la viga y a 10 mm de su
    punta, hay material a todo su alrededor, a más del radio del tubo y a
    menos de radio + 4 mm."""
    import numpy as np
    from mech_toolkit import avion
    viga = next(t for t in avion.tubos(D) if t["id"] == "viga-cola-d")
    x = viga["a"][0] - 10
    y, z = viga["a"][1], viga["a"][2]
    v = _vertices(hechas["cola-d-1"])
    cerca = v[np.abs(v[:, 0] - x) < 12]
    r = np.hypot(cerca[:, 1] - y, cerca[:, 2] - z)
    angulo = np.degrees(np.arctan2(cerca[:, 2] - z, cerca[:, 1] - y))
    radio = viga["diametro"] / 2
    anillo = (r > radio) & (r < radio + 4)
    cubre = np.unique(np.floor(angulo[anillo] / 30))
    assert len(cubre) == 12, sorted(cubre)
    assert r.min() >= radio, r.min()


def test_los_paneles_de_arriba_se_juntan_en_la_cima(hechas):
    """El de la derecha acaba en el plano y = 0 (el izquierdo es su reflejo),
    y llega a la cima de la Λ."""
    v = _vertices(hechas["cola-d-2"])
    from mech_toolkit import avion
    assert v[:, 1].min() == pytest.approx(0, abs=0.05)
    assert v[:, 2].max() >= avion._z_viga(D) + D["cola"]["alto"]


def test_el_timon_se_mueve_25_grados_a_cada_lado():
    """Como los elevones (F13.10 (mandos)): ±25° libres como poco."""
    from mech_toolkit import avion
    dl, alto = avion._cola_local(D, 1)
    for y in (10.0, alto / 2, avion.cola_punta_del_pie(D) - 5):
        assert avion.recorrido_elevon(dl, y) >= 25, y


def test_la_pata_trasera_deja_la_helice_de_empuje_a_30_mm(hechas):
    """Lo más bajo de la góndola trasera, su pata, a 30 mm bajo la hélice."""
    v = _vertices(hechas["gondola-d-detras"])
    re = D["empuje"]["helice"] / 2
    assert D["z_fuselaje"] - re - v[:, 2].min() == pytest.approx(30, abs=3)
