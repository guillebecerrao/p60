---
component: orquestar-pb
type: skill
version: 2.5
status: active
agent_role: architect
last_sync: 2026-11-10
depends_on: [SKILL-format, ADR-002, redactar-prd, disenar-experimento, decision-ship, bibliotecario-evidencia]
---

# Orquestar PB — Spec

## Propósito
Orquestar el Build con agentes en paralelo desde un backlog en archivos del repo de código, para quien hace el
end-to-end (persona sola o tríada): la misma persona o tríada aprueba el alcance, valida y autoriza producción.

## Contrato
- **Alcance de instalación:** `scope: global`. Se distribuye con P60 pero **no** se copia a las instancias; cada
  persona la instala en sus skills de usuario con `p60 skills add orquestar-pb` y `self-update` la mantiene
  (ADR-002, `tools/_specs/p60-cli.spec.md`).
- **Input:** lo que dice la persona responsable; el repo de código (git, CI, worktrees); `backlog/PERFIL.md`; si existe,
  el context repo declarado en `contexto:` (estrategia, OST, evidencia e Iteration PRDs aprobados, solo lectura).
- **Output:** `backlog/` en la raíz del repo de código (ítems `BL-NNN`, tablero generado, perfil, aprendizajes,
  decisiones, revisiones, punto de retorno); ramas, worktrees y PRs por carril; en ciclo completo, al cerrar cada lote: retro
  en `handoff-delivery/_retro/`, material bruto en `contexto/evidencia/_inbox/` y una fila en la bitácora agéntica.
- **Dos modos, una skill, no excluyentes:** `direct` (construcción directa: el backlog manda; un ítem con criterios
  verificables es la spec, de cualquier tamaño; si hay context repo, se lee para diseñar e implementar mejor) y
  `full-cycle` (ciclo completo: traza al OST, cita el Iteration PRD, analyze-gate, y deja experimento y ship a sus
  skills). El modo se infiere de cada pedido y se anuncia; no se fija en el perfil, que solo declara `contexto:`.
- **Vías declaradas:** cada ítem declara `via: evidencia | mantenimiento | urgencia | apuesta`; fuera de `evidencia`,
  `acepta` nombra a quien asume el riesgo. El tablero y las métricas separan por vía.
- **Invariantes:**
  - Nunca escribe en `activas/`, el OST, PRDs ni fichas EV; nunca decide ship/no-ship (constitución, reglas 3 y 5).
  - Todo ítem nace en `borrador` (regla 4); `aprobado` y `validado` los mueve la persona responsable.
  - Si el proyecto tiene su propia skill de orquestación con otro nombre, esa manda. Si se llama `orquestar-pb`, se
    retira y lo propio del proyecto pasa a `backlog/PERFIL.md`.
  - **Creative Board es opcional.** Solo con la sección «Creative Board» del perfil y `Activado: sí` se cargan `references/creative-board.md` y los comandos de `creative-board/scripts/cb_canal.py`; sin la sección, o con `no`, la skill se comporta igual que en 2.1. Se ofrece una sola vez y la respuesta queda anotada en el perfil.
  - **El tablero de Creative Board es del producto.** Con `contexto:` en el perfil vive en el repo de contexto y este
    orquestador atiende solo los comentarios de las apps que su perfil declara (clave `Origen`); con `contexto: .`,
    también los que van a contexto. Del repo de contexto escribe solo `p60/creative-board/`, y commitea ahí solo si el
    perfil lo autoriza. La regla de hogar está en `creative-board/references/contrato.md` §2.1.
  - Un comentario de Creative Board es el único canal hacia los agentes: el orquestador lo toma (uno solo por comentario), lo entrega y devuelve el estado; nunca marca `enviado`, `reabierto` ni `verificado`.
  - En construcción directa no aplican las obligaciones de `references/ciclo-completo.md` §2 a §5.

## Criterios de aceptación
- [x] `SKILL.md` con las 4 secciones del estándar; estados, comunicación y ciclo completo en `references/`.
- [x] `description` en una línea, empieza con verbo, sin disparadores que compitan con discovery («qué viene», «anota esto»).
- [x] `references/ciclo-completo.md` con las guardas: cita sin copiar, `activas/` intocable, `en-prod` ≠ ship, experimento manda
      sobre el vistazo a 7 días, vuelta al context repo por lote, apetito y circuit breaker.
- [x] `scripts/backlog.py`: `--via`/`--acepta` en `nuevo`; tablero y métricas por vía; «sin traza al OST» cuando el
      perfil declara un context repo; `chequeo` avisa vía o `acepta` faltantes en ítems aprobados.
- [x] Modo inferido por pedido y anunciado; `modo:` fuera del perfil; `references/ciclo-completo.md` §1 explica cómo elegir.
- [x] `backlog.py mover` hace cumplir el flujo (retroceso libre; avance de a un paso desde `aprobado`; `--forzar` con
      motivo), registra `por` en los estados de la persona responsable y llena `asignacion`.
