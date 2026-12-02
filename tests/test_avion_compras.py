"""El ala volante se dimensiona con lo que él compra en Amazon.

Él, el 2026-11-16: «usemos motores y bateria que pueda comprar en amazon». Y
el 2026-11-18, al ver 7 kg, pidió la lista de compras sección a sección, con
pesos de Amazon y que llegue a Guatemala, y la aprobó: «porque no una bateria
de 10Ah 6s?», «Usa 600kv y helices mas grandes» y «Con el de 660KV». La meta,
«vuelo de casi 1 hora».

Lo esperado viene de los anuncios (el peso de la batería, el empuje de la
hélice de 15″ en la tabla de banco de MAD) y de lo que él pidió, no del
dimensionado.
"""

import json
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def r():
    return json.loads((RAIZ / "scripts" / "avion_vtol.json").read_text(encoding="utf-8"))


def test_la_bateria_es_una_lipo_6s_de_10000_mah(r):
    """22,2 V × 10 Ah = 222 Wh; pesa 1 248 g según la descripción de su
    anuncio (la ficha dice «50 g», imposible)."""
    assert r["bateria"]["serie"] == 6
    assert r["bateria"]["mAh"] == 10000
    assert r["bateria"]["Wh"] == pytest.approx(222.0, abs=0.1)
    assert r["masa_kg"]["batería LiPo 6S 10 000 mAh"] == pytest.approx(1.248, abs=0.001)


def test_vuela_casi_una_hora(r):
    """«vuelo de casi 1 hora»: 48 minutos como poco (criterio del asistente
    para «casi»)."""
    assert r["autonomia_h"] >= 0.8


def test_los_motores_de_subir_son_de_660kv_con_helice_de_15(r):
    """«Con el de 660KV», con la hélice de 15″ de la lista. Limitado al 65 %
    gira la hélice como el MAD 5005 de 440 KV a fondo: 3 024 g en la tabla
    de banco de MAD, al nivel del mar."""
    assert r["rotores"]["helice_vtol_pulg"] == 15
    assert r["vtol"]["empuje_max_por_motor_kg"] == pytest.approx(3.0)
    assert any("660KV" in c["que"] for c in r["compras"])


def test_los_cuatro_rotores_levantan_el_avion_con_margen_a_1500_m(r):
    """Cuatro hélices de 3 kg al nivel del mar empujan a 1 500 m lo que pesa
    allí el aire, 1,058 de 1,225 kg/m³ (atmósfera estándar): 1,5 veces el
    peso como poco (criterio del asistente; con menos no queda para corregir
    una ráfaga)."""
    assert 4 * r["vtol"]["empuje_max_por_motor_kg"] * 1.058 / 1.225 / r["masa_kg"]["total"] >= 1.5


def test_cada_compra_se_encuentra_en_amazon(r):
    assert r["compras"], "no hay lista de compras"
    for c in r["compras"]:
        assert c["url"].startswith("https://www.amazon.com/"), c
        assert c["cantidad"] >= 1, c


def test_ningun_tubo_de_carbono_pasa_del_metro_que_se_vende(r):
    """En Amazon los tubos de Ø16, Ø10 y Ø6 se venden de 1000 mm."""
    for nombre, largo in r["tubos_mm"].items():
        assert largo <= 1000, (nombre, largo)


def test_la_varilla_de_o2_alcanza_para_las_guias(r):
    """La varilla maciza de Ø2 se vende de 500 mm. Con la cama grande cada
    elevón es una pieza y ya no lleva varilla: solo las guías del cuerpo
    central (él: «Sí, añádelas», 2026-11-16), un trozo de 18 mm en cada una,
    tres o cuatro por corte."""
    compra = next(c for c in r["compras"] if "Ø2" in c["que"])
    largo = r["tubos_mm"]["varilla Ø2"]
    assert largo % 18 == pytest.approx(0, abs=0.01) and largo >= 3 * 18, largo
    assert largo <= compra["cantidad"] * 500, (largo, compra)


def test_lo_que_pide_el_diseno_esta_en_la_lista(r):
    """F13.13 (compras): al compararlo con el Stallion (2026-11-18) faltaban
    bisagras, cuernos, varillas, tornillería y pegamento, y con las alas
    desmontables hacen falta además los manguitos y un conector por ala para
    los cables de sus servos. Cada cosa que el diseño pide, con su línea."""
    d = r["diseno"]
    hace_falta = {"pegamento CA": "CA", "epoxi": "epoxi"}
    if d.get("mandos"):
        hace_falta.update({"bisagras": "bisagras", "cuernos y varillas": "cuernos",
                           "tornillos de los cuernos": "M2"})
    if d.get("desmontable") or d.get("pilon_atornillado"):
        hace_falta["tornillos y tuercas M3"] = "M3"
    if d.get("desmontable"):
        hace_falta.update({"manguitos": "12 × 10", "conector de los servos": "MPX"})
    textos = " ".join(c["que"] for c in r["compras"])
    faltan = [que for que, clave in hace_falta.items() if clave not in textos]
    assert faltan == []


def test_el_manguito_sale_del_tubo_de_12_que_se_vende(r):
    """El 12 × 10 se vende en Amazon de 500 mm (ARRIS, cuatro tubos): cada
    manguito (lo que mide uno), de uno."""
    if "manguito Ø12" in r["tubos_mm"]:
        assert r["tubos_mm"]["manguito Ø12"] <= 500


def test_con_cola_e_insertos_la_lista_trae_lo_suyo(r):
    """F13.16 (cola) y F13.17 (insertos), el 2026-12-01: «usemos la cola en v
    invertida» e «incluyelos en donde tenga sentido». La cola son dos servos
    más (seis, y el MG90D viene de 4 en 4) y dos trozos de viga de Ø16 que no
    salen del sobrante de las otras dos (1000 − 749 = 251 < 368); los
    insertos se meten con el soldador y el tornillo que rosca en latón y
    vibra, con fijatornillos."""
    d = r["diseno"]
    textos = " ".join(c["que"] for c in r["compras"])
    if d.get("insertos"):
        assert "inserto" in textos.lower()
        assert "fijatornillos" in textos.lower()
    if d.get("cola"):
        servos = next(c for c in r["compras"] if "MG90D" in c["que"])
        assert 4 * servos["cantidad"] >= 6
        vigas = next(c for c in r["compras"] if "16 × 12" in c["que"])
        # Cada trozo, de un tubo de 1 m: a lo sumo dos trozos de cola por tubo.
        largos = sorted((v for k, v in r["tubos_mm"].items() if "Ø16" in k), reverse=True)
        tubos = []
        for largo in largos * 2:                  # izquierda y derecha
            for i, libre in enumerate(tubos):
                if libre >= largo:
                    tubos[i] -= largo
                    break
            else:
                tubos.append(1000 - largo)
        assert vigas["cantidad"] >= len(tubos), (largos, vigas)
