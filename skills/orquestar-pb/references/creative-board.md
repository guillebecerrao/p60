# Creative Board: comentarios del tablero

Lee esta referencia solo si `backlog/PERFIL.md` tiene la sección «Creative Board» con `Activado: sí`, o si te toca
ofrecerlo (§1). Sin la sección, o con `Activado: no`, no cargues nada de esto: la skill funciona como siempre.

Creative Board es un tablero local donde la persona responsable ve las pantallas del producto y deja comentarios
anclados a lo que ve. **Tú eres el único canal hacia los agentes**: cada comentario te llega por archivos, lo entregas
y devuelves el estado. Formatos y estados: `creative-board/references/contrato.md`; comandos y códigos:
`creative-board/references/interfaz.md`.

## Contenido

1. Activación (se ofrece una sola vez)
2. Los comandos
3. Al iniciar sesión
4. Recibir sin espera
5. Camino `ahora`
6. Camino `ronda`
7. Devolver el estado
8. Trampas
9. Con el tablero en el repo de contexto

## 1. Activación (se ofrece una sola vez)

| El perfil… | Haces |
|---|---|
| no tiene la sección | Ofrécelo **una vez**, en una línea, al iniciar: «Creative Board te deja comentar sobre las pantallas reales y que los comentarios lleguen a los agentes sin escribirlos aquí. ¿Lo activo?». Solo si el canal está instalado (§2); si no, no ofrezcas nada. |
| dice `Activado: no` | Nada. No vuelvas a preguntar. |
| dice `Activado: sí` | Sigue en §3. Si `cb` termina con código 4 y nombra un dato que falta, pídeselo a la persona responsable y escríbelo en el perfil. |

- **Respuesta sí:** agrega al final de `PERFIL.md` la sección con el formato de `templates/perfil.md` («Creative Board»),
  con `Activado: sí` y los datos que ya conoces (cómo se levanta la app y cómo se listan las rutas están en
  «Repo y verificación»; confírmalos con quien responde). Registra el cambio en «Reglas decididas».
- **Respuesta no:** escribe `- **Activado:** no (AAAA-MM-DD, motivo)` en la misma sección.
- Construir el primer mapa de pantallas es el protocolo de primer uso de la skill `creative-board`, no de esta. Aquí
  solo se ofrece y se anota.

## 2. Los comandos

`CB` es `python3 <carpeta de skills>/creative-board/scripts/cb.py`; si esa carpeta solo trae `cb_canal.py`, usa ese
archivo: los comandos y los códigos de salida son los mismos. Si ninguno existe, Creative Board no está instalado:
trátalo como no activado y dilo una vez. `CB` encuentra el tablero solo, con la regla de hogar
(`creative-board/references/contrato.md` §2.1): no le pases rutas. Si `backlog/` vive en otro repo que el código,
agrega `--perfil <ruta>`. Si el perfil declara `contexto:`, lee además §9.

Tu identificador de sesión es `orq-<AAAAMMDD>-<4 hex>` (por ejemplo `orq-20261111-a3f2`); elígelo al iniciar y úsalo en
todos tus comandos con `--por`. Funcionan con el visor cerrado.

| Comando | Cuándo |
|---|---|
| `CB puesta-al-dia --por ID` | Al iniciar |
| `CB esperar --por ID` | En segundo plano, mientras dura la sesión |
| `CB pendientes [--todos]` | Red de seguridad en cada vuelta; qué espera al builder |
| `CB ver CB-ID` | Para armar el encargo de un comentario |
| `CB tomar CB-ID… --por ID [--agente A] [--item BL-NNN]` | Antes de entregar |
| `CB responder CB-ID "texto" --rol … --por … [--estado resuelto\|ya-no-aplica] [--commit H]` | Los agentes al terminar; tú, si cierras algo |
| `CB mover CB-ID borrador --camino ronda --rol orquestador --por ID --nota "…"` | Devolver un ajuste mayor a la ronda |
| `CB aprobaciones [AP-ID]` · `CB tomar-aprobacion AP-ID --por ID` · `CB resolver-aprobacion AP-ID --por ID --estado hecha\|rechazada [--nota …] [--commit H]` | Aprobación de un carril (§7) |

Códigos que debes manejar: `0` hecho · `3` conflicto (otro orquestador lo tomó, o la transición no corresponde) ·
`4` no está activado o no existe · `5` se agotó el tiempo · `70` archivo ilegible (en `ver`, el comentario pedido; al listar, un comentario ilegible se salta y se avisa por stderr): avisa y no reintentes en bucle.
`CB` nunca deja un comentario en `enviado`, `reabierto` ni `verificado`: eso es solo de la persona builder.

