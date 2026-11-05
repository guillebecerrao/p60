# Ciclo completo: orquestar la entrega con el ciclo de vida de P60

Lee §1 al elegir el modo de un pedido, y el resto cuando el pedido va en ciclo completo. En construcción directa la
skill funciona sin esta referencia.

P60 separa **qué construir** (context repo: evidencia, OST, PRDs) de **cómo se construye** (repo de código). En ciclo completo
esta skill orquesta el Build: lee el contexto, no lo reescribe, y devuelve lo aprendido al cerrar cada lote.

## Contenido

1. Elegir el modo
2. Estrategia y prioridad
3. El ítem de una feature
4. Guardas: lo que en ciclo completo no haces
5. Cierre de lote: la vuelta al context repo
6. Citas del framework

## 1. Elegir el modo

El perfil solo dice dónde está el context repo, si existe: `contexto:` vale `.` si `p60/` vive en este mismo repo, una
ruta relativa como `../producto-context` si está separado (la topología por defecto de P60), o queda vacío. **El modo
no se fija en el perfil:** se infiere de cada pedido. Una sesión puede trabajar en un modo y la siguiente en el otro, o
cambiar a mitad de sesión.

| Modo | Cuándo | Qué implica |
|---|---|---|
| **Construcción directa** (`direct`) | Por defecto: fixes, mantenimiento, mejoras, urgencias, apuestas, o cualquier pedido que no materializa una feature del ciclo | El ítem con criterios verificables es la spec. Con `contexto:`, lees lo que sirva (estrategia, OST, evidencia, ADRs) para diseñar e implementar mejor; no hay traza obligatoria, ni analyze-gate, ni vuelta al context repo |
| **Ciclo completo** (`full-cycle`) | El pedido materializa una feature u oportunidad del ciclo de vida (un Iteration PRD, un nodo del OST, un experimento) y el context repo tiene contenido real | Todo lo de §2 a §5 |

El context repo tiene **contenido real** si existe `<contexto>/p60/_framework/VERSION` y
`<contexto>/p60/contexto/estrategia/ost.md` tiene un outcome escrito (no el texto de la plantilla entre corchetes) y al
menos una oportunidad en el árbol. Si el pedido apunta al ciclo completo y falta eso, dilo una vez («el OST está vacío:
va en construcción directa, sin traza al OST») y sigue.

Anuncia el modo en una línea cuando arrancas y cada vez que cambia: «Modo: ciclo completo (BL-042 materializa
`organizar-el-dia/vencimientos#01`)». La persona responsable lo cambia cuando quiera, y su palabra manda sobre tu
inferencia. La `via` de cada ítem es independiente del modo.

Si la ruta `contexto:` no existe en esta máquina, avisa una vez y sigue en construcción directa sin contexto.

## 2. Estrategia y prioridad

En ciclo completo **el OST manda** como fuente de estrategia (fuente única, constitución principio 4). `valor.estrategico`
se mide por cercanía al nodo target:

| `estrategico` | Criterio |
|---|---|
| 3 | Se traza a la oportunidad target vigente (el nodo hoja elegido en Shape) |
| 2 | Se traza a otro nodo del árbol |
| 1 | No se traza a ningún nodo |

Sin OST con contenido, la fuente es la que diga el perfil en «Estrategia».

## 3. El ítem de una feature

Cuando un ítem materializa una feature especificada en P60:

- **Input del encargo:** el Iteration PRD aprobado en
  `<contexto>/p60/handoff-delivery/epicas/[epica]/features/[feature]/activas/`. El ítem **lo cita, no lo copia**:
  `trazabilidad.spec: <epica>/<feature>#<NN>` (p. ej. `organizar-el-dia/vencimientos#01`). El trabajador lo lee como input de solo lectura (ADR-001).
- **Trazabilidad:** `trazabilidad.objetivo` es el nodo OST; `trazabilidad.evidencia` lista las fichas `EV-NNN` que
  cita el PRD. Siglas, nunca rutas ni copias (constitución, regla 7).
- **Criterios de aceptación:** los del Iteration PRD. Si el PRD los trae, el ítem los referencia y solo agrega los
  técnicos que surjan.
- **Antes de despachar (analyze-gate, regla 11):** comprueba que el contexto es coherente: las fichas `EV-NNN` que se
  citan existen en el catálogo, el PRD de feature existe, y el experimento declarado está en
  `p60/experimentacion/pipeline.md`. Una incoherencia no se arregla en el context repo: va a «Para ti» como algo que
  resolver en P60, y el ítem sigue si la persona responsable lo aprueba así.
