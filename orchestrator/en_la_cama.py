"""Cada pieza de un invento, colocada como se imprime.

Las piezas se guardan como van montadas: así se miden los choques y se dibuja
el invento. Pero el usuario las imprime, y el 2026-12-01, al pasarle el primer
tramo del ala del avión (353 × 213 × 41 mm, para la cama de 300 × 300 × 330
de su CORE One L+), preguntó si era a propósito que no cupiera: solo entra de
pie sobre su raíz y girado 45°, y eso no lo decía nada.

Aquí se busca, pieza a pieza, una postura en la que se imprima sin soportes
(`voladizos`) y que además quepa en la cama, girándola sobre ella si hace
falta, y se escribe la pieza ya colocada en `imprimir/`. Las dos cosas se
miden juntas a propósito: el banco pregunta por separado si cabe en alguna
postura (`medida.no_cabe_en_la_impresora`) y si se imprime sin soportes en
alguna, y una pieza puede caber solo tumbada y no pedir soportes solo de pie.

Nada se lamina (decidido por el usuario el 2026-11-13): se coloca la malla y
la persona la abre en su laminador.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
from dataclasses import dataclass
from pathlib import Path

from orchestrator import voladizos

CARPETA = "imprimir"


class NoSeColoca(ValueError):
    """No hay postura en la que la pieza quepa y se imprima sin soportes."""


@dataclass(frozen=True)
class Colocada:
    pieza: str
    postura: str
    """La cara del dibujo que va a la cama, como en `voladizos.POSTURAS`."""
    giro_deg: float
    """Lo que se giró sobre la cama para que entre."""
    mide_mm: tuple[float, float, float]
    margen_mm: float
    """Lo que sobra, como poco, entre la pieza y el borde de la cama."""
    material: str = ""


def _triangulos(stl: Path):
    from orchestrator.tornilleria import _triangulos as leer
    return leer(str(stl), Path(stl).stat().st_mtime)


def _a_la_cama(d) -> "np.ndarray":
    """El giro que lleva la dirección `d` (lo que mira a la cama) a −z."""
    import numpy as np
    a = np.array(d, float) / np.linalg.norm(d)
    b = np.array([0.0, 0.0, -1.0])
    c = float(a @ b)
    if c > 1 - 1e-9:
        return np.eye(3)
    if c < -1 + 1e-9:
        return np.diag([1.0, -1.0, -1.0])
    v = np.cross(a, b)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k * ((1 - c) / float(v @ v))


def _mejor_giro(xy, ancho, fondo):
    """(grados, margen) del giro sobre la cama que deja más sitio hasta el
    borde, o None si en ninguno entra. Se prueba cada cuarto de grado."""
    import numpy as np
    xy = np.unique(np.round(xy, 2), axis=0)
    mejor = None
    for k in range(720):
        t = math.radians(k / 4)
        x = xy[:, 0] * math.cos(t) - xy[:, 1] * math.sin(t)
        y = xy[:, 0] * math.sin(t) + xy[:, 1] * math.cos(t)
        margen = min(ancho - float(np.ptp(x)), fondo - float(np.ptp(y))) / 2
        # Con el mismo margen se queda el giro más pequeño: una pieza cuadrada,
        # recta y no a 90°.
        if margen >= -0.005 and (mejor is None or margen > mejor[1] + 0.01):
            mejor = (k / 4, margen)
    return mejor


def _escribir(destino: Path, tri, cabecera: str) -> None:
    import numpy as np
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    largo = np.linalg.norm(n, axis=1)
    n = n / np.where(largo > 0, largo, 1)[:, None]
    filas = np.zeros(len(tri), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)),
                                               ("a", "<u2")]))
    filas["n"], filas["v"] = n, tri
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(cabecera.encode("ascii", "replace")[:80].ljust(80, b" ")
                        + struct.pack("<I", len(tri)) + filas.tobytes())


def colocar(stl: Path, destino: Path, cama_mm, perfil: dict, material: str = "") -> Colocada:
    """Escribe en `destino` la pieza de `stl` como se imprime: sobre la cama
    (z desde 0), centrada y girada sobre ella para que quepa con el mayor
    margen. La postura es la primera, en el orden de `voladizos.como_imprimir`,
    en la que nada vuela y cabe."""
    import numpy as np
    stl, destino = Path(stl), Path(destino)
    ancho, fondo, alto = (float(c) for c in cama_mm)
    angulo, puente = perfil["overhang_max_deg"], perfil["bridge_max_mm"]
    capa = perfil.get("layer_height_mm") or voladizos.CAPA_MM
    tri = _triangulos(stl)
    vistas = []
    posturas = list(voladizos.POSTURAS)
    probadas_caras = False
    i = 0
    while i < len(posturas):
        q = posturas[i]
        i += 1
        zonas = voladizos.voladizos(stl, q, angulo, puente, capa)
        r = _a_la_cama(voladizos.direccion(q))
        v = tri.reshape(-1, 3) @ r.T
        mide = tuple(round(float(c), 1) for c in np.ptp(v, axis=0))
        giro = _mejor_giro(v[:, :2], ancho, fondo) if mide[2] <= alto + 0.05 else None
        vistas.append((q, bool(zonas), mide, giro is not None))
        if not zonas and giro is not None:
            g, margen = giro
            t = math.radians(g)
            rz = np.array([[math.cos(t), -math.sin(t), 0], [math.sin(t), math.cos(t), 0],
                           [0, 0, 1]])
            v = v @ rz.T
            v[:, 2] -= v[:, 2].min()
            v[:, :2] += np.array([ancho / 2, fondo / 2]) - (v[:, :2].min(0) + v[:, :2].max(0)) / 2
            mide = tuple(round(float(c), 1) for c in np.ptp(v, axis=0))
            _escribir(destino, v.reshape(-1, 3, 3),
                      f"{stl.stem}: {q} a la cama, girada {g:g} grados")
            return Colocada(stl.stem, q, g, mide, round(margen, 1), material)
        if i == len(posturas) and not probadas_caras:
            probadas_caras = True
            posturas += voladizos.caras_de_apoyo(stl)
    cuentas = "; ".join(
        f"sobre {q} mide {' × '.join(f'{c:g}' for c in m)} mm"
        f"{', pide soportes' if vuela else ''}{'' if cabe else ', no cabe'}"
        for q, vuela, m, cabe in vistas)
    raise NoSeColoca(
        f"{stl.stem}: no hay postura en la que quepa en la cama de "
        f"{ancho:g} × {fondo:g} × {alto:g} mm y se imprima sin soportes ({cuentas})")


def _stl_de(nodo: Path) -> Path | None:
    suyos = sorted((nodo / "parts").glob(f"*/{nodo.name}.stl"))
    return suyos[0] if len(suyos) == 1 else None


def _palabras(postura: str) -> str:
    if postura in voladizos.POSTURAS:
        return f"la cara que en el invento mira a {postura}"
    return f"su cara plana inclinada {postura[5:]}"


def preparar(proyecto: Path, cama_mm, perfil: dict) -> tuple[list[Colocada], dict[str, str]]:
    """Coloca cada pieza del proyecto en `imprimir/<pieza>.stl` y escribe
    `imprimir/LEEME.md` con cómo va cada una y cuáles no se pudieron colocar."""
    proyecto = Path(proyecto)
    materiales = {}
    masas = proyecto / "masas.json"
    if masas.exists():
        piezas = json.loads(masas.read_text(encoding="utf-8")).get("piezas", {})
        materiales = {k: v.get("material", "") for k, v in piezas.items()}
    hechas, fallan = [], {}
    for nodo in sorted(p for p in (proyecto / "nodos").iterdir() if p.is_dir()):
        stl = _stl_de(nodo)
        if stl is None:
            continue
        try:
            hechas.append(colocar(stl, proyecto / CARPETA / stl.name, cama_mm, perfil,
                                  materiales.get(nodo.name, "")))
        except NoSeColoca as e:
            fallan[nodo.name] = str(e)
    x, y, z = cama_mm
    lineas = [
        f"# Las piezas, colocadas para una cama de {x:g} × {y:g} × {z:g} mm",
        "",
        "Cada STL está ya sobre la cama, centrado y girado como entra sin soportes: "
        "ábrelo en el laminador y no lo gires. Lo escribe `orchestrator/en_la_cama.py`.",
        "",
        "| Pieza | Material | Va a la cama | Girada | Mide (mm) | Sobra hasta el borde |",
        "|---|---|---|---|---|---|",
    ]
    for c in sorted(hechas, key=lambda c: (c.material, c.pieza)):
        lineas.append(f"| `{c.pieza}` | {c.material or '—'} | {_palabras(c.postura)} | "
                      f"{c.giro_deg:g}° | {' × '.join(f'{v:g}' for v in c.mide_mm)} | "
                      f"{c.margen_mm:g} mm |")
    if fallan:
        lineas += ["", "## No se pudieron colocar", ""]
        lineas += [f"- `{k}`: {v}" for k, v in fallan.items()]
    (proyecto / CARPETA).mkdir(exist_ok=True)
    (proyecto / CARPETA / "LEEME.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return hechas, fallan


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Coloca cada pieza de un proyecto como se imprime.")
    ap.add_argument("proyecto", type=Path)
    ap.add_argument("--cama", type=float, nargs=3, metavar=("X", "Y", "Z"),
                    help="la cama en mm; si no, la de la impresora del perfil activo")
    a = ap.parse_args(argv)
    from orchestrator.impresion import perfil_activo
    datos = perfil_activo(Path(".")).datos
    cama = a.cama or tuple(datos["bed_mm"][k] for k in "xyz")
    hechas, fallan = preparar(a.proyecto, cama, datos)
    for c in hechas:
        print(f"{c.pieza}: {c.postura}, girada {c.giro_deg:g}°, mide {c.mide_mm}, "
              f"sobran {c.margen_mm:g} mm")
    for k, v in fallan.items():
        print(f"NO SE COLOCA {v}")
    print(f"{len(hechas)} colocadas, {len(fallan)} sin colocar, en {a.proyecto / CARPETA}")
    return 1 if fallan else 0


if __name__ == "__main__":
    raise SystemExit(main())
