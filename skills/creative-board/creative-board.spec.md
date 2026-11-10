---
component: creative-board
type: skill
version: 0.2
status: draft
agent_role: architect
last_sync: 2026-11-10
depends_on: [SKILL-format, ADR-002, ADR-004, orquestar-pb]
---

# Creative Board — Spec

## Propósito
Darle a quien construye con `orquestar-pb` un tablero local en el navegador donde ve las pantallas reales de su
producto como flujos conectados, deja comentarios anclados a lo que ve, y esos comentarios llegan a los agentes a
través del orquestador, sin escribir el feedback en el terminal ni perder a qué elemento se refería.

**Origen.** PRD Maestro de la épica `creative-board`, incluida su prueba técnica. Vía declarada: **apuesta**, aceptada
por la persona responsable del framework; no tiene nodo en el OST ni evidencia de usuarios todavía. Se prueba en un
producto real antes de publicarse.

**Quién lee esta spec.** Quienes construyen y mantienen el visor, los comentarios, los carriles, el canal del
orquestador y la skill. El detalle que necesitan está en tres referencias, que son parte de esta spec:

| Referencia | Contiene |
|---|---|
| `references/contrato.md` | Cada archivo de `creative-board/`: ruta, formato, campos y un ejemplo válido |
| `references/interfaz.md` | Comandos de `scripts/cb.py`, direcciones del servidor del visor, mensajes entre el lienzo y las pantallas, y qué archivos construye cada pieza |
| `references/primer-uso.md` | Los cinco pasos para empezar en un producto nuevo o con trabajo en vuelo |

## Contrato

- **Alcance de instalación:** `scope: global`, igual que `orquestar-pb`: acompaña a una persona, no se copia a las
  instancias y se instala con `p60 skills add creative-board`, sin cambios en el CLI. Lleva sus scripts dentro.
  Publicarla requiere ADR-004 aceptado (hoy `proposed`).
- **Input:** el repo de código del producto (git, worktrees); la sección «Creative Board» de `backlog/PERFIL.md`;
  los ítems de `backlog/` (para asociar pantallas, carriles y comentarios); lo que la persona builder hace en el
  visor.
- **Output:** la carpeta `creative-board/` en la raíz del repo de código, junto a `backlog/`: mapa, pantallas,
  comentarios y rondas versionados; copias de pantalla y estado local sin versionar. Un servidor local mientras el
  visor está abierto. Nada fuera de esa carpeta, salvo la sección del perfil.
- **Piezas:**

  | Pieza | Qué hace | Dónde vive |
  |---|---|---|
  | Mapa | Pantallas (origen + estado + tamaño), conexiones, retiradas y commit de la última sincronización | `creative-board/mapa.json` y `creative-board/pantallas/` |
  | Comentarios | Un archivo por comentario, con ancla, camino, estado, contexto, vigencia e hilo; las rondas enviadas | `creative-board/comentarios/` y `creative-board/rondas/` |
  | Visor | Servidor local e intermediario hacia la app, más la página del lienzo | `scripts/cb.py` y `scripts/visor/` |
  | Canal del orquestador | Comandos para esperar envíos, tomarlos, responderlos y ponerse al día | `scripts/cb_canal.py`, invocado desde `orquestar-pb` |
  | Skill | Enseña a levantar el visor, mantener el mapa y responder comentarios; protocolo de primer uso | `SKILL.md` y `references/primer-uso.md` |

- **Comportamiento que la spec fija** (las seis decisiones de la prueba técnica, más lo que el PRD define):
  1. **Pantallas vivas a través de un intermediario local.** La recarga en caliente del servidor de desarrollo pasa
     por el intermediario como un túnel; no se bloquea ni se desactiva.
  2. **El ancla de un elemento combina** selector estructural, huella de texto, huella de HTML y, cuando el framework
     los entrega, archivo y línea del código.
  3. **La copia de pantalla es un HTML más una carpeta de recursos compartidos**, nombrados por el hash de su
     contenido, para que fotos y fuentes no se repitan en cada comentario.
  4. **La copia guarda lo que el builder tenía a la vista.** No recorre la página.
  5. **El visor bloquea por defecto la analítica del producto.** El perfil puede ampliar la lista o desactivarla.
  6. **Las pantallas se cargan al entrar en la vista y no se descargan al salir.**
  7. **Dos caminos de entrega:** `ahora` (sale al guardarse) y `ronda` (sale junta al pulsar «Enviar ronda»).
  8. **Estados del comentario:** `borrador → enviado → en-trabajo → resuelto → verificado`, más `reabierto` y
     `ya-no-aplica`. Quién mueve cada uno está en `references/contrato.md` §5.4.
  9. **Carriles:** el tablero muestra la base (rama principal) y, por cada worktree en curso, las pantallas que esa
     rama agrega o cambia, servidas por su propio servidor de desarrollo, con un tope simultáneo.