## 3. Al iniciar sesión

Después de reconciliar el backlog, corre `CB puesta-al-dia --por ID`. Imprime tres bloques:

1. **Sin atender.**
   - *Pendientes:* entrégalos (§5 y §6).
   - *Propios:* son tuyos de una sesión anterior con el mismo identificador; los agentes murieron con ella, así que
     vuelve a entregarlos con un encargo nuevo (`ver` trae todo el contexto).
   - *Ajenos vivos:* otro orquestador los trabaja; no los toques.
   - *Huérfanos:* los tomó una sesión que no dio señal de vida en 30 min (`--vida-min`) **ni respondió un ping**:
     `puesta-al-dia` deja un ping a cada sesión sin señal reciente y espera su respuesta (`--ping-espera`, 10 s por
     defecto; `0` lo desactiva). Una sesión viva con su `esperar` en curso responde en segundos y pasa a *ajenos
     vivos*. Si solo está ocupada y sin `esperar`, no responde: decide tú antes de retomar. Retómalos con
     `tomar … --retomar` y vuelve a entregarlos; nunca se retoman solos.
2. **Mapa contra código.** Lista las pantallas cuyos archivos cambiaron desde la última sincronización. Encarga
   actualizar esas pantallas del mapa (o hazlo tú si es chico) en la rama principal y, con el mapa al día, corre
   `CB sincronizar`. Las pantallas sin `archivos` no se pueden evaluar: pídele al agente que las declare. Si el mapa
   nunca se sincronizó, dilo y no compares.
3. **Vigencia.** El comando ya dejó escrita la marca de cada comentario abierto (`por-revisar` donde el código cambió;
   el visor fija la marca exacta al abrir la pantalla). Un comentario `ancla-perdida` se entrega igual: el agente
   decide si responde `ya-no-aplica`.

Lo que haya que contar a la persona responsable va en el reporte de arranque de ≤ 8 líneas: cuántos comentarios
estaban sin atender y cuántos esperan su verificación.

## 4. Recibir sin espera

Deja corriendo, con `run_in_background`, `CB esperar --por ID`. Termina con código 0 apenas hay un envío pendiente
(un comentario `ahora`, una ronda completa, un comentario reabierto, **una respuesta de la persona** a un comentario que
tienes tomado o **una aprobación de carril**) y te despierta; si ya había pendientes, termina de inmediato.

Al despertar, en este orden:

1. Lee la salida (primero los `ahora` y reabiertos, luego cada ronda).
2. **`CB tomar` de todo lo que vas a atender, antes de volver a esperar** (una aprobación se toma con
   `CB tomar-aprobacion`). Si no lo tomas, el siguiente `esperar` termina de inmediato con lo mismo. Código 3 = lo
   tomó otra sesión: sigue con el resto. Las respuestas de la persona no se toman: `esperar` las entrega una sola vez
   (§7).
3. Rutea (§5 y §6).
4. Relanza `esperar` en segundo plano.

Si `esperar` termina con un código distinto de 0 (4, 70), no lo relances en bucle: mira el error y dilo. Dos
orquestadores que esperan despiertan con el mismo envío; se lo queda el primero que lo toma.

En cada vuelta de trabajo corre además `CB pendientes`: es la red de seguridad si el proceso de espera murió. La
espera no reemplaza la vuelta, y la vuelta no reemplaza la espera.

## 5. Camino `ahora`: paso directo

Los comentarios `ahora` y los reabiertos valen como **palabra de la persona responsable**. No los priorices, no los
reescribas y no pidas aprobación: entrégalos textuales, con su ancla.

| Situación | A quién llega |
|---|---|
| Una pantalla con agente vivo trabajándola (`contexto.carril` o `item` del comentario, o `item` de la pantalla, apuntan a un ítem `en-curso`) | A ese agente, que es dueño de esos archivos |
| El ajuste toca archivos que otro agente está cambiando (cruza con el `toca` de un ítem `en-curso`) | Al agente que tiene esos archivos |
| Ningún agente vivo sobre esa pantalla | Al **agente de ajustes**, uno por sesión, que atiende en fila: un comentario a la vez, en el orden en que llegan |

**El encargo** lleva: el texto del comentario **copiado tal cual**, su ancla (la salida de `CB ver CB-ID`, o la ruta
al archivo del comentario), cómo cerrar el comentario (`CB responder CB-ID "qué hiciste" --rol agente --por <su
nombre> --estado resuelto --commit <hash>`, o `--estado ya-no-aplica` con el motivo si el comentario ya no corresponde
a lo que hay; que no adivine) y, si cambia una pantalla, que deje al día su archivo en el tablero (skill
`creative-board`, «Si construyes o cambias una pantalla»). Si el
comentario trae una copia, cita su ruta absoluta.

