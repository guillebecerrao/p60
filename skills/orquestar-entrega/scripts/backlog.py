#!/usr/bin/env python3
"""Backlog en archivos: estados con traza, tablero generado, métricas y chequeo de deriva.

Sin dependencias (solo biblioteca estándar de Python 3.9+). Trabaja sobre una carpeta con esta forma:

  backlog/
    BACKLOG.md          tablero; este script escribe solo entre sus marcadores
    PERFIL.md           reglas del proyecto (ver templates/perfil.md)
    aprendizajes.md
    items/BL-NNN-slug.md
    epicas/EP-NNN-slug/BL-NNN-slug.md

Uso:
  backlog.py nuevo "Título del ítem" [--tipo fix] [--via urgencia --acepta Ana] [--padre EP-001] [--estado borrador] [--origen TEXTO]
  backlog.py mover BL-012 en-curso [--rama feat/x --worktree RUTA --agente ID --carril 2] [--pr 110] [--lote 2026-10-23] [--release v1.4]
  backlog.py mover BL-012 aprobado [--por Ana]          (estados de la persona responsable; por defecto, la del perfil)
  backlog.py mover BL-012 en-prod --forzar "motivo"     (salto fuera del flujo, queda en el historial)
  backlog.py retrabajo BL-012 "qué se corrigió y por qué"
  backlog.py tablero [--escribir]
  backlog.py metricas [--json]
  backlog.py chequeo [--dias-en-curso 3] [--limite-validar 3] [--dias-perfil 14]

--dir RUTA elige la carpeta (por defecto: ./backlog o <raíz git>/backlog).
`chequeo` termina con código 1 si encuentra algo, para poder usarlo en un hook o en CI.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

FLUJO = ["borrador", "aclarando", "propuesto", "aprobado", "en-curso", "en-revision", "en-validacion", "validado", "en-prod"]
LATERALES = ["pospuesto", "descartado", "bloqueado-humano", "externo"]
# Nombre alternativo para proyectos cuya validación ocurre en un entorno llamado staging.
ALIAS = {"en-staging": "en-validacion"}

COLUMNA = {
    "borrador": "Ideas", "pospuesto": "Ideas",
    "aclarando": "Refinar", "propuesto": "Refinar",
    "aprobado": "Listo",
    "en-curso": "En curso", "bloqueado-humano": "En curso",
    "en-revision": "Revisión",
    "en-validacion": "Validar",
    "validado": "Validado",
    "en-prod": "Prod",
}
COLUMNAS = ["Refinar", "Listo", "En curso", "Revisión", "Validar", "Validado", "Prod", "Ideas"]
VIAS = ["evidencia", "mantenimiento", "urgencia", "apuesta"]
# Ítems que ya no cuentan para la traza: lo descartado, lo pospuesto y las ideas sin trabajar.
FUERA_DE_TRAZA = {"borrador", "pospuesto", "descartado"}
# Estados que mueve la persona responsable (references/estados.md §1): el historial registra quién.
DEL_RESPONSABLE = {"aprobado", "validado", "pospuesto", "descartado"}
ASIGNACION = ["carril", "agente", "worktree", "rama"]
INICIO, FIN = "<!-- tablero:inicio -->", "<!-- tablero:fin -->"
HOY = dt.date.today


def canon(estado: str) -> str:
    return ALIAS.get(estado, estado)


def carpeta(arg: str | None) -> Path:
    if arg:
        return Path(arg).resolve()
    aqui = Path.cwd() / "backlog"
    if aqui.is_dir():
        return aqui
    raiz = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False).stdout.strip()
    if raiz and (Path(raiz) / "backlog").is_dir():
        return Path(raiz) / "backlog"
    sys.exit("No encuentro la carpeta del backlog. Usa --dir RUTA.")


def archivos(base: Path) -> list[Path]:
    return sorted([*base.glob("items/BL-*.md"), *base.glob("epicas/*/BL-*.md")], key=lambda f: numero(f.name))


def numero(nombre: str) -> int:
    m = re.search(r"BL-(\d+)", nombre)
    return int(m.group(1)) if m else 0


def separar(texto: str) -> tuple[str, str] | None:
    m = re.match(r"^---\n(.*?\n)---\n?(.*)$", texto, re.S)
    return (m.group(1), m.group(2)) if m else None


def campo(fm: str, clave: str) -> str:
    """Valor de una clave de primer nivel, sin comillas ni comentario final."""
    m = re.search(rf"^{clave}:[ \t]*(.*)$", fm, re.M)
    if not m:
        return ""
    v = re.sub(r"(^|\s+)#.*$", "", m.group(1)).strip()  # comentario, también con valor vacío
    return v.strip("\"'")


def subcampo(fm: str, clave: str) -> str:
    """Valor dentro de un dict YAML en línea o en bloque. Vacío si es null."""
    m = re.search(rf"\b{clave}:[ \t]*([^\n]*?)\s*(?:,\s*[a-z_]+:|\}}|$)", fm, re.M)
    v = m.group(1).strip().strip("\"'") if m else ""
    return "" if v in ("", "null", "~") else v


def fecha(v: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(v[:10])
    except (TypeError, ValueError):
        return None


def poner(fm: str, clave: str, valor: str) -> str:
    linea = f"{clave}: {valor}"
    if re.search(rf"^{clave}:.*$", fm, re.M):
        return re.sub(rf"^{clave}:.*$", lambda _: linea, fm, count=1, flags=re.M)
    return fm.rstrip("\n") + "\n" + linea + "\n"


def leer(f: Path) -> dict:
    partes = separar(f.read_text(encoding="utf-8"))
    if not partes:
        return {"archivo": f, "invalido": True, "id": f.name[:6], "estado": ""}
    fm = partes[0]
    hist = re.findall(r"\{estado:\s*([\w-]+),\s*fecha:\s*([0-9T:\-]+)", fm)
    etapas: dict[str, dt.date] = {}
    for est, cuando in hist:
        d = fecha(cuando)
        if d:
            etapas.setdefault(canon(est), d)
    actualizado = fecha(campo(fm, "actualizado"))
    estado = canon(campo(fm, "estado"))
    if estado == "en-prod" and "en-prod" not in etapas and actualizado:
        etapas["en-prod"] = actualizado  # ítems anteriores al historial
    rt = campo(fm, "retrabajos")
    return {
        "archivo": f,
        "id": campo(fm, "id") or f.name.split("-slug")[0],
        "titulo": campo(fm, "titulo"),
        "slug": re.sub(r"^BL-\d+-", "", f.stem),
        "estado": estado,
        "creado": fecha(campo(fm, "creado")),
        "actualizado": actualizado,
        "retrabajos": int(rt) if rt.isdigit() else 0,
        "lote": campo(fm, "lote"),
        "via": "" if campo(fm, "via") in ("", "null", "~") else campo(fm, "via"),
        "acepta": "" if campo(fm, "acepta") in ("", "null", "~") else campo(fm, "acepta"),
        "objetivo": subcampo(fm, "objetivo"),
        "origen": subcampo(fm, "origen"),
        "experimento": subcampo(fm, "experimento"),
        "senal": subcampo(fm, "senal"),
        "revisar": fecha(subcampo(fm, "revisar")),
        "observado": subcampo(fm, "observado"),
        "etapas": etapas,
    }


def items(base: Path) -> list[dict]:
    return [leer(f) for f in archivos(base)]


def con_traza(base: Path) -> bool:
    """El tablero cuenta la traza al OST solo si el perfil declara un context repo o el modo P60."""
    f = base / "PERFIL.md"
    partes = separar(f.read_text(encoding="utf-8")) if f.exists() else None
    if not partes:
        return False
    return campo(partes[0], "modo") == "p60" or bool(campo(partes[0], "contexto"))


def etiqueta(r: dict) -> str:
    return f"{r['id']} · {r['slug'][:28].rstrip('-')}"


# --- comandos ---------------------------------------------------------------------------------


def slugify(titulo: str) -> str:
    s = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode().lower()
    return "-".join(re.findall(r"[a-z0-9]+", s)[:5]) or "item"


def cmd_nuevo(base: Path, a) -> int:
    nums = [numero(f.name) for f in archivos(base)]
    nid = f"BL-{(max(nums) if nums else 0) + 1:03d}"
    destino = base / "items"
    if a.padre:
        cand = sorted(base.glob(f"epicas/{a.padre}*"))
        if not cand:
            sys.exit(f"No existe la carpeta de la épica {a.padre}.")
        destino = cand[0]
    destino.mkdir(parents=True, exist_ok=True)
    hoy = HOY().isoformat()
    ahora = dt.datetime.now().isoformat(timespec="minutes")
    plantilla = Path(__file__).resolve().parent.parent / "templates" / "item.md"
    texto = plantilla.read_text(encoding="utf-8")
    fm, cuerpo = separar(texto)  # type: ignore[misc]
    for clave, valor in (
        ("id", nid),
        ("titulo", json.dumps(a.titulo, ensure_ascii=False)),
        ("tipo", a.tipo),
        ("via", a.via or "null"),
        ("acepta", json.dumps(a.acepta, ensure_ascii=False) if a.acepta else "null"),
        ("padre", a.padre or "null"),
        ("estado", a.estado),
        ("creado", hoy),
        ("actualizado", hoy),
    ):
        fm = poner(fm, clave, valor)
    fm = re.sub(r"^historial:.*$", lambda _: f"historial:\n  - {{estado: {a.estado}, fecha: {ahora}}}", fm, count=1, flags=re.M)
    if a.origen:
        fm = re.sub(r"\borigen:[ \t]*(null|~)?", lambda _: f"origen: {json.dumps(a.origen, ensure_ascii=False)}", fm, count=1)
    cuerpo = cuerpo.replace("AAAA-MM-DD — creado (origen).", f"{hoy} — creado ({a.origen or 'chat'}).")
    f = destino / f"{nid}-{slugify(a.titulo)}.md"
    f.write_text(f"---\n{fm}---\n{cuerpo}", encoding="utf-8")
    print(f.relative_to(base.parent) if base.parent in f.parents else f)
    return 0


def localizar(base: Path, iid: str) -> Path:
    hallados = [f for f in archivos(base) if f.name.startswith(f"{iid}-")]
    if len(hallados) != 1:
        sys.exit(f"No encuentro un único archivo para {iid} (hallados: {len(hallados)}).")
    return hallados[0]


def responsable(base: Path) -> str:
    perfil = base / "PERFIL.md"
    if not perfil.is_file():
        return ""
    m = re.search(r"^\s*-\s*\*\*Responsable:\*\*[ \t]*([^\n.]*)", perfil.read_text(encoding="utf-8"), re.M)
    nombre = m.group(1).strip() if m else ""
    return "" if nombre.lower() in ("", "nombre") else nombre


def salto_invalido(fm: str, destino: str) -> str | None:
    """Por qué el cambio de estado se sale del flujo, o None si es válido.

    Retroceder siempre se puede (retrabajo, volver a refinar) y los laterales se alcanzan desde cualquier estado.
    Antes de `aprobado` se puede avanzar de un salto hasta `aprobado` (la orden directa); desde ahí, de a un paso,
    para que cada etapa quede con fecha en el historial y nadie salte la validación.
    """
    actual = canon(campo(fm, "estado"))
    if actual in LATERALES:  # vuelve de un lateral: cuenta el último estado del flujo
        previos = [canon(e) for e in re.findall(r"\{estado:\s*([\w-]+)", fm) if canon(e) in FLUJO]
        actual = previos[-1] if previos else ""
    if destino in LATERALES or actual not in FLUJO:
        return None
    i, j = FLUJO.index(actual), FLUJO.index(destino)
    if j <= i + 1 or j <= FLUJO.index("aprobado"):
        return None
    return f"de {actual} a {destino} salta {', '.join(FLUJO[i + 1:j])}"


def cmd_mover(base: Path, a) -> int:
    if a.estado and a.estado not in FLUJO + LATERALES + list(ALIAS):
        sys.exit(f"Estado desconocido: {a.estado}. Válidos: {', '.join(FLUJO + LATERALES)}")
    f = localizar(base, a.id)
    partes = separar(f.read_text(encoding="utf-8"))
    if not partes:
        sys.exit(f"{f.name} no tiene frontmatter.")
    fm, cuerpo = partes
    ahora = dt.datetime.now().isoformat(timespec="minutes")
    if a.estado:
        destino = canon(a.estado)
        motivo = salto_invalido(fm, destino)
        if motivo and not a.forzar:
            sys.exit(f"{a.id}: {motivo}. Muévelo paso a paso o usa --forzar \"motivo\".")
        por = a.por or (responsable(base) if destino in DEL_RESPONSABLE else "")
        if destino in DEL_RESPONSABLE and not por:
            sys.exit(f"{a.id}: «{destino}» lo decide la persona responsable. Indica quién con --por NOMBRE "
                     "o escribe «Responsable» en PERFIL.md.")
        extra = f", por: {json.dumps(por, ensure_ascii=False)}" if por else ""
        if motivo:
            extra += f", forzado: {json.dumps(a.forzar, ensure_ascii=False)}"
        fm = re.sub(r"^historial:\s*\[\s*\].*$", "historial:", fm, flags=re.M)
        if not re.search(r"^historial:", fm, re.M):
            fm = fm.rstrip("\n") + "\nhistorial:\n"
        entrada = f"  - {{estado: {a.estado}, fecha: {ahora}{extra}}}\n"
        fm = re.sub(r"(^historial:[ \t]*\n(?:  - .*\n)*)", lambda m: m.group(1) + entrada, fm, count=1, flags=re.M)
        fm = poner(fm, "estado", a.estado)
        fm = poner(fm, "actualizado", ahora[:10])
        if canon(a.estado) == "en-prod" and not subcampo(fm, "revisar"):
            revisar = (HOY() + dt.timedelta(days=7)).isoformat()
            fm = re.sub(r"\brevisar:[ \t]*(null|~)?", lambda _: f"revisar: {revisar}", fm, count=1)
    for clave in ASIGNACION:
        valor = getattr(a, clave)
        if valor:
            fm = re.sub(rf"(^asignacion:.*?\b{clave}:[ \t]*)[^,}}\n]*", lambda m: m.group(1) + json.dumps(valor, ensure_ascii=False),
                        fm, count=1, flags=re.M)
    if a.pr:
        m = re.search(r"^prs:\s*\[(.*?)\]", fm, re.M)
        previos = [int(x) for x in re.findall(r"\d+", m.group(1))] if m else []
        fm = poner(fm, "prs", "[" + ", ".join(str(p) for p in previos + [p for p in a.pr if p not in previos]) + "]")
    if a.lote:
        fm = poner(fm, "lote", a.lote)
    if a.release:
        fm = poner(fm, "release", a.release)
    f.write_text(f"---\n{fm}---\n{cuerpo}", encoding="utf-8")
    print(f"{a.id}: {a.estado or '(sin cambio de estado)'}")
    return 0


def cmd_retrabajo(base: Path, a) -> int:
    f = localizar(base, a.id)
    partes = separar(f.read_text(encoding="utf-8"))
    if not partes:
        sys.exit(f"{f.name} no tiene frontmatter.")
    fm, cuerpo = partes
    n = campo(fm, "retrabajos")
    total = (int(n) if n.isdigit() else 0) + 1
    fm = poner(fm, "retrabajos", str(total))
    fm = poner(fm, "actualizado", HOY().isoformat())
    linea = f"- {HOY().isoformat()} — retrabajo {total}: {a.nota}\n"
    if "## Registro" in cuerpo:
        cuerpo = cuerpo.rstrip("\n") + "\n" + linea
    else:
        cuerpo = cuerpo.rstrip("\n") + "\n\n## Registro\n\n" + linea
    f.write_text(f"---\n{fm}---\n{cuerpo}", encoding="utf-8")
    print(f"{a.id}: retrabajo {total}")
    return 0


def render_tablero(filas: list[dict], traza: bool = False) -> str:
    por: dict[str, list[dict]] = {c: [] for c in COLUMNAS}
    for r in filas:
        col = COLUMNA.get(r["estado"])
        if col:
            por[col].append(r)
    salida = ["| Columna | N.º | Ítems |", "|---|---|---|"]
    for c in COLUMNAS:
        lista = por[c]
        if c == "Prod":
            recientes = sorted(lista, key=lambda r: r["etapas"].get("en-prod") or dt.date.min)[-5:]
            texto = "; ".join(etiqueta(r) for r in reversed(recientes))
            texto = f"últimos: {texto}" if texto else "—"
        elif c == "Ideas":
            texto = "ver `items/`" if lista else "—"
        else:
            texto = "; ".join(etiqueta(r) + (" (bloqueado)" if r["estado"] == "bloqueado-humano" else "") for r in lista) or "—"
        salida.append(f"| {c} | {len(lista)} | {texto} |")
    activos = [r for r in filas if r["estado"] not in FUERA_DE_TRAZA]
    if activos:
        conteo = {v: sum(1 for r in activos if r["via"] == v) for v in VIAS}
        sin_via = sum(1 for r in activos if r["via"] not in VIAS)
        partes = [f"{v} {n}" for v, n in conteo.items() if n] + ([f"sin vía {sin_via}"] if sin_via else [])
        salida += ["", f"**Por vía** (sin ideas ni descartados): {' · '.join(partes)}."]
        if traza:  # las vías declaradas fuera de evidencia ya se ven en «Por vía»
            n = sum(1 for r in activos if not r["objetivo"] and r["via"] in ("evidencia", ""))
            salida.append(f"**Sin traza al OST** (evidencia o sin vía): {n} de {len(activos)}.")
    return "\n".join(salida)


def tablero_en_archivo(base: Path) -> str | None:
    f = base / "BACKLOG.md"
    if not f.exists():
        return None
    t = f.read_text(encoding="utf-8")
    m = re.search(re.escape(INICIO) + r"\n(.*?)\n" + re.escape(FIN), t, re.S)
    return m.group(1) if m else None


def cmd_tablero(base: Path, a) -> int:
    tabla = render_tablero(items(base), con_traza(base))
    if not a.escribir:
        print(tabla)
        return 0
    f = base / "BACKLOG.md"
    bloque = f"{INICIO}\n{tabla}\n{FIN}"
    t = f.read_text(encoding="utf-8") if f.exists() else "# Backlog\n"
    if INICIO in t and FIN in t:
        t = re.sub(re.escape(INICIO) + r".*?" + re.escape(FIN), lambda _: bloque, t, flags=re.S)
    else:
        t = t.rstrip("\n") + "\n\n## Tablero\n\n" + bloque + "\n"
    f.write_text(t, encoding="utf-8")
    print(f"Tablero escrito en {f}")
    return 0


def p85(vals: list[float]) -> float | None:
    v = sorted(vals)
    return v[min(len(v) - 1, round(0.85 * (len(v) - 1)))] if v else None


def calcular(filas: list[dict], traza: bool = False) -> dict:
    hoy = HOY()
    desde = hoy - dt.timedelta(days=28)
    prod = [r for r in filas if r["estado"] == "en-prod"]
    entrega = [(r["etapas"]["en-prod"] - r["creado"]).days for r in prod if r["creado"] and "en-prod" in r["etapas"]]
    ciclo = [(r["etapas"]["en-prod"] - r["etapas"]["aprobado"]).days for r in prod if "aprobado" in r["etapas"] and "en-prod" in r["etapas"]]
    con_retrabajo = sum(1 for r in prod if r["retrabajos"])
    columnas = {c: sum(1 for r in filas if COLUMNA.get(r["estado"]) == c) for c in COLUMNAS}
    activos = [r for r in filas if r["estado"] not in FUERA_DE_TRAZA]
    return {
        "creados_28d": sum(1 for r in filas if r["creado"] and r["creado"] >= desde),
        "terminados_28d": sum(1 for r in prod if r["etapas"].get("en-prod", dt.date.min) >= desde),
        "entrega_p85_dias": p85(entrega),
        "ciclo_p85_dias": p85(ciclo),
        "columnas": columnas,
        "espera_humana": columnas["Refinar"] + columnas["Validar"] + sum(1 for r in filas if r["estado"] == "bloqueado-humano"),
        "tasa_retrabajo": round(con_retrabajo / len(prod), 2) if prod else None,
        "en_prod": len(prod),
        "en_prod_con_senal": sum(1 for r in prod if r["senal"]),
        "en_prod_con_resultado_observado": sum(1 for r in prod if r["observado"]),
        "por_via": {v: sum(1 for r in activos if r["via"] == v) for v in VIAS} | {"sin_via": sum(1 for r in activos if r["via"] not in VIAS)},
        "en_prod_por_via": {v: sum(1 for r in prod if r["via"] == v) for v in VIAS},
        "sin_traza_ost": sum(1 for r in activos if not r["objetivo"] and r["via"] in ("evidencia", "")) if traza else None,
    }


def cmd_metricas(base: Path, a) -> int:
    m = calcular(items(base), con_traza(base))
    if a.json:
        print(json.dumps(m, ensure_ascii=False, indent=1))
        return 0
    c = m["columnas"]
    tasa = f"{m['tasa_retrabajo']:.0%}" if m["tasa_retrabajo"] is not None else "—"
    print(f"- Últimos 28 días: {m['creados_28d']} creados · {m['terminados_28d']} en prod.")
    dias = lambda v: "—" if v is None else f"{v} días"  # noqa: E731
    print(f"- Tiempo de entrega p85: {dias(m['entrega_p85_dias'])} · tiempo de ciclo p85: {dias(m['ciclo_p85_dias'])}.")
    print(f"- Ahora: {c['Listo']} listos · {c['En curso'] + c['Revisión']} en curso · {c['Validar']} por validar · {c['Validado']} validados sin prod · {c['Refinar']} por refinar.")
    print(f"- Con retrabajo: {tasa} de lo entregado.")
    print(f"- Resultado observado: {m['en_prod_con_resultado_observado']} de {m['en_prod']} en prod.")
    vias = " · ".join(f"{v} {n}" for v, n in m["en_prod_por_via"].items() if n) or "—"
    print(f"- En prod por vía: {vias}.")
    if m["sin_traza_ost"] is not None:
        print(f"- Sin traza al OST (evidencia o sin vía): {m['sin_traza_ost']} ítems activos.")
    return 0


def cmd_chequeo(base: Path, a) -> int:
    filas = items(base)
    hoy = HOY()
    hallazgos: list[str] = []
    sin_observar: list[tuple[dt.date, dict]] = []

    for r in filas:
        if r.get("invalido"):
            hallazgos.append(f"{r['archivo'].name}: sin frontmatter válido")
    filas = [r for r in filas if not r.get("invalido")]

    vistos: dict[str, int] = {}
    for r in filas:
        vistos[r["id"]] = vistos.get(r["id"], 0) + 1
        if r["estado"] not in FLUJO + LATERALES:
            hallazgos.append(f"{etiqueta(r)}: estado desconocido «{r['estado']}»")
    hallazgos += [f"{i}: ID duplicado" for i, n in vistos.items() if n > 1]

    for r in filas:
        edad = (hoy - r["actualizado"]).days if r["actualizado"] else None
        if r["estado"] == "en-curso" and edad is not None and edad > a.dias_en_curso:
            hallazgos.append(f"{etiqueta(r)}: en-curso sin moverse hace {edad} días (¿tiene agente vivo? ¿ya está en PR?)")
        if r["estado"] == "bloqueado-humano" and edad is not None and edad > 7:
            hallazgos.append(f"{etiqueta(r)}: bloqueado hace {edad} días (recuérdalo una vez o propón posponerlo)")
        if r["estado"] in ("aprobado", "en-curso", "en-revision", "en-validacion") and r["retrabajos"] >= 2:
            hallazgos.append(f"{etiqueta(r)}: {r['retrabajos']} retrabajos y sigue abierto (diagnostica la causa)")
        if r["estado"] == "aprobado" and not r["senal"]:
            hallazgos.append(f"{etiqueta(r)}: aprobado sin resultado.senal")
        if r["estado"] == "aprobado":
            if r["via"] not in VIAS:
                hallazgos.append(f"{etiqueta(r)}: aprobado sin vía declarada ({' | '.join(VIAS)})")
            elif r["via"] == "evidencia" and not (r["origen"] or r["objetivo"]):
                hallazgos.append(f"{etiqueta(r)}: vía evidencia sin trazabilidad.origen ni objetivo (¿qué la respalda?)")
            elif r["via"] != "evidencia" and not r["acepta"]:
                hallazgos.append(f"{etiqueta(r)}: vía {r['via']} sin «acepta» (quién asume el riesgo)")
        if r["estado"] == "en-prod" and not r["experimento"]:  # con experimento manda su fecha de corte
            llegada = r["etapas"].get("en-prod")
            vence = r["revisar"] or (llegada + dt.timedelta(days=7) if llegada else None)
            if vence and vence <= hoy and not r["observado"]:
                sin_observar.append((vence, r))

    if sin_observar:
        sin_observar.sort(key=lambda x: x[0])
        ejemplos = ", ".join(etiqueta(r) for _, r in sin_observar[:3])
        hallazgos.append(f"{len(sin_observar)} ítems en prod con resultado sin observar; los más antiguos: {ejemplos}")

    n_validar = sum(1 for r in filas if r["estado"] == "en-validacion")
    if n_validar > a.limite_validar:
        hallazgos.append(f"Validar tiene {n_validar} ítems (límite {a.limite_validar}): no empieces nada nuevo sin agruparlos")

    en_archivo = tablero_en_archivo(base)
    if en_archivo is None:
        hallazgos.append("BACKLOG.md no tiene tablero generado: corre `tablero --escribir`")
    elif en_archivo.strip() != render_tablero(filas, con_traza(base)).strip():
        hallazgos.append("BACKLOG.md desactualizado: corre `tablero --escribir`")

    perfil = base / "PERFIL.md"
    if not perfil.exists():
        hallazgos.append("Falta PERFIL.md: corre el primer uso (references/primer-uso.md)")
    else:
        partes = separar(perfil.read_text(encoding="utf-8"))
        rev = fecha(campo(partes[0], "revisado")) if partes else None
        if not rev or (hoy - rev).days > a.dias_perfil:
            hallazgos.append(f"PERFIL.md sin revisar desde {rev or '(sin fecha)'}: contrástalo con cómo se está trabajando")

    apr = base / "aprendizajes.md"
    ultima_prod = max((r["etapas"]["en-prod"] for r in filas if "en-prod" in r["etapas"]), default=None)
    if apr.exists() and ultima_prod:
        fechas = [d for d in (fecha(x) for x in re.findall(r"^##\s+(\d{4}-\d{2}-\d{2})", apr.read_text(encoding="utf-8"), re.M)) if d]
        if not fechas or (ultima_prod - max(fechas)).days > 2:
            hallazgos.append(f"aprendizajes.md sin entrada desde {max(fechas) if fechas else '(nunca)'}; última entrega {ultima_prod}")

    if not hallazgos:
        print("Sin hallazgos.")
        return 0
    limite = 25
    for h in hallazgos[:limite]:
        print(f"- {h}")
    if len(hallazgos) > limite:
        print(f"- … y {len(hallazgos) - limite} más ({len(hallazgos)} en total).")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Backlog en archivos: estados, tablero, métricas y chequeo.")
    ap.add_argument("--dir")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("nuevo")
    p.add_argument("titulo")
    p.add_argument("--tipo", default="historia", choices=["epica", "historia", "fix", "chore"])
    p.add_argument("--via", choices=VIAS)
    p.add_argument("--acepta")
    p.add_argument("--padre")
    p.add_argument("--estado", default="borrador", choices=FLUJO + LATERALES)
    p.add_argument("--origen")
    p.set_defaults(fn=cmd_nuevo)

    p = sub.add_parser("mover")
    p.add_argument("id")
    p.add_argument("estado", nargs="?")
    p.add_argument("--pr", type=int, action="append", default=[])
    p.add_argument("--lote")
    p.add_argument("--release")
    p.add_argument("--por", help="quién mueve un estado de la persona responsable (por defecto, la del perfil)")
    p.add_argument("--forzar", metavar="MOTIVO", help="permite un salto fuera del flujo y lo registra")
    for clave in ASIGNACION:
        p.add_argument(f"--{clave}")
    p.set_defaults(fn=cmd_mover)

    p = sub.add_parser("retrabajo")
    p.add_argument("id")
    p.add_argument("nota")
    p.set_defaults(fn=cmd_retrabajo)

    p = sub.add_parser("tablero")
    p.add_argument("--escribir", action="store_true")
    p.set_defaults(fn=cmd_tablero)

    p = sub.add_parser("metricas")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_metricas)

    p = sub.add_parser("chequeo")
    p.add_argument("--dias-en-curso", type=int, default=3)
    p.add_argument("--limite-validar", type=int, default=3)
    p.add_argument("--dias-perfil", type=int, default=14)
    p.set_defaults(fn=cmd_chequeo)

    a = ap.parse_args()
    return a.fn(carpeta(a.dir), a)


if __name__ == "__main__":
    sys.exit(main())