- **Lo que la skill le pide a cada lector** (`SKILL.md`, una sección del procedimiento por papel):

  | Lector | Qué hace | Con qué |
  |---|---|---|
  | Quien orquesta | Hace el primer uso, abre el visor, exige el mapa al día en la definición de terminado de cada encargo, corre el chequeo y sincroniza. Es el único que escribe `mapa.json` y commitea `creative-board/` | `cb.py abrir`, `cerrar`, `chequeo`, `sincronizar`; el ruteo de comentarios está en `orquestar-pb` |
  | Quien construye o cambia una pantalla | Crea o edita el archivo de su pantalla en su rama, en el mismo trabajo: `archivos` de código que la componen, estados, conexiones e `item`. Retira, no borra | `pantallas/<id>.json`; `cb.py chequeo --worktree` antes de entregar |
  | Quien recibe un comentario | Lee ancla y copia, contrasta con el estado actual y responde: `resuelto` con commit, `ya-no-aplica` con el motivo, o una pregunta en el hilo. Nunca adivina | `cb.py ver`, `cb.py responder` |

- **Primer uso** (`references/primer-uso.md`), una vez por producto y conducido por quien orquesta: (1) reconocer el
  proyecto y completar la sección del perfil, comprobando cada comando; (2) levantar el primer mapa de la rama
  principal, cada pantalla en su estado normal; (3) enlazar las pantallas con los ítems en curso y en revisión;
  (4) poner al día el trabajo en vuelo: las ramas anteriores se ven por comparación de rutas y los agentes vivos
  reciben la regla nueva; (5) la persona builder revisa el mapa en el tablero y lo corrige con comentarios. La
  activación es opcional, la ofrece `orquestar-pb` una sola vez y queda anotada en el perfil. El mapa puede partir
  solo con las pantallas del trabajo en curso.

- **Invariantes:**
  - **Solo la persona builder marca `verificado`**, y también `enviado` y `reabierto`. Esas transiciones existen solo
    en el visor; ningún comando de `cb.py` las hace y `cb.py chequeo` denuncia un historial que diga otra cosa.
  - **Nada se borra.** Una pantalla se retira y conserva sus comentarios; un comentario se cierra. Un comentario
    nunca depende de que su ancla exista: lleva su texto, su copia y su commit.
  - **Todo el estado vive en archivos.** Nada depende de la memoria de una sesión ni de que el visor esté abierto: el
    canal del orquestador funciona con el visor cerrado.
  - **Un solo visor por proyecto**; un segundo arranque lo reutiliza. **Cada comentario lo toma un solo orquestador**
    y queda escrito quién.
  - **El orquestador es el único canal hacia los agentes.** Creative Board no lanza agentes ni escribe en `backlog/`.
  - **Sin dependencias:** Python 3.9+ de la biblioteca estándar y JavaScript sin paso de compilación. Sin paquetes,
    sin navegador automatizado.
  - **Solo local.** El servidor escucha en `127.0.0.1`, rechaza escrituras cuyo origen no sea el propio lienzo y
    nunca escribe fuera de `creative-board/`. No ejecuta comandos de git que escriban.
  - **El producto no se modifica para verse en el tablero.** Lo que el visor necesita lo agrega el intermediario al
    servir la página.
  - **Opcional.** Sin la sección del perfil, o con `Activado: no`, `orquestar-pb` se comporta igual que antes.
  - Nunca escribe en el context repo (`p60/`), ni decide alcance: un comentario enviado vale como palabra de la
    persona responsable para un ajuste; un cambio de alcance sigue pidiendo aprobación en `orquestar-pb`.

## Casos de borde