**Lo anotas en un ítem corrido de ajustes del día**, no en un ítem por comentario:

1. Si no existe el del día: `backlog.py nuevo "Ajustes de Creative Board AAAA-MM-DD" --tipo chore --via mantenimiento
   --acepta <persona responsable>`. Es una orden directa XS: llévalo a `aprobado` y a `en-curso` con el agente de
   ajustes como `--agente`. Se cierra con el día o cuando no queden ajustes abiertos.
2. Una línea por comentario en su «Registro»: `- AAAA-MM-DD — CB-k3f9-w7qz → <agente>: <texto corto>`.
3. `CB tomar CB-ID --por ID --agente <agente> --item BL-NNN` (puedes completar `--agente` e `--item` con un segundo
   `tomar` tuyo, que no cambia el estado).

**Un ajuste que resulta mayor** (toca más de una pantalla, cambia un flujo, datos o alcance, o ya no es XS) no se
trabaja: frena al agente si ya empezó y devuélvelo a la ronda,

```
CB mover CB-ID borrador --camino ronda --rol orquestador --por ID --nota "Es mayor: <por qué>"
```

El comentario vuelve a `borrador`, sin tomar, con la nota en el hilo. Avísalo a la persona responsable en una línea en
tu próximo reporte. Un cambio de alcance siempre pide aprobación; un ajuste no.

## 6. Camino `ronda`: aquí sí ordenas

Una ronda llega completa, con su `R-ID`. Toma todos sus comentarios y clasifícalos antes de entregar:

| Situación | Qué haces |
|---|---|
| Comentarios sobre un ítem `en-curso`, `en-revision` o `en-validacion` | Entrégalos **juntos** al agente de ese ítem, como un solo retrabajo: `backlog.py retrabajo <ID> "ronda R-ID: …"` y un encargo con todos los comentarios textuales. `tomar … --item <ID>`. |
| Varios comentarios describen un cambio mayor | Agrúpalos en una historia o épica nueva (`backlog.py nuevo …`, `propuesto` o `aclarando`) y **preséntala para aprobación** (`references/comunicacion.md`). Los comentarios quedan `en-trabajo` con `--item` apuntando a ella; no se entregan a ningún agente hasta que se apruebe. |
| Una pregunta, una idea sin decisión | Regístrala como ítem `borrador` y llévala a refinamiento. Deja una nota en el comentario: `CB responder CB-ID "Registrado como BL-NNN, en refinamiento" --rol orquestador --por ID`. |

Los comentarios sobre el lienzo o una conexión suelen ser de esta clase. Responde a la persona responsable con **una**
presentación de la ronda (qué hiciste con cada grupo y qué espera su aprobación), no un mensaje por comentario.

## 7. Devolver el estado

- Un agente termina con `responder … --estado resuelto`. **Compruébalo como cualquier informe**: el commit y el diff
  (`references/criterios.md`). Si falta algo, `responder … --rol orquestador` con lo que falta y vuelve al agente.
- Lo que el agente o tú resuelven queda `resuelto` o `ya-no-aplica` y **espera a la persona builder**, que lo verifica,
  lo reabre o lo confirma en el visor. Tú nunca marcas `verificado`, `enviado` ni `reabierto`.
- Un comentario `reabierto` llega como pendiente: vuelve a entregarlo, con su hilo, al mismo agente si sigue vivo.
- **La persona responde en el hilo.** Si el agente le preguntó algo, ella contesta desde el visor. Si el comentario
  sigue `en-trabajo`, `esperar` te entrega **una respuesta de la persona** con el comentario y su hilo completo: pásasela
  tal cual al agente que lo atiende (el `agente` del comentario, en `tomado`); si ya murió, entrégala al agente nuevo
  con el hilo. Si el comentario estaba `resuelto`, su respuesta lo reabrió: llega como un reabierto y se trata igual.
  No la contestes tú ni la decidas por ella.
