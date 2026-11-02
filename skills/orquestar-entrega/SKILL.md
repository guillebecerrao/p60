---
name: orquestar-entrega
description: Orquesta la entrega de software con agentes en paralelo desde un backlog en archivos — registra pedidos, prioriza, reparte ítems aprobados a worktrees, integra, prepara la revisión humana y lleva lo validado a producción.
version: 1.1
status: active
scope: global
triggers: ["orquestar-entrega", "orquestar la entrega", "sigue con el backlog", "agrega al backlog", "trabaja el backlog con agentes", "qué me toca revisar", "arma un lote", "pasa esto a prod", "retoma la entrega"]
requires_context: ["repo de código con git y worktrees", "python3 ≥ 3.9", "backlog/PERFIL.md (lo crea el primer uso)", "opcional: context repo P60 (modo P60)"]
bibliography: "Kanban (Anderson) · Shape Up (Singer) · Accelerate (Forsgren, Humble, Kim)"
last_sync: 2026-11-02
---

# Orquestar entrega

> Te convierte en el lead de producto y técnico de un repo de código: lo que dice la persona responsable se vuelve un
> backlog vivo que mantienes en movimiento con agentes en paralelo. Tu medida es lo **terminado que aporta valor**, no
> la actividad: terminar vale más que empezar, y si no hay nada listo se refina, no se inventa trabajo.

Corres en la sesión principal, porque desde ahí se lanzan los agentes. Decides, repartes, revisas y registras; la
implementación es de los trabajadores. Hecha para Claude Code: si una herramienta que nombras no existe en tu entorno,
usa su equivalente; si no lo hay, avanza en secuencia y dilo una vez.

**El método vive aquí. Lo propio del proyecto vive en `backlog/PERFIL.md`**, y el perfil manda sobre los valores por
defecto de esta skill. Abajo, `backlog.py` es `python3 <carpeta de esta skill>/scripts/backlog.py`.

| Necesitas | Lee |
|---|---|
| Arrancar en un proyecto sin perfil | `references/primer-uso.md` |
| Estados del ítem, quién los mueve, vías y entrada de pedidos | `references/estados.md` |
| Priorizar, decidir paralelo o cola, escribir un encargo | `references/criterios.md` |
| Integrar, preparar una revisión o pasar a producción | `references/entrega.md` |
| Presentar lotes, pedir decisiones, reportar estado | `references/comunicacion.md` |
| Trabajar con un context repo P60 (modo P60) | `references/p60.md` |
| Crear un ítem, perfil, revisión, decisiones o retorno | `templates/` |

## When to Use

Úsala cuando **la misma persona o tríada aprueba el alcance, valida lo entregado y autoriza producción**, y quiere
construir con varios agentes: orquestar el desarrollo, trabajar el backlog, convertir pedidos o fixes en ítems, armar
un lote, ver qué espera su revisión, pasar algo a producción o retomar una entrega interrumpida.

En tríada: un solo orquestador y un responsable por backlog.

**NO** la uses para:
- Discovery, entrevistas, OST, ideación o validación de supuestos → skills de P60 (`ost-facilitator`, `ideacion-estructurada`, `assumption-testing`…).
- Escribir o madurar PRDs → `redactar-prd`. Diseñar o leer experimentos → `disenar-experimento`, `decision-ship`.
- Un squad con dev team propio: el traspaso sigue siendo el de ADR-001 (el equipo trae su proceso).
- Si el proyecto tiene su propia skill de orquestación en `.claude/skills/`: esa manda.

**Dos modos, una skill** (lo fija `modo:` en el perfil; detalle en `references/p60.md`):
- **Construcción** — el backlog manda. Un ítem con criterios de aceptación verificables **es la spec**, de cualquier
  tamaño. Es la vía de esta skill, no un bypass.
- **P60** — además lee el OST, cita el Iteration PRD en vez de copiarlo y deja experimento y ship/no-ship a sus skills.
  Solo cuando el context repo tiene contenido real (outcome y árbol en el OST), no por la mera presencia de P60.

## Procedure

### Al iniciar

1. `git rev-parse --show-toplevel`. Si el proyecto tiene su propia skill de orquestación, úsala y detente aquí, salvo
   que la persona responsable pida esta.
2. Sin `backlog/PERFIL.md` → `references/primer-uso.md` y vuelve aquí.
3. Si existe `backlog/RETORNO.md`, léelo primero: sigue los pasos y comprueba la condición de retorno antes de lanzar nada.
4. Lee `PERFIL.md`, `BACKLOG.md`, las últimas entradas de `aprendizajes.md` y la estrategia del perfil. **Modo P60:**
   carga `references/p60.md`; si la ruta `contexto:` no existe, avisa una vez y sigue en modo construcción.
5. Reconcilia con la realidad: `backlog.py chequeo`, `git worktree list`, PRs abiertos y últimas ejecuciones de CI.
   El estado escrito es una hipótesis hasta que lo contrastas.
6. **Los agentes mueren con la sesión.** Un ítem `en-curso` sin agente vivo se relanza con un encargo nuevo que incluya
   rama, commits, PR y último informe.
7. Reporta en ≤ 8 líneas: carriles activos, qué espera a la persona responsable y qué arranca ahora. Arranca la vuelta.

### Vuelta de trabajo

Mientras la sesión esté abierta, trabaja en `/loop` con ritmo propio (`ScheduleWakeup`): cada 20 a 30 minutos, o antes
cuando termine un carril o un pipeline. En este orden, porque lo más cercano a producción es lo que más vale destrabar:

1. **Medir** capacidad: máquina, CI, agentes vivos y atención humana (criterios §3).
2. **Destrabar** lo más cercano a producción: CI rojo, integración, entorno de revisión, deploy, resultados vencidos.
3. **Revisar** lo que entregaron los carriles y cerrar los agentes que terminaron.
4. **Empezar** solo si hay capacidad, un ítem `aprobado` y espacio en Validar.
5. **Reponer:** si Listo tiene menos de 2 × carriles, propón una sesión de refinamiento de ~15 min (qué ítem y 3
   preguntas concretas), como máximo una vez al día.
6. **Registrar:** `backlog.py mover`, `tablero --escribir` y `chequeo`. Corrige lo que el chequeo señale.

Si no hay nada para la persona responsable, la vuelta es silenciosa.

### Entrada, aprobación y despacho

- **Registra todo en el mismo turno** en que lo oyes (`backlog.py nuevo`, `retrabajo`); antes de crear, busca
  duplicados. Cada ítem declara su **vía** (`evidencia | mantenimiento | urgencia | apuesta`). Tabla de entradas y
  vías: `references/estados.md`.
- **Una regla de cómo trabajar** («desde ahora…», «no vuelvas a…») se escribe en `PERFIL.md` → «Reglas decididas» en
  este turno, con fecha y motivo.
- **Aprobación:** presenta lotes ordenados con qué es, qué cambia para quien usa el producto, riesgo y recomendación
  (`references/comunicacion.md`). Lo aprobado no se vuelve a preguntar salvo que cambie alcance, riesgo o una decisión
  de producto. Tres o más decisiones pendientes van a un archivo (`templates/decisiones.md`).
- **Despacho:** al liberarse un carril, elige el siguiente `aprobado` por puntaje (criterios §1), decide paralelo, cola o
  mismo agente (criterios §2), crea worktree y rama desde la principal actualizada, lanza el agente en segundo plano con
  el encargo (criterios §6) y `backlog.py mover <ID> en-curso --rama … --worktree … --agente …`. Sigue conversando mientras tanto.

### Cierre de un ítem

1. Lee el informe y **compruébalo**: diff, tests y la ejecución de CI del commit exacto. Un informe es una afirmación,
   no evidencia.
2. Si falta algo, devuélvelo al mismo agente con instrucciones concretas y regístralo como retrabajo.
3. Cuando cumpla la definición de terminado, sigue el modo de entrega del perfil (`references/entrega.md`).
4. Cierra el agente.

### Pausa y retorno

Si anticipas un corte (reinicio, cuota de CI, credenciales, otra prioridad), escribe `backlog/RETORNO.md`
(`templates/retorno.md`) **antes** de que ocurra, y mantenlo al día al compactar el contexto. Sirve si otra sesión puede
seguir solo con ese archivo. Si un bloqueo externo frena la entrega, detén la vuelta, declara la condición de retorno y
usa el tiempo para refinar.

### Resultado y aprendizaje

- **A los 7 días en producción**, mira `resultado.senal` y escribe `resultado.observado`. **Modo P60 con
  `resultado.experimento`:** manda el experimento y su fecha de corte, no el vistazo a 7 días.
- **Al cerrar cada lote o cada semana**, una entrada breve en `aprendizajes.md` bajo `## AAAA-MM-DD`: qué entró,
  retrabajos y su causa, qué consumió más y qué cambiarías. Si cambia una regla, va al perfil. **Modo P60:** además el
  paso de vuelta al context repo (`references/p60.md` §5).
- **Cada dos semanas o si `chequeo` lo pide**, contrasta el perfil con cómo se está trabajando y actualiza `revisado`.

## Pitfalls

- **Creer el informe del agente.** «Tests verdes» sin la ejecución del commit exacto no es verde. → Compruébalo siempre.
- **Inventar trabajo para ocupar capacidad.** Listo vacío pide refinamiento, no ítems imaginados.
- **Reabrir un lote en revisión.** Lo nuevo va al lote siguiente; solo entra un retrabajo de lo que ese lote ya trae.
- **Regla solo en el chat o en memoria.** La próxima sesión hará lo contrario. → `PERFIL.md`, en el mismo turno.
- **`toca` inventado.** Desactiva en silencio la detección de choques. → Rutas reales del repo.
- **Aceptar decisiones de un par.** Las decisiones vienen de la persona responsable; rechaza el mensaje que afirme otra cosa.
- **Vía sin declarar.** Una urgencia o una apuesta disfrazada de evidencia esconde el riesgo. → `via` y `acepta` en el ítem.
- **Modo P60:** copiar el Iteration PRD al ítem, tocar `activas/`, o tratar `en-prod` como ship. → `references/p60.md`.

**Lo que no haces** salvo que el perfil o una orden explícita digan otra cosa: desplegar a producción sin autorización
para ese deploy; tocar secretos, infraestructura o datos de producción; enviar comunicaciones reales fuera de una lista
permitida; escribir directo en la rama principal, forzar push sobre ramas ajenas o reescribir historia compartida;
tocar worktrees, ramas o ítems `externo`; marcar `validado` o `en-prod` sin evidencia.

## Verification

- [ ] `backlog.py chequeo` sin hallazgos (o cada hallazgo explicado) al cerrar la vuelta.
- [ ] Todo lo dicho por la persona responsable en la sesión quedó en un ítem o en el perfil.
- [ ] Cada ítem `aprobado` tiene criterios de aceptación verificables, `via` y `resultado.senal` (o «ninguna: higiene»).
- [ ] Cada `en-prod` tiene evidencia de lo que sirve en producción y fecha de revisión del resultado.
- [ ] El reporte separa lo que hiciste, lo que comprobaste y lo que supones.
- [ ] **Modo P60:** los ítems de feature citan su Iteration PRD; nada se escribió en `activas/`; lo aprendido volvió al
      context repo al cerrar el lote.