| Situación | Qué pasa |
|---|---|
| Producto sin `creative-board/` o sin sección en el perfil | `cb.py` termina con código 4. El primer uso lo conduce la skill, una sola vez. |
| El mapa parte solo con las pantallas del trabajo en curso | `cb.py chequeo` lista el resto como `ruta-sin-pantalla` y termina con código 1. Es lo esperado mientras el mapa crece: se informa, no se silencia. |
| Un agente vivo recibe la regla del mapa y su rama no trae `creative-board/` | Trae la rama principal a la suya y agrega solo sus pantallas. Si no puede, lo informa y entrega sin archivos de pantalla; al integrar, el chequeo las señala. |
| Un comentario admite dos lecturas | El agente pregunta en el hilo sin mover el estado y avisa al orquestador. No elige una. |
| El proyecto no tiene un comando para listar sus rutas | El primer uso propone uno y lo prueba antes de escribirlo en el perfil; sin ese dato `cb.py` termina con código 4. |
| Mapa vacío (sin pantallas) | El visor abre con el lienzo vacío y dice cómo agregar la primera pantalla. No es un error. |
| El servidor de desarrollo no levanta o se cae | La pantalla muestra el aviso del intermediario y se recupera sola cuando vuelve. El resto del tablero y los comentarios siguen funcionando. |
| Un paso del estado falla (el selector no existe) | La pantalla se muestra con el aviso «no se pudo reproducir el estado: paso N». |
| Estado que requiere sesión o datos reales | Se declara `reproducible: false`; el lienzo muestra una tarjeta con la nota. |
| La copia de pantalla falla | El comentario se guarda igual, con el motivo. Conserva el texto, el HTML y la caja del elemento, y el commit. |
| El elemento comentado cambió, se movió o desapareció | Marca de vigencia `cambio`, `vigente` con el selector actualizado, o `ancla-perdida`; en este último caso el comentario sube al nivel de la pantalla. |
| El código cambió y nadie ha abierto el visor | `puesta-al-dia` deja `por-revisar`; el visor fija la marca exacta al cargar la pantalla. |
| Se comentó con cambios sin commitear | `contexto.sucio: true`: el commit no basta y manda la copia. |
| Un comentario pide eliminar la pantalla | Al resolverse, la pantalla se retira con su última copia y sus comentarios; el comentario queda `resuelto` para verificarlo. |
| Se envía una ronda sin borradores | No se crea. |
| Borradores de ronda cuya pantalla cambió | Se muestran antes de enviar para confirmar, editar o descartar; los no confirmados siguen en borrador. |
| Se envía mientras ningún orquestador espera | Queda pendiente en archivos; `esperar` termina de inmediato la próxima vez y `puesta-al-dia` lo lista. |
| Dos orquestadores toman el mismo comentario | Gana el primero; el segundo recibe código 3 y el nombre de quien lo tomó. |
| El orquestador que lo tomó murió con su sesión | `puesta-al-dia` lo clasifica como huérfano por su señal de vida; se recupera con `tomar --retomar`. |
| El agente recibe un comentario que ya no corresponde | Responde `ya-no-aplica` con el motivo; el builder confirma o lo reabre reformulado. |
| Un ajuste `ahora` resulta mayor | El orquestador lo devuelve a la ronda con una nota; vuelve a `borrador`. |
| Dos escrituras simultáneas sobre un comentario | Candado de escritura y renombrado atómico; quien no obtiene el candado reintenta. |
| Dos carriles agregan pantallas a la vez | No chocan al integrar: cada pantalla es un archivo y `mapa.json` solo lo escribe el orquestador. |
| Rama abierta antes de adoptar Creative Board | No trae `pantallas/`: sus pantallas se calculan comparando rutas con la base. |
| El carril no puede correr aislado | Se muestra como «en construcción», sin pantalla viva. |
| Se alcanza el tope de servidores | Se apaga el menos usado sin pantallas a la vista; si no hay ninguno, el carril nuevo queda apagado con aviso. |
| Se borra `.local/` | Se pierde solo el resumen de novedades y hay que volver a abrir el visor. |
| Otra página del navegador intenta escribir en el servidor local | Rechazado: el origen no es el lienzo. |
| Un archivo trae una `version` mayor que la conocida | Quien lo lee se detiene con error y no escribe. |

## Criterios de aceptación

De esta entrega (spec y contrato):

- [x] La spec sigue `_standards/component-spec.md`.
- [x] `references/contrato.md` define cada archivo con sus campos obligatorios y un ejemplo que parsea: mapa,
      pantalla, comentario, ronda, copia de pantalla, carriles, sección del perfil y estado local.
- [x] `references/interfaz.md` define los comandos con argumentos, salida y códigos: abrir el visor, esperar el
      próximo envío, listar pendientes, tomar, responder, mover, chequeo del mapa y puesta al día.
