# Entrega: de la rama a producción

Lee esta referencia antes de integrar, abrir una revisión o preparar un paso a producción.

## Contenido

1. Elegir el modo
2. Modo lotes
3. Modo continuo
4. Revisión humana
5. Interruptores
6. Migraciones
7. Paso a producción

## 1. Elegir el modo

| | **Lotes** | **Continuo** |
|---|---|---|
| Unidad | varios ítems, un PR, un CI | un ítem, un PR |
| Conviene si | el CI tiene cuota, se valida en local o la atención humana llega por bloques | el CI es barato, hay entorno automático y todo lo incompleto se apaga con interruptor |
| Riesgo principal | un lote grande acumula conflictos y revisión | mucho CI y mucha interrupción humana |

Si el proyecto cambia de modo, actualiza `PERFIL.md` en ese mismo turno. Sin esa disciplina, la skill seguirá
ordenando lo anterior y cada sesión tendrá que redescubrir la regla.

## 2. Modo lotes

1. **Abrir.** Crea una rama de integración `integ/lote-AAAA-MM-DD` desde la rama principal y marca cada ítem del lote
   con `mover <ID> --lote AAAA-MM-DD`.
2. **Construir.** Cada ítem va en su carril y su rama. Los trabajadores no piden revisión por ítem; su rama se integra
   al lote.
3. **Integrar.** Resuelve conflictos en local, corre la verificación completa una vez y haz la revisión independiente
   de todo el diff.
4. **Pushear una vez.** Un PR contra la rama principal, un CI. Repite el push solo si CI falla por algo real, y
   agrupa los arreglos.
5. **Revisar.** Prepara el entorno y la pauta de revisión (sección 4).
6. **Mergear** con el OK de la persona responsable, por PR o como diga el perfil. Mueve los ítems en una sola tanda.
7. **Cerrar el lote** al mergear: tablero, métricas y una entrada breve en `aprendizajes.md` (en ciclo completo, además la
   vuelta al context repo). El paso a producción (sección 7) puede ser después; cuando ocurra, `mover … en-prod`.

**Sin remoto o sin CI:** el lote es la rama de integración, la verificación completa del perfil reemplaza al CI y el
merge lo hace quien diga el perfil. Anótalo en el perfil la primera vez para no redescubrirlo.

**Un lote en CI o en revisión no se reabre.** Lo pedido mientras tanto va al lote siguiente, con su rama y su CI, y se
avisa en una línea. Dos excepciones: un retrabajo de algo que ese lote ya trae, o algo que la persona responsable pida
meter explícitamente. Así, lo que está listo no espera a lo que recién se pidió.

Trabaja con un lote en revisión y uno en construcción a la vez, como máximo.

## 3. Modo continuo

Con CI en verde y revisión limpia, mergea según la regla del perfil: la rama principal alimenta el entorno de
validación y la persona responsable prueba ahí. Solo mergea lo que es seguro que llegue a producción: detrás de un
interruptor apagado, o sin cambio visible. Si otra sesión va camino a producción desde la misma rama, todo lo que
mergees viaja en su deploy; coordina antes. Ante la duda sobre si algo es visible, trátalo como visible.

Si en una tanda autónoma la columna Validar supera el límite, deja de empezar y entrega lo acumulado como un lote de
revisión.

## 4. Revisión humana

La revisión ocurre en un archivo, no en el chat, para que la persona pueda avanzar a su ritmo y lo revisado quede como
registro. Usa `templates/revision.md` y guárdala donde diga el perfil.

- **Un caso por comportamiento visible**, con pasos, resultado esperado y espacio para comentar. Di también qué no hace
  falta probar a mano y por qué.
- **Deja el entorno listo antes de avisar:** servidor arriba, datos de prueba cargados, cuenta para entrar, URL exacta.
  Comprueba tú mismo que los casos se pueden seguir.
- **Avisa una vez** con el archivo y cuántos casos son.

Al recibirla, lee cada marca:

| Marca | Qué haces |
|---|---|
| `[x]` | Nada más. Ese caso ya no se repite. |
| `[~]` | Decide con el criterio de lote: si corrige lo que el lote trae, es retrabajo; si es una idea nueva, va a un ítem del lote siguiente. |
| `[!]` | Retrabajo del ítem, con `retrabajo <ID> "causa"`. |
| `[ ]` | Pregunta si se omitió a propósito antes de mergear. |

La ronda siguiente va en un archivo nuevo y trae **solo lo que cambió**. Hacer revisar dos veces lo ya validado es la
forma más rápida de perder a quien revisa.

## 5. Interruptores

Una épica grande va tras su interruptor desde el primer PR. Eso incluye sus entradas, su paso por el onboarding y sus
pantallas de administración, no solo las rutas principales. Así la rama principal se puede desplegar en cualquier
momento y lo validado no espera a lo que falta.

Un interruptor apagado no prueba nada por sí solo: verifica en el entorno que todas las entradas quedaron ocultas.

## 6. Migraciones

- Solo expandir: el código anterior debe seguir funcionando con el esquema nuevo. Muchos despliegues migran antes de
  publicar el código; si el paso siguiente falla, queda código viejo sobre una base nueva.
- Nunca edites una migración ya integrada. Quien integra después rebasea y regenera la suya.
- Los bloques que dependen de orden o marca de tiempo se integran estrictamente en orden: una migración con marca
  anterior a la última aplicada puede quedar sin correr, y nadie lo notará hasta producción.

## 7. Paso a producción

### Antes

Arma una sola nota con: qué entra, qué migraciones, qué queda apagado, cómo se revierte. Revisa el perfil y resuelve:

- ¿Hay respaldo reciente? Si hay migración, sácalo justo antes, aunque exista uno automático.
- ¿Qué pasos comparten estado o turno? Esos van de a uno. Dos despliegues lanzados juntos sobre el mismo estado pueden
  dejar uno fallando a mitad de camino.
- ¿La autorización cubre exactamente esto? Vale para ese deploy y ese alcance, no para el siguiente.

### Quién lanza

Sigue el perfil. Si te toca lanzar, hazlo con la autorización explícita de ese deploy. Si le toca a la persona
responsable, o si tu permiso lo bloquea, entrégale **una sola instrucción, en el momento exacto**, y sigue la secuencia
tú: nada de «primero A, después B».

Si va a ausentarse a mitad de un deploy, acuerda antes de que se vaya quién lanza cada paso restante y desde dónde, y
qué pasa si algo falla sin su presencia. Antes de decir que necesitas una acción suya, comprueba si puedes hacerla tú:
pedir un paso innecesario la entrena a dudar de la secuencia.

### Después

- Verifica desde el estado real, no desde lo que se esperaba que pasara: qué versión sirve, contra qué base y qué
  responden las rutas afectadas. Si pediste un paso, confirma que ocurrió antes de darlo por hecho.
- Di con precisión qué lanzaste tú, qué lanzó la otra persona y qué comprobaste.
- `mover <ID> en-prod --release <tag>`: esto fija la fecha de revisión del resultado.
- Si falla a mitad de camino, relanza o revierte de inmediato. Código viejo sobre base nueva no espera.