- [x] `templates/item.md` con `via`, `acepta`, `trazabilidad.evidencia`, `trazabilidad.spec`, `resultado.experimento`.
- [x] Registrada en `skills/_index.md` como transversal de Build.
- [x] Prueba en frío con un agente sin contexto en ambos modos (2026-11-02). Corregido lo que encontró: `campo()` con valor vacío y comentario, `--origen` a `trazabilidad.origen`, chequeo de evidencia sin respaldo, camino sin remoto ni CI, dónde vive `backlog/` (rutas absolutas en el encargo), cierre del lote al mergear, analyze-gate en ciclo completo, cita del Iteration PRD como `<epica>/<feature>#<NN>`, «sin traza» solo para evidencia o sin vía.
- [x] `references/creative-board.md`: activación única, comandos, puesta al día, espera en segundo plano, camino `ahora`
      (textual, sin priorizar, ítem corrido de ajustes, ajuste mayor vuelve a la ronda) y camino `ronda` (retrabajo,
      agrupación para aprobación, borrador a refinamiento); `SKILL.md` solo suma una fila y tres líneas.
- [x] `templates/perfil.md` con la sección «Creative Board» del contrato (`creative-board/references/contrato.md` §9).
- [x] Sin la sección, o con `Activado: no`, el flujo de 2.1 no cambia.

## Decisiones (ADR inline)
- **Carpeta `scripts/`** (no está en el estándar original de skills): `backlog.py` es el único lugar que genera el
  tablero y las métricas; mantenerlo a mano se desactualiza. El estándar ahora la admite para skills que necesitan
  código determinista.
- **Una sola skill con dos modos** en vez de una variante P60: se comparte con gente que no usa P60, y dos copias
  derivan. El costo es una referencia condicional (`ciclo-completo.md`).
- **Nombre `orquestar-pb`** (no `orquestar-entrega`, el de 2.2.0): decisión de Guillermo, 2026-11-04. Coincide con
  la skill de proyecto de Builderia, que se retira al instalar la global.
- **Modos `direct` y `full-cycle`, inferidos por pedido** (no «construcción» y «P60» fijados en el perfil): usar la
  skill ya es usar P60, y una misma sesión alterna entre trabajo con y sin ciclo de vida. Decisión de Guillermo,
  2026-11-04, que agrega que en construcción directa el contexto igual informa el diseño y la implementación.
- **Lo operativo de Creative Board va a una referencia, no a `SKILL.md`** (decisión de BL-005): el estándar pide un
  `SKILL.md` lean y la mayoría de los proyectos no lo activan. El costo es una indirección en cada arranque con la
  sección activa. Los comandos viven en la skill `creative-board` (`scripts/cb_canal.py`); aquí solo se decide cuándo
  invocarlos.
- **`validado` conserva su nombre** aunque en P60 `validated` llega tras el experimento: renombrarlo a `aceptado`
  rompería los backlogs existentes. La diferencia se explica en `references/estados.md` §1. *Revisar* en la próxima
  versión mayor.

## Changelog
| Version | Date | Author | Description |
|---------|------|--------|-------------|
| 1.0 | 2026-11-02 | Claude Opus 5.5 (Product-Builder) | Incorporada a P60 desde la skill global nacida en Builderia: formato del estándar, modos construcción y P60, vías declaradas, `scope: global`. Decisiones de Guille Becerra O. |
| 1.1 | 2026-11-02 | Claude Opus 5.5 (Product-Builder) | `mover` valida saltos de estado, registra quién mueve los estados de la persona responsable y llena `asignacion`. |
| 2.0 | 2026-11-04 | Claude Opus 5.5 (Product-Builder) | Renombrada a `orquestar-pb`. Modos `direct` y `full-cycle` inferidos por pedido; `modo:` sale del perfil; `references/p60.md` → `references/ciclo-completo.md`. |
| 2.1 | 2026-11-04 | Claude Opus 5.5 (Product-Builder) | Ciclo completo: la instrumentación y el prototipo vienen del Handoff; el experimento no se exige (ADR-003). |
| 2.2 | 2026-11-10 | Claude Sonnet 5.5 (Software-Engineering) | Canal de Creative Board: `references/creative-board.md`, sección «Creative Board» en `templates/perfil.md` y tres líneas en `SKILL.md`. Opcional: sin la sección del perfil nada cambia. |
| 2.3 | 2026-11-10 | Claude Fable 5.2 (Spec-Driven-Development) | `references/creative-board.md` §9: el tablero pertenece al producto y, con `contexto:`, vive en el repo de contexto; el orquestador atiende solo los orígenes de su perfil. Solo documentos: el código llega con el plan de `creative-board`. Queda pendiente para esa implementación la clave `Origen` en `templates/perfil.md`. |
| 2.4 | 2026-11-10 | Claude Sonnet 5.5 (Software-Engineering) | `templates/perfil.md`: claves `Origen` y `Puerto` y la nota de `## Creative Board: <id>`, que dejaba pendiente la versión 2.3. |
| 2.5 | 2026-11-10 | Claude Sonnet 5.5 (Software-Engineering) | `references/creative-board.md`: el código `70` de `esperar`/`pendientes` ya no cubre un comentario ilegible al listar (se salta con aviso); solo el pedido por nombre (BL-018). |