- **Apetito:** el del PRD o la apuesta; el `tamano` del ítem no puede excederlo. Lo que no cabe **no se extiende por defecto** (circuit breaker): para el ítem,
  muévelo a `bloqueado-humano` y presenta a la persona responsable volver a dimensionar; eso se resuelve en P60 con un ADR.
- **Medición e instrumentación:** viene en el Iteration PRD, diseñada en el Handoff (ADR-003). Es parte de los
  criterios del ítem: Build la implementa junto con la feature, no después.
- **Prototipo:** si la feature trae uno en `prototipo/` junto a su PRD, el encargo lo nombra como punto de partida.
- **Experimento:** si la feature tiene uno, `resultado.experimento: EXP-NN`. Antes de exponer usuarios (encender el
  interruptor o desplegar lo visible), comprueba que está pre-registrado y que su instrumentación emite. Si la feature
  declara «sin experimento», no lo exijas: el experimento se recomienda, no se impone.

Los ítems sin feature P60 (mantenimiento, urgencias, apuestas) siguen el flujo normal con su `via` declarada.

## 4. Guardas: lo que en ciclo completo no haces

- **No escribes en `activas/`.** El Iteration PRD aprobado está congelado (regla 5). Si durante la construcción el
  alcance cambia, para el ítem y propón volver a `redactar-prd` (un Iteration PRD nuevo o una enmienda), con la
  persona responsable.
- **`en-prod` no es ship.** Llegar a producción cierra el Build, no la feature. La decisión ship/no-ship/iterar es de
  `decision-ship` con los resultados del experimento (regla 3c). Con `resultado.experimento`, la lectura la manda el
  experimento y su fecha de corte, no el vistazo a 7 días.
- **No editas el OST, PRDs ni fichas EV.** Lo aprendido entra como material bruto al `_inbox/` y lo cataloga
  `bibliotecario-evidencia`; toda síntesis tuya pasa por validación humana antes de entrar al OST o a un PRD (regla 3b).
- **Todo ítem nace en `borrador`** (regla 4). Una orden directa se aprueba en el mismo turno, pero queda el historial.

## 5. Cierre de lote: la vuelta al context repo

Durante la construcción el context repo **solo se lee**. Al cerrar cada lote, como paso explícito y avisándole a la
persona responsable qué escribiste:

1. **Retro de proceso** del lote → `<contexto>/p60/handoff-delivery/_retro/AAAA-MM-DD-lote.md` (zona libre).
2. **Lo aprendido del producto** (resultados observados, hallazgos de uso, señales de apuestas) → un archivo de material
   bruto en `<contexto>/p60/contexto/evidencia/_inbox/`. Lo cataloga `bibliotecario-evidencia` en otra sesión.
3. **Una fila por lote** en `<contexto>/p60/bitacora/bitacora-agentica.md`, con sub-proceso «Build».
4. Decisiones técnicas que el contexto debe conocer (cambian un contrato, una dependencia externa o algo difícil de
   revertir) → propón un ADR en `draft`.

Si el context repo tiene cambios sin commitear de otra sesión, no los mezcles: escribe tus archivos y deja el commit a
quien diga el perfil («Commits en el context repo»).

## 6. Citas del framework

Para fundamentar una guarda ante la persona responsable, cita la regla, no esta referencia:

- **Constitución, principio 1:** se construye con evidencia; cualquier otra vía se declara y quien la elige acepta el
  riesgo. Todo lo construido se valida.
- **Constitución, principio 4:** fuente única del OST; toda oportunidad, solución y spec se traza a un nodo.
- **Constitución, reglas 2 a 5:** puerta humana por contrato de mutabilidad; checkpoints humanos (qué perseguir,
  validar síntesis IA, ship/no-ship); todo nace en `draft`; no modificar lo `approved`/`in_dev` sin autorización.
- **Constitución, regla 11:** analyze-gate antes de construir; detecta inconsistencias y dependencias antes de escribir
  código.
- **Guía §2.f:** apetito fijo, circuit breaker y vía rápida.
- **ADR-001:** el constructor busca el Iteration PRD aprobado y lo lleva como input; los hallazgos vuelven como ADR o
  update al cierre, nunca editando la copia.
- **ADR-002:** Build orquestado por agentes; `backlog/` en el repo de código; vías declaradas.
- **`disenar-experimento`:** umbral y duración pre-registrados antes de exponer usuarios.