- [x] Recoge las seis decisiones de la prueba técnica.
- [x] Define los estados del comentario y quién mueve cada uno; solo la persona builder marca `verificado`.
- [x] Todos los formatos se leen y escriben con Python de la biblioteca estándar y JavaScript sin compilación.
- [x] `tools/p60-lint.sh` sin fallas ni avisos (0 FAIL, 0 WARN), ya con `SKILL.md` y el registro en `skills/_index.md`.

De la skill y el primer uso:

- [x] `SKILL.md` cubre a quien orquesta, a quien construye una pantalla y a quien recibe un comentario, y es lean: lo
      de consulta está en `references/`.
- [x] `references/primer-uso.md` cubre los cinco pasos del PRD, el producto nuevo y el producto con trabajo en vuelo.
- [x] Activación opcional, ofrecida una sola vez por `orquestar-pb` y anotada en el perfil.
- [x] La regla «quien crea o cambia una pantalla actualiza el mapa» está escrita para el trabajador, con
      `cb.py chequeo` como red de seguridad.
- [x] Cada comando y opción que nombra `SKILL.md` existe en `cb.py --help` y en la ayuda de sus subcomandos.
- [x] `p60 skills add creative-board` instala la skill con sus scripts, sin cambios en `tools/p60` (probado contra
      un directorio temporal).

Del componente, para pasar a `active`. Las casillas marcadas se cumplen en las pruebas automáticas de
`scripts/tests/`; las que dependen de un navegador real siguen abiertas hasta la prueba en un producto real:

- [x] `SKILL.md` con las 4 secciones del estándar, `scope: global`, registrada en `skills/_index.md`; ADR-004 escrito
      (en `proposed`: falta que la persona responsable lo acepte).
- [ ] Dado un mapa con pantallas, cuando se ejecuta `cb.py abrir`, entonces el lienzo muestra las pantallas vivas de
      la rama principal en sus estados y tamaños, unidas por sus conexiones; un segundo `abrir` reutiliza el visor.
- [ ] Dado el visor abierto, cuando se agrega un archivo a `pantallas/`, entonces la pantalla aparece sin recargar,
      marcada como nueva.
- [ ] Dado el visor abierto, cuando una pantalla carga, entonces no sale ninguna petición hacia los destinos de
      analítica del perfil.
- [x] Dado cada uno de los cinco tipos de ancla, cuando el builder comenta, entonces se crea un archivo que
      `cb.py chequeo` valida, con su copia cuando corresponde, y la copia se abre sin servidor ni red.
- [x] Dado un comentario por el camino `ahora`, cuando se guarda, entonces `cb.py esperar` termina con código 0 en 2
      segundos o menos y lo lista; dado un grupo de borradores, cuando se envía la ronda, entonces `esperar` los
      entrega juntos bajo su `R-NNN`.
- [x] Dado un comentario tomado por un orquestador, cuando otro ejecuta `tomar`, entonces recibe código 3.
- [x] Dado un comentario `resuelto`, cuando cualquier comando de `cb.py` intenta dejarlo `verificado`, entonces se
      rechaza con código 2.
- [ ] Dado un comentario cuyo elemento cambió o desapareció, cuando el visor carga la pantalla, entonces queda
      `cambio` o `ancla-perdida` y el builder accede a la copia original.
- [ ] Dado un worktree en curso, cuando el builder abre su carril, entonces el visor levanta su servidor con el
      comando del perfil y muestra solo las pantallas que la rama agrega o cambia, respetando el tope.
- [x] Dada una sesión nueva, cuando se ejecuta `cb.py puesta-al-dia`, entonces lista los comentarios sin atender y
      los huérfanos, las pantallas afectadas desde la última sincronización, y recalcula la vigencia.
- [x] Dado un producto con rutas que el mapa no tiene, cuando se ejecuta `cb.py chequeo`, entonces las lista y
      termina con código 1.
- [x] Dado un perfil sin la sección o con `Activado: no`, entonces `orquestar-pb` se comporta como antes.
- [ ] Prueba en un producto real: una ronda completa de revisión sin escribir feedback en el terminal, y los agentes
      resuelven los comentarios sin preguntar a qué elemento se refieren.

## Decisiones (ADR inline)

