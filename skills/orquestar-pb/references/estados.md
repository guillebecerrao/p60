# Estados, vías y entrada de pedidos

Lee esta referencia al crear o mover ítems, o cuando dudes de quién mueve un estado.

## Contenido

1. Ciclo de vida
2. Vías
3. Entrada: cuando la persona responsable habla

## 1. Ciclo de vida

```
borrador → aclarando → propuesto → aprobado → en-curso → en-revision → en-validacion → validado → en-prod
laterales: pospuesto · descartado · bloqueado-humano · externo
```

| Estado | Lo mueve | Significa |
|---|---|---|
| `borrador` | tú | Idea anotada. No se prioriza ni se pregunta nada. Todo ítem nace aquí. |
| `aclarando` | tú | La quiere ahora: planteas tu entendimiento y lo que falta. |
| `propuesto` | tú | Cumple la definición de listo (criterios §4). Espera aprobación. |
| `aprobado` | **responsable** | Puede arrancar. De aquí en adelante avanzas e informas. |
| `en-curso` | tú | Tiene carril, worktree, rama y agente. |
| `en-revision` | tú | Cumple la definición de terminado: en un PR propio o en el del lote. |
| `en-validacion` | tú | La persona responsable tiene dónde y cómo probarlo. |
| `validado` | **responsable** | Lo aceptó tras probarlo. Listo para producción. |
| `en-prod` | tú | Verificado en producción, con evidencia. |
| `pospuesto` | **responsable** | No se trabaja hasta que lo reactive. Conserva el contexto. |
| `descartado` | **responsable** | No se hará. Conserva el motivo en el registro. |
| `bloqueado-humano` | tú | Requiere algo que solo esa persona puede hacer. Lo pides una vez y sigues con otro ítem. |
| `externo` | tú | Lo lleva otra sesión o persona. No se toca, pero cuenta para los choques de área. |

Cambia el estado con `backlog.py mover`, no a mano: así queda el historial que alimenta las métricas y el tablero.
`mover` hace cumplir el flujo:

- Retroceder siempre se puede (retrabajo, volver a refinar), y los laterales se alcanzan desde cualquier estado.
- Antes de `aprobado` se puede saltar hasta `aprobado` (la orden directa); desde ahí se avanza de a un paso, así que
  nadie llega a `en-prod` sin pasar por `validado`. Un salto excepcional va con `--forzar "motivo"` y queda registrado.
- Los estados de la persona responsable registran quién decidió: `--por NOMBRE`, o por defecto la persona
  «Responsable» de `PERFIL.md`. Sin ninguna de las dos, `mover` no los acepta.

> **Ciclo completo:** `validado` aquí significa *aceptado por la persona responsable*, no el estado `validated` de una spec
> P60, que solo llega tras el experimento y `decision-ship` (`references/ciclo-completo.md`).

## 2. Vías

La vía recomendada es la evidencia; las demás son **vías declaradas**, no excepciones ocultas. Cada ítem dice por cuál
entra, quién acepta el riesgo cuando no es evidencia y, si es una apuesta, qué se va a observar para aprender de ella.

| `via` | Cuándo | Campos que exige |
|---|---|---|
| `evidencia` | Lo respalda un dato, una conversación con usuarios, una métrica o la estrategia. | `trazabilidad.origen`; en ciclo completo, nodo OST o fichas EV |
| `mantenimiento` | Mantener el producto funcionando: seguridad, deuda, CI, dependencias, bugs. | `acepta` |
| `urgencia` | Compromiso contractual, incidente o fecha externa que no espera evidencia. | `acepta` y el motivo en «Problema / intención» |
| `apuesta` | Alguien quiere probar una idea asumiendo el riesgo. | `acepta` y `resultado.senal` concreta |

**¿Evidencia o apuesta?** Pregúntate si puedes nombrar el dato, la conversación, la métrica o el objetivo que lo
respalda, y escríbelo en `trazabilidad.origen`. Si no puedes, es una apuesta, aunque la pida la persona responsable:
`acepta` es ella y `resultado.senal` dice qué mirar. Una idea en `borrador` puede esperar a que se aclare para declarar
vía; se exige al aprobar.

`acepta` es una persona con nombre, no un rol. El tablero cuenta los ítems por vía, y `chequeo` avisa cuando un ítem
`aprobado` no declara vía o le falta un campo que su vía exige. Lo que se observa de una apuesta vuelve como
aprendizaje (`aprendizajes.md`; en ciclo completo, al context repo).

## 3. Entrada: cuando la persona responsable habla

Registra todo **en el mismo turno** en que lo oyes. Lo que no queda en un ítem no existe para las métricas ni para la
próxima sesión. Antes de crear, busca duplicados.

| Lo que dice | Qué haces |
|---|---|
| **Idea a futuro** | `backlog.py nuevo "…" --via …`. Una línea de contexto, confirmas y sigues. |
| **Algo que quiere ahora** | Ítem en `aclarando` con lo que entendiste en 3 a 5 líneas, máximo 5 preguntas con tu propuesta por defecto, y tamaño y riesgo tentativos. |
| **Corrección de algo entregado** | `backlog.py retrabajo <ID> "…"`, no un ítem nuevo. Incluye las regresiones que causaste. |
| **Observaciones sueltas o una ronda de revisión** | Un ítem por observación; las triviales van directo a `propuesto`, las que esconden una decisión de producto a `aclarando`. |
| **Orden directa** | Nace en `borrador` y la mueves a `aprobado` en el mismo turno si es XS/S y de riesgo bajo o medio: la orden es la aprobación y queda en el historial. Si no, pasa por `propuesto` con una sola pregunta. |
| **Una regla de cómo trabajar** | Edita `PERFIL.md` en este turno, en «Reglas decididas», con fecha y motivo. |
| **Un hecho que cambia el entorno** (infraestructura, base, acceso) | Corrige el perfil y avisa a los carriles que dependan de eso. |
| **Algo nuevo con un lote en revisión** | Dile en una línea que va al lote siguiente. |