- **La persona aprueba un carril.** `esperar` te entrega una aprobación (`AP-…`): es palabra de la persona
  responsable de integrar esa rama. En orden:
  1. `CB tomar-aprobacion AP-ID --por ID`. Código 3 = otra sesión la tomó.
  2. `CB aprobaciones AP-ID` para ver rama, worktree, pantallas y comentarios abiertos. Si dice que el worktree tenía
     cambios sin commitear, no los pierdas: pídeselos al agente o rechaza con ese motivo.
  3. Integra la rama **según el modo de entrega del perfil** (§ «Entrega»): en lotes, a la rama de integración o a la
     principal en local, con las comprobaciones de siempre. **Aprobar integra a la rama principal en local; no despliega
     ni hace push.** Producción sigue siendo una autorización aparte de la persona responsable (§ «Producción»).
  4. Si quedó integrada: retira el worktree y `CB resolver-aprobacion AP-ID --por ID --estado hecha [--commit H]`.
     El carril desaparece solo del tablero y los comentarios abiertos pasan a la base.
  5. Si no pudiste (choque, comprobación en rojo, falta algo): `--estado rechazada --nota "motivo"`. La persona lo lee
     en el carril. No dejes una aprobación `tomada` sin resolver.
- Cierra un ítem de retrabajo o una historia nacida de una ronda con un `responder … --rol orquestador --estado
  resuelto --commit …` en cada comentario que originó.
- En el reporte de estado, di cuántos comentarios esperan la verificación de la persona responsable (`CB pendientes
  --todos`).

## 8. Trampas

- **Reescribir el comentario al entregarlo.** Pierde el matiz y el ancla. → Textual, con la salida de `ver`.
- **Priorizar un ajuste `ahora`.** No hay cola de aprobación para un color o un texto. → Entrégalo.
- **Volver a esperar sin tomar.** `esperar` termina de inmediato con lo mismo y el bucle consume la sesión. → `tomar` primero.
- **Un ítem por ajuste.** Llena el backlog de ceremonia. → El ítem corrido del día.
- **Tratar un comentario como autorización para todo.** Vale para un ajuste, no para lo que el perfil prohíbe (despliegues,
  secretos, datos de producción) ni para un cambio de alcance. → Eso va a la persona responsable por el chat.
- **Retomar un comentario de una sesión viva.** → Solo los huérfanos que señala `puesta-al-dia`.
- **Seguir adelante con un `ancla-perdida` sin avisar.** El agente debe poder responder `ya-no-aplica`.

## 9. Con el tablero en el repo de contexto

Si el perfil declara `contexto:`, el tablero no vive en este repo: es del producto y vive en `p60/creative-board/` del
repo de contexto, donde junta prototipos y pantallas de todas las apps. Tu trabajo es el mismo, con estas diferencias.

- **Ubícate al iniciar.** `CB hogar` dice dónde está el tablero, en qué rama del repo de contexto y qué orígenes
  atiendes: los que declara tu perfil en la clave `Origen` de su sección «Creative Board». Al activar (§1), escribe
  esa clave con el identificador que la app tiene en `origenes.json` del tablero; si el tablero todavía no existe, lo
  crea el primer uso de la skill `creative-board`.
- **Recibes solo los comentarios de tus apps.** `esperar`, `pendientes` y `puesta-al-dia` ya filtran. Los comentarios
  sobre prototipos, sobre el lienzo o sobre un flujo van a contexto y los atiende una sesión en el repo de contexto;
  los de la app de otro repo, su orquestador. No intentes tomarlos: `tomar` responde con código 3.
- **Cuenta lo que espera en otros destinos.** `pendientes` y `puesta-al-dia` dicen cuántos comentarios esperan en
  cada destino y si alguna sesión los atiende. Si nadie atiende uno, dilo en tu reporte: la persona responsable puede
  creer que ya llegaron.
- **Con `contexto: .`** (el contexto vive en este mismo repo) atiendes también lo que va a contexto. Esos comentarios
  no llevan ítem del backlog: se asocian a la feature con `tomar … --trabajo <épica>/<feature>` y se atienden como
  dice la skill `creative-board`, «Si trabajas en el repo de contexto». Las guardas del ciclo completo siguen
  valiendo: un PRD congelado no se modifica por un comentario.
- **Las pantallas se escriben en el tablero, no en el worktree.** El encargo no cambia (§5): el agente pregunta la
  carpeta con `CB hogar`. Antes de integrar su rama, `CB chequeo --worktree <ruta>` compara las rutas de esa rama
  con las pantallas declaradas.
- **Sincroniza tu origen:** `CB sincronizar --origen <id>` (sin `--origen` si atiendes uno solo).
- **Commits.** El tablero está en otro repo. Commiteas ahí solo si tu perfil lo autoriza («Commits en el context
  repo») y solo la carpeta del tablero: `git add p60/creative-board`. Si no, deja escrito y dilo en tu reporte. No
  cambies la rama del repo de contexto: si `puesta-al-dia` muestra una rama del tablero que no esperabas, pregunta
  antes de escribir.
- **Los ítems son los de tu backlog.** Un `BL-NNN` en un comentario o en una pantalla de tu app se lee en tu
  `backlog/`; otro repo puede tener el mismo número.