- **JSON para todos los archivos de datos; Markdown solo para la sección del perfil.** `backlog.py` lee su
  frontmatter con expresiones regulares, y le alcanza porque sus ítems son campos planos que escribe un solo script
  de Python. Aquí no alcanza: un comentario lleva estructuras anidadas (ancla con su caja, hilo, historial), lo
  escriben dos lenguajes (JavaScript en el visor, Python en los comandos) y su texto es libre, con comillas y saltos
  de línea que un lector de frontmatter hecho a mano rompe. JSON se lee y escribe de forma nativa en ambos, sin
  PyYAML. El costo es que JSON es menos cómodo de editar a mano; se acepta porque los comentarios se escriben desde el
  visor y con `cb.py`, y las pantallas son archivos chicos. La sección del perfil sí es Markdown: la edita una
  persona, convive con el resto de `PERFIL.md` y son siete datos planos que se leen línea por línea.
- **Una pantalla por archivo, y `mapa.json` solo en manos del orquestador.** Un único archivo de mapa chocaría en
  cada integración, porque cada carril agrega o cambia pantallas en su rama. Con un archivo por pantalla, dos ramas
  solo chocan si tocan la misma pantalla, que es un choque real. De paso, los carriles se calculan comparando
  carpetas.
- **Un archivo de pantalla describe origen y estado; el tamaño es una lista.** El PRD define la pantalla como origen
  + estado + tamaño. Guardar un archivo por cada tamaño duplicaría conexiones y pasos; la pantalla del lienzo se
  nombra `<id>@<tamano>` y los comentarios citan ambos.
- **Comentarios y copias viven en el checkout principal, no en cada rama.** Si viajaran con la rama, un comentario
  hecho sobre un carril quedaría invisible para el orquestador hasta integrar. `cb.py` resuelve esa carpeta desde
  cualquier worktree.
- **Las copias no se versionan** (propuesta por defecto, ver preguntas abiertas). Pesan y crecen con cada
  comentario; dejarlas fuera de git es reversible, meterlas no. El comentario versionado lleva texto, HTML del
  elemento y commit, que alcanzan para reconstruir.
- **El archivo de la ronda se escribe al final y es la señal de envío.** Así quien espera nunca ve una ronda a medio
  escribir, sin necesitar transacciones.
- **Los carriles se derivan, no se declaran.** La fuente es `git worktree list` más la `asignacion` de los ítems del
  backlog. Un archivo declarado se desincronizaría del backlog, que ya es la fuente de verdad.
- **Cuarta marca de vigencia, `por-revisar`.** El PRD nombra tres marcas, pero saber si un elemento cambió exige un
  navegador, y la puesta al día de inicio de sesión corre sin uno. Sin navegador solo se puede saber si el código de
  la pantalla cambió; fingir más sería dar marcas falsas.
- **`ya-no-aplica` puesto por un agente espera la confirmación del builder.** El PRD dice que el agente responde y
  el builder decide. Se modela sin estado nuevo: está cerrado cuando el último registro del historial es del builder.
  Confirmado por la persona responsable (2026-11-10).
- **Un comentario `verificado` es definitivo.** No se reabre; lo nuevo va en un comentario nuevo. Confirmado por la
  persona responsable (2026-11-10).
- **Los prototipos se ven en el mismo lienzo, bien rotulados.** Son otro tipo de origen (`origen.tipo: prototipo`).
  Confirmado por la persona responsable (2026-11-10), con la condición de que se distingan de la app. Hoy el rótulo
  lo da el `nombre` de la pantalla, que la skill pide empezar con «Prototipo · »; que el lienzo lo marque por su
  cuenta queda para el visor.
- **Tres lectores en un solo `SKILL.md`, con una sección de procedimiento por papel,** en vez de tres skills o de
  mandar al trabajador a una referencia. Quien construye una pantalla y quien recibe un comentario llegan con un
  encargo que nombra la skill: necesitan su parte a la vista, sin una segunda lectura. El ruteo del orquestador no
  se repite aquí: vive en `orquestar-pb` y se enlaza, porque dos copias derivan.
- **El primer mapa lo levanta un agente en su rama y entra por el modo de entrega del proyecto,** no escribiendo
  directo en la rama principal: `orquestar-pb` prohíbe eso salvo que el perfil diga otra cosa, y Creative Board no
  abre una excepción.
- **`tools/p60` no se toca.** El CLI ya reconoce cualquier skill con `scope: global` en su frontmatter y copia la
  carpeta completa, con `scripts/`, sin `__pycache__`.
- **Señal de vida por orquestador** en vez de suponer que todo lo tomado por otra sesión está muerto: el PRD admite
  dos sesiones a la vez.
- **Numeración correlativa `CB-NNNN`** en vez de identificadores por fecha: se citan en el backlog y en el chat. Vale
  porque hay un solo visor por proyecto y el alcance es local; no resiste a dos personas comentando en clones
  distintos a la vez, que el PRD deja fuera.
- **Un solo comando, `cb.py`, con el canal en un archivo propio** (`cb_canal.py`): el visor y el canal se construyen
  en paralelo sin editar el mismo archivo, y quien los usa ve un solo comando.

## Preguntas abiertas

El PRD no resuelve estos puntos y el contrato los necesita. Cada uno sigue con la propuesta por defecto hasta que la
persona responsable decida otra cosa. Las resueltas están más abajo.

| # | Pregunta | Propuesta por defecto (en el contrato) |
|---|---|---|
| 1 | ¿Las copias de pantalla se versionan? | No: `copias/` va en `.gitignore`. Quien clone el repo ve los comentarios sin sus copias. |
| 3 | ¿El builder puede acomodar las pantallas en el lienzo? | No en la primera versión: el lienzo las ordena por flujo y no se guardan posiciones. |
| 4 | ¿Qué pasos admite un estado? El PRD dice URL, almacenamiento y clics. | Esos tres más `esperar`. Escribir en un campo de formulario queda fuera; un estado que lo necesite se declara no reproducible. |
| 5 | ¿Qué hace la puesta al día con la vigencia si no hay navegador? | Marca `por-revisar` según los archivos cambiados; el visor fija la marca exacta al abrir. |
| 6 | ¿Cuándo se considera muerto a otro orquestador? | Sin señal de vida en 30 minutos (`--vida-min`). Nunca se retoma solo: lo decide el orquestador. |
| 7 | ¿Dónde va `creative-board/` si `backlog/` vive en otro repo que el código? | En el repo de código, porque las pantallas viajan con cada rama; `--perfil` apunta al perfil. |
| 8 | ¿Quién firma un comentario cuando hay una tríada? | `autor` toma la persona «Responsable» del perfil; el visor no identifica personas. |
| 10 | El ítem del canal del orquestador solo declara `skills/orquestar-pb/`, pero sus comandos viven en la skill de Creative Board. | `scripts/cb_canal.py`, archivo propio de esa pieza (`references/interfaz.md` §5). Conviene sumarlo a lo que ese ítem toca. |
| 11 | ¿El lienzo debe marcar por su cuenta las pantallas de origen `prototipo`? La condición de la persona responsable es que estén bien rotuladas. | Hoy el rótulo es el `nombre` («Prototipo · …»), que depende de quien escribe el archivo. Una marca visible en el lienzo es trabajo del visor. |
| 12 | Con un mapa parcial, `cb.py chequeo` termina con código 1 en cada vuelta. ¿Hace falta una forma de declarar rutas fuera del mapa a propósito? | No en la primera versión: el orquestador lo informa como esperado. Revisar tras la prueba en un producto real. |

**Resueltas por la persona responsable (2026-11-10):**

| # | Pregunta | Decisión |
|---|---|---|
| 2 | ¿Los prototipos HTML se ven en el mismo lienzo? (riesgo 6 del PRD) | Sí, en el mismo lienzo, siempre que estén bien rotulados. Son `origen.tipo: prototipo`. |
| 9 | ¿Un comentario `verificado` se puede reabrir? | No. Un comentario verificado es definitivo; lo nuevo va en un comentario nuevo. |
| — | ¿`ya-no-aplica` puesto por un agente cierra el comentario? | No: espera la confirmación de la persona builder, que lo confirma o lo reabre. |

## Changelog
| Version | Date | Author | Description |
|---------|------|--------|-------------|
| 0.1 | 2026-11-10 | Claude Fable 5.2 (Spec-Driven-Development) | Spec inicial en `draft`, con el contrato de archivos y la interfaz entre piezas. Recoge el PRD Maestro de la épica y las seis decisiones de la prueba técnica. Sin `SKILL.md` ni código todavía. |
| 0.2 | 2026-11-10 | Claude Fable 5.2 (Spec-Driven-Development) | `SKILL.md` para tres lectores (quien orquesta, quien construye una pantalla, quien recibe un comentario), `references/primer-uso.md` con los cinco pasos y el caso con trabajo en vuelo, `README.md` y ADR-004 (`proposed`). Registrada en `skills/_index.md`. Criterios cumplidos marcados; resueltas las preguntas 2 y 9 y confirmada la espera de `ya-no-aplica`. Sigue en `draft` hasta la prueba en un producto real. |
