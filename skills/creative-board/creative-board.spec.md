---
component: creative-board
type: skill
version: 0.7
status: draft
agent_role: architect
last_sync: 2026-11-10
depends_on: [SKILL-format, ADR-001, ADR-002, ADR-004, orquestar-pb]
---

# Creative Board — Spec

## Propósito
Darle a quien construye un producto un tablero local en el navegador donde ve sus pantallas como flujos conectados
—los prototipos de la especificación y las pantallas reales de cada app, vengan del repo que vengan—, deja comentarios
anclados a lo que ve, y cada comentario llega a quien corresponde: a quien itera el prototipo y su PRD, o al
orquestador del repo de esa app. Sin escribir el feedback en el terminal ni perder a qué elemento se refería.

**El tablero pertenece al producto, no a un repo de código.** El ida y vuelta de diseño es parte de la
especificación; un producto puede tener varios repos de código; el tablero mira la experiencia de usuario, no cómo
está partido el código. Sirve en dos etapas: diseñar antes de construir y revisar lo que los agentes construyen.

**Origen.** PRD Maestro de la épica `creative-board`, incluida su prueba técnica. Vía declarada: **apuesta**, aceptada
por la persona responsable del framework; no tiene nodo en el OST ni evidencia de usuarios todavía. Se prueba en un
producto real antes de publicarse.

**Quién lee esta spec.** Quienes construyen y mantienen el visor, los comentarios, los carriles, el canal y la
skill. El detalle que necesitan está en tres referencias, que son parte de esta spec:

| Referencia | Contiene |
|---|---|
| `references/contrato.md` | **Dónde vive el tablero (regla de hogar, §2.1)** y cada uno de sus archivos: ruta, formato, campos y un ejemplo válido |
| `references/interfaz.md` | Comandos de `scripts/cb.py`, direcciones del servidor del visor, mensajes entre el lienzo y las pantallas, y qué archivos construye cada pieza |
| `references/primer-uso.md` | Los cinco pasos para empezar en un producto nuevo o con trabajo en vuelo, y la mudanza de un tablero al repo de contexto |

## Contrato

- **Alcance de instalación:** `scope: global`, igual que `orquestar-pb`: acompaña a una persona, no se copia a las
  instancias y se instala con `p60 skills add creative-board`, sin cambios en el CLI. Lleva sus scripts dentro.
  Publicarla requiere ADR-004 aceptado (hoy `proposed`).
- **Dónde vive (regla de hogar).** Con repo de contexto, en `p60/creative-board/` de ese repo; sin él, en
  `creative-board/` del repo de código, junto a `backlog/` (modo de respaldo: lo construido hasta la versión 0.2,
  sin cambios). La regla, cómo se resuelve y sus casos están escritos una sola vez, en `references/contrato.md` §2.1;
  esta spec y los demás documentos la citan.
- **Input:** el repo de contexto del producto, si existe (prototipos junto a sus PRD); uno o más repos de código
  (git, worktrees), cada uno con su `backlog/PERFIL.md`: `contexto:` en el frontmatter y la sección «Creative
  Board»; los ítems de cada `backlog/` (para asociar pantallas, carriles y comentarios); lo que la persona builder
  hace en el visor.
- **Output:** el hogar del tablero: orígenes, mapa, pantallas, comentarios y rondas versionados; copias de pantalla
  y estado local (visita, señal de vida, pings, carriles) sin versionar; las posiciones de las pantallas van en el hogar, versionadas. Un servidor local mientras el
  visor está abierto. Nada fuera del hogar, salvo la sección del perfil de cada repo de código.
- **Piezas:**

  | Pieza | Qué hace | Dónde vive |
  |---|---|---|
  | Orígenes | Qué apps componen el tablero y en qué repo está cada una; los prototipos del repo de contexto son un origen implícito | `origenes.json` en el hogar; cómo se levanta cada app, en el perfil de su repo |
  | Mapa | Pantallas (origen + estado + tamaño), conexiones, retiradas y commit de la última sincronización por origen | `mapa.json` y `pantallas/` en el hogar |
  | Comentarios | Un archivo por comentario, con origen, ancla, camino, estado, contexto, vigencia e hilo; las rondas enviadas | `comentarios/` y `rondas/` en el hogar |
  | Visor | Servidor local e intermediario hacia la app, más la página del lienzo | `scripts/cb.py` y `scripts/visor/` |
  | Canal | Comandos para esperar envíos, tomarlos, responderlos y ponerse al día, filtrados por origen | `scripts/cb_canal.py`, invocado desde `orquestar-pb` y desde una sesión de contexto |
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
  9. **Carriles:** el tablero muestra la base (rama principal) de cada origen y, por cada worktree en curso de su
     repo, las pantallas que esa rama agrega o cambia, servidas por su propio servidor de desarrollo, con un tope
     simultáneo para todo el tablero.
  10. **Varios orígenes.** Cada app se declara una vez (`contrato.md` §11 y §9) y cada pantalla dice de qué origen
      viene. Un flujo y una conexión pueden cruzar orígenes.
  11. **Ruteo por origen.** Un comentario sobre un prototipo llega a quien itera el prototipo y su PRD en contexto;
      uno sobre una pantalla de una app, al orquestador del repo de esa app. Cada sesión recibe solo lo suyo
      (`contrato.md` §5.8).
  12. **Ramas en el repo de contexto.** Con el hogar en contexto, los cambios al tablero de cada persona viven en su
      rama de ese repo y se integran por merge; los identificadores de comentarios y rondas son al azar para que dos
      ramas o dos clones no choquen (`contrato.md` §1 y §12).
  13. **Orden manual compartido.** Cualquiera acomoda las pantallas; las posiciones las escribe solo el visor, en
      `posiciones.json` del hogar (versionado, una entrada por línea), y una pantalla nueva aparece junto a su flujo sin
      mover las acomodadas (`contrato.md` §10).
  14. **Ping antes de dar a otra sesión por caída** (`contrato.md` §10).

- **Lo que la skill le pide a cada lector** (`SKILL.md`, una sección del procedimiento por papel):

  | Lector | Qué hace | Con qué |
  |---|---|---|
  | Quien orquesta un repo de código | Hace el primer uso de su repo, abre el visor, exige el mapa al día en la definición de terminado de cada encargo, corre el chequeo y sincroniza su origen. En modo de respaldo es además quien conduce el tablero: escribe `mapa.json` y commitea el hogar | `cb.py hogar`, `abrir`, `cerrar`, `chequeo`, `sincronizar`; el ruteo de comentarios está en `orquestar-pb` |
  | Quien trabaja en el repo de contexto | Conduce el tablero en su rama (orígenes, mapa, commits del hogar), declara los prototipos como pantallas y atiende los comentarios que van a contexto: itera el prototipo y su PRD | `cb.py esperar`, `tomar --trabajo`, `responder` con un identificador `ctx-…` |
  | Quien construye o cambia una pantalla | Crea o edita el archivo de su pantalla en el mismo trabajo, en la carpeta que dice `cb.py hogar`: origen, `archivos` de código que la componen, estados, conexiones e `item`. Retira, no borra | `pantallas/<id>.json`; `cb.py chequeo --worktree` antes de entregar |
  | Quien recibe un comentario | Lee ancla y copia, contrasta con el estado actual y responde: `resuelto` con commit, `ya-no-aplica` con el motivo, o una pregunta en el hilo. Nunca adivina | `cb.py ver`, `cb.py responder` |

- **Primer uso** (`references/primer-uso.md`), una vez por producto y conducido por quien orquesta: (1) reconocer el
  proyecto y completar la sección del perfil, comprobando cada comando; (2) levantar el primer mapa de la rama
  principal, cada pantalla en su estado normal; (3) enlazar las pantallas con los ítems en curso y en revisión;
  (4) poner al día el trabajo en vuelo: las ramas anteriores se ven por comparación de rutas y los agentes vivos
  reciben la regla nueva; (5) la persona builder revisa el mapa en el tablero y lo corrige con comentarios. La
  activación es opcional, la ofrece `orquestar-pb` una sola vez y queda anotada en el perfil. El mapa puede partir
  solo con las pantallas del trabajo en curso. Con repo de contexto, el primer uso crea el hogar ahí y declara los
  orígenes; puede partir solo con prototipos, antes de que exista un repo de código. Un producto que ya tiene
  `creative-board/` en su repo de código y tiene repo de contexto lo muda una vez (`references/primer-uso.md`,
  «Mudar el tablero al repo de contexto»).

- **Invariantes:**
  - **Solo la persona builder marca `verificado`**, y también `enviado` y `reabierto`. Esas transiciones existen solo
    en el visor; ningún comando de `cb.py` las hace y `cb.py chequeo` denuncia un historial que diga otra cosa.
  - **Nada se borra.** Una pantalla se retira y conserva sus comentarios; un comentario se cierra. Un comentario
    nunca depende de que su ancla exista: lleva su texto, su copia y su commit.
  - **Todo el estado vive en archivos.** Nada depende de la memoria de una sesión ni de que el visor esté abierto: el
    canal del orquestador funciona con el visor cerrado.
  - **Un solo hogar por producto y un solo visor por hogar**; un segundo arranque lo reutiliza, se invoque desde el
    repo que se invoque. **Cada comentario lo toma una sola sesión** y queda escrito quién.
  - **El destino de un comentario lo fija su origen** y no se edita. Una sesión no puede tomar un comentario de un
    destino que no atiende.
  - **El orquestador es el único canal hacia los agentes de un repo de código.** Creative Board no lanza agentes ni
    escribe en `backlog/`. Lo que va a contexto lo atiende una sesión de contexto, con el mismo canal.
  - **Las posiciones las escribe solo el visor.** Ningún comando de `cb.py` escribe `posiciones.json`; `chequeo` solo valida su formato.
  - **Compatibilidad.** Todo archivo válido en la versión 0.2 sigue siéndolo; un hogar sin `origenes.json` se
    comporta como en 0.2.
  - **Sin dependencias:** Python 3.9+ de la biblioteca estándar y JavaScript sin paso de compilación. Sin paquetes,
    sin navegador automatizado.
  - **Solo local.** El servidor escucha en `127.0.0.1`, rechaza escrituras cuyo origen no sea el propio lienzo y
    nunca escribe fuera del hogar. No ejecuta comandos de git que escriban.
  - **El producto no se modifica para verse en el tablero.** Lo que el visor necesita lo agrega el intermediario al
    servir la página.
  - **Opcional.** Sin la sección del perfil, o con `Activado: no`, `orquestar-pb` se comporta igual que antes.
  - **Del repo de contexto escribe solo `p60/creative-board/`**, que es zona libre. Nunca toca un PRD, el OST ni la
    evidencia: eso lo hace la sesión de contexto con las reglas del repo de contexto, y nunca sobre un PRD congelado.
  - No decide alcance: un comentario enviado vale como palabra de la persona responsable para un ajuste; un cambio
    de alcance sigue pidiendo aprobación en `orquestar-pb`.

## Casos de borde

| Situación | Qué pasa |
|---|---|
| Producto sin hogar o sin sección en el perfil | `cb.py` termina con código 4. El primer uso lo conduce la skill, una sola vez. |
| El perfil declara `contexto:` y esa ruta no existe en esta máquina | Código 4, con la ruta. No se recurre al repo de código: abriría un segundo tablero. |
| El perfil declara `contexto:` y el tablero todavía está en `creative-board/` del repo de código | Código 4: el mensaje dice dónde debe vivir y remite a la mudanza. No se usan los dos. |
| Tablero solo con prototipos, sin ningún repo de código todavía | Válido: `origenes.json` con la lista vacía. No depende de ningún perfil. |
| El repo de un origen no está en esta máquina, o su perfil no lo activa | Ese origen queda `sin-repo`: sus pantallas se ven como tarjetas con el aviso. El resto del tablero funciona. |
| El repo de un origen está en otra carpeta que la que dice `origenes.json` | El primer comando de `cb.py` que corre desde ese repo anota la ruta real en el estado local. |
| Una pantalla o un comentario nombra un origen no declarado | Error de `formato` en el chequeo; el lienzo no la dibuja y la lista entre los errores. |
| Dos apps tienen una pantalla con el mismo nombre natural | El `id` es único en el tablero: se antepone el origen (`panel-inicio`). |
| Pantalla declarada cuya ruta existe solo en un carril | Se dibuja en ese carril, no en la base, y se puede comentar ahí; el pin se ve solo en la tarjeta de ese carril. No es un hallazgo del chequeo. Para una pantalla que sí existe en la base, el comentario hecho en un carril muestra su pin solo en la tarjeta del carril; en la de la base (y en la «integrada») va un indicador aparte, «N comentarios en <carril>», que abre esos comentarios en la bandeja. |
| Pantalla declarada cuya ruta no existe en ningún checkout de su origen | Tarjeta «sin ruta»; el chequeo la informa como `pantalla-sin-ruta`. |
| La rama del repo de contexto y la de un repo de código no se corresponden | El tablero no lo supone nunca: cada pantalla se dibuja donde su ruta existe. La cabecera muestra la rama del tablero y la de cada origen. |
| Una sesión intenta tomar un comentario de otro destino | Código 3, con el nombre del destino. |
| Se comenta y ninguna sesión atiende ese destino | Queda pendiente en archivos. El lienzo y `puesta-al-dia` muestran cuántos esperan en cada destino y si alguien lo atiende. |
| Comentario sobre un prototipo cuyo PRD ya está congelado (`activas/`) | La sesión de contexto responde en el hilo con lo que implica y lo deja `en-trabajo` hasta que la persona responsable decida. |
| Comentario escrito sobre el prototipo que en realidad es de la app | Quien lo tomó lo dice en el hilo y lo devuelve a la ronda; el builder lo reescribe sobre la pantalla correcta. `origen` no se edita. |
| Una ronda trae comentarios para varios destinos | Cada sesión recibe la ronda con los suyos. |
| Se cambia la rama del repo de contexto con el visor abierto | El visor recarga todo y lo dice. Las copias de pantallas que no están en esa rama se ignoran y se conservan; las posiciones cambian con la rama, porque son parte del tablero. |
| Un agente responde un comentario que no existe en la rama actual del tablero | Código 4, con el nombre de la rama. |
| El mismo comentario cambió en dos ramas y choca al mergear | Se resuelve a mano con la regla de `contrato.md` §12; mientras tenga marcas de conflicto es `formato` y nadie escribe sobre él. |
| Un comentario llega a otra máquina sin su copia | `cb.py ver` lo dice; el agente trabaja con el HTML del ancla y el commit. El chequeo lo informa como aviso. |
| El puerto fijo de un origen está ocupado por otra cosa | La base de ese origen queda en `error` y lo dice. |
| Pantalla nueva en un flujo que la persona ya acomodó | Aparece junto a su flujo, marcada como nueva, sin mover ninguna acomodada. |
| Otra sesión no da señal hace más de 30 minutos | `puesta-al-dia` le deja un ping y espera; solo sin respuesta sus comentarios quedan huérfanos, y aun así nadie los retoma solo. |
| El mapa parte solo con las pantallas del trabajo en curso | `cb.py chequeo` lista el resto como `ruta-sin-pantalla` y termina con código 1. Es lo esperado mientras el mapa crece: se informa, no se silencia. |
| Modo de respaldo: un agente vivo recibe la regla del mapa y su rama no trae `creative-board/` | Trae la rama principal a la suya y agrega solo sus pantallas. Si no puede, lo informa y entrega sin archivos de pantalla; al integrar, el chequeo las señala. |
| Un comentario admite dos lecturas | El agente pregunta en el hilo sin mover el estado y avisa al orquestador. No elige una. |
| La persona responde la pregunta de un agente | Caja de respuesta en el detalle, mientras el comentario no esté cerrado. En `en-trabajo` se agrega al hilo y `esperar` la entrega una sola vez a quien lo tomó; en `resuelto` lo reabre con la respuesta como motivo; en `verificado` o `ya-no-aplica` confirmado se rechaza (`contrato.md` §5.4). |
| La persona aprueba un carril | Solicitud `pedida` en `.local/aprobaciones/`, no git. El orquestador del origen la toma, integra la rama a la principal en local (no despliega ni hace push) y la marca `hecha`, o la rechaza con motivo. Mientras tanto el carril dice «aprobado, integrando…»; al integrarse, desaparece solo (`contrato.md` §8.1). |
| Dos sesiones intentan tomar la misma aprobación | Gana la primera; la segunda recibe código 3. La persona puede retirarla solo mientras nadie la tomó. |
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
| Dos sesiones toman el mismo comentario | Gana la primera; la segunda recibe código 3 y el nombre de quien lo tomó. |
| La sesión que lo tomó murió | `puesta-al-dia` lo clasifica como huérfano por su señal de vida y el ping sin respuesta; se recupera con `tomar --retomar`. |
| El agente recibe un comentario que ya no corresponde | Responde `ya-no-aplica` con el motivo; el builder confirma o lo reabre reformulado. |
| Un ajuste `ahora` resulta mayor | El orquestador lo devuelve a la ronda con una nota; vuelve a `borrador`. |
| Dos escrituras simultáneas sobre un comentario | Candado de escritura y renombrado atómico; quien no obtiene el candado reintenta. |
| Dos carriles agregan pantallas a la vez | No chocan: cada pantalla es un archivo y `mapa.json` solo lo escribe quien conduce el tablero. |
| Rama abierta antes de adoptar Creative Board | Sus pantallas se calculan comparando rutas con la base. Con el hogar en contexto todos los carriles se calculan así. |
| El carril no puede correr aislado | Se muestra como «en construcción», sin pantalla viva. |
| Se alcanza el tope de servidores | Se apaga el menos usado sin pantallas a la vista; si no hay ninguno, el carril nuevo queda apagado con aviso. |
| Se borra `.local/` | Se pierden el resumen de novedades y el orden manual, y hay que volver a abrir el visor. |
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

Del rediseño del hogar (versión 0.3, solo documentos):

- [x] La regla de hogar está escrita una sola vez (`references/contrato.md` §2.1) y los demás documentos la citan.
- [x] El contrato define, cada uno con un ejemplo que parsea: `origenes.json`, la pantalla con su origen, el
      comentario con su origen y su destino, los identificadores al azar, qué se versiona en el repo de contexto, los
      carriles con varios repos, el archivo de posiciones y el ping entre sesiones.
- [x] `references/interfaz.md` define la resolución del hogar, qué atiende cada sesión, `cb.py hogar` y
      `POST /api/posiciones`.
- [x] `SKILL.md`, `references/primer-uso.md`, `README.md`, la referencia de `orquestar-pb` y ADR-004 dicen lo mismo.
- [x] `tools/p60-lint.sh` sin fallas ni avisos.

De la implementación del hogar en contexto (versión 0.4; cada casilla tiene su prueba en `scripts/tests/` y, las de navegador, capturas en `user-workbench/creative-board/evidencia-bl-014/` del taller):

- [x] Dado un perfil con `contexto:` y un repo de contexto con `p60/creative-board/`, cuando se ejecuta cualquier
      comando de `cb.py` desde el repo de código, desde uno de sus worktrees o desde el repo de contexto, entonces
      todos trabajan sobre ese mismo hogar; y dado un perfil sin `contexto:`, entonces el hogar es `creative-board/`
      del repo de código y todo se comporta como en 0.2.
- [x] Dado un perfil con `contexto:` cuya ruta no existe, entonces `cb.py` termina con código 4 y no crea ni usa un
      tablero en el repo de código.
- [x] Dado un `origenes.json` con dos apps de dos repos, cuando se abre el visor, entonces el lienzo muestra
      pantallas de ambas y prototipos del repo de contexto en un mismo flujo, cada una rotulada con su origen y
      servida desde el intermediario de su origen.
- [x] Dado un comentario sobre una pantalla de `web`, entonces despierta solo al `esperar` del orquestador del repo
      de `web`; dado uno sobre un prototipo, entonces despierta solo al `esperar` de una sesión de contexto; y dado
      que cualquiera intenta tomar el del otro, entonces recibe código 3.
- [x] Dado un worktree en curso en el repo de un origen, cuando el builder abre su carril, entonces se ven las
      pantallas que esa rama agrega o cambia, calculadas contra la base de ese origen.
- [x] Dadas dos ramas del repo de contexto en las que se comentó y se agregaron pantallas, cuando se mergean,
      entonces no hay conflicto por identificadores y `cb.py chequeo` termina sin hallazgos de `formato`.
- [x] Dado un tablero con archivos de la versión 0.2 (`CB-0007`, `R-003`, pantallas sin `origen.de`), entonces se
      leen, se muestran y se responden igual.
- [x] Dado el visor abierto, cuando la persona arrastra una pantalla, entonces su posición persiste al recargar y al
      reabrir; cuando aparece una pantalla nueva, entonces queda junto a su flujo sin mover las acomodadas; y ningún
      comando de `cb.py` modifica `posiciones.json`, que es del equipo y se integra por merge entre ramas.
- [x] Dada una sesión sin señal reciente con su `esperar` en curso, cuando otra ejecuta `puesta-al-dia`, entonces la
      primera responde el ping y sus comentarios quedan como ajenos vivos.
- [x] Verificado en navegador sobre un producto con repo de contexto y al menos un repo de código.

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
      entrega juntos bajo su `R-ID`.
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
- **El tablero vive en el repo de contexto cuando existe** (decisión de la persona responsable, 2026-11-10; ADR-004).
  La alternativa, que fue lo construido hasta 0.2, era el repo de código junto a `backlog/`. Se descarta como hogar
  principal porque ata el tablero a un repo cuando el producto puede tener varios, y porque deja el ida y vuelta de
  diseño fuera de la especificación. Se conserva como modo de respaldo para el producto sin repo de contexto.
- **Una sola regla de hogar, con el dato que ya existe.** `contexto:` del perfil decide, igual que en `orquestar-pb`.
  No se agrega una opción propia: dos datos que dicen lo mismo derivan.
- **El modo lo dice el contenido del hogar** (`origenes.json` presente o no), no una bandera. Así el modo de
  respaldo es exactamente el código de 0.2 con un origen implícito, y no hay un estado intermedio que probar.
- **Los orígenes se declaran en los dos lados, sin repetir ningún dato.** El repo de contexto dice qué apps
  componen el tablero y en qué repo están; el perfil de cada repo dice cómo se levanta su app y con qué
  identificador figura. Se descartó declarar todo en el repo de contexto: el comando para levantar una app cambia
  con su código y lo comprueba quien orquesta ahí, y además obligaría a cada orquestador a reconocerse comparando
  rutas de disco, que cambian de una máquina a otra. Se descartó declarar todo en los perfiles: ningún repo de código
  sabe qué otros repos tiene el producto. Detalle en `contrato.md` §11.
- **El destino de un comentario se deduce de su origen y no se guarda aparte.** Un campo de destino editable abriría
  la puerta a comentarios que cambian de dueño sin que la persona lo vea.
- **Con el hogar en contexto, los archivos de pantalla se escriben en el hogar y no viajan con la rama de código.**
  Es la consecuencia de que cada cambio de pantallas viva en una rama del repo de contexto. El costo es que el
  archivo de pantalla ya no va en el mismo commit que su código; lo cubren el chequeo sobre el worktree y el cálculo
  de carriles por rutas, que ya existía para las ramas anteriores a Creative Board. En modo de respaldo siguen
  viajando con la rama.
- **Identificadores al azar en vez de correlativos.** `CB-NNNN` suponía un solo visor y un solo clon; con ramas y
  varias personas, dos cuentan igual y chocan. Se descartó numerar por persona (`CB-ana-0007`): la misma persona en
  dos ramas choca igual. Ocho caracteres de base 32 dan un billón de combinaciones; si aun así dos coinciden, es un
  conflicto visible al mergear, no una pérdida silenciosa. El costo es que se dictan peor; se acepta porque los
  citan agentes y el tablero, no personas de memoria. Los identificadores anteriores siguen siendo válidos.
- **Comentarios y copias viven en un solo lugar por máquina, no en cada rama de código.** Si viajaran con la rama de
  código, un comentario hecho sobre un carril quedaría invisible para el orquestador hasta integrar. `cb.py` resuelve
  el hogar desde cualquier worktree.
- **Las copias no se versionan, tampoco en el repo de contexto** (propuesta por defecto, ver preguntas abiertas).
  Guardan todo lo que había en pantalla, incluidos datos de una sesión local, y el repo de contexto lo clona más
  gente que el de código; pesan y crecen con cada comentario; dejarlas fuera de git es reversible, meterlas no. El
  comentario versionado lleva texto, HTML del elemento y commit, que alcanzan para reconocerlo.
- **Las posiciones son compartidas por el equipo y van versionadas** (decisión de la persona responsable, 2026-11-10: una sola fuente de verdad, la implementación más simple). Van en `posiciones.json` del hogar, junto a `mapa.json`, que solo escribe el visor, con las claves ordenadas y una entrada por línea para que git solo choque si dos ramas movieron la misma pantalla. «Vistas personales» quedan fuera.
- **El ping decide la clasificación, nunca la acción.** Una sesión que no responde queda huérfana, pero nadie la
  retoma sola: una sesión viva sin `esperar` en curso no puede responder.
- **Una sesión de contexto ocupa el papel de orquestador ante el contrato,** con un identificador `ctx-…`, en vez
  de un rol nuevo. Las transiciones son las mismas y no hay que tocar la tabla de estados.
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
- **Un solo comando, `cb.py`, con el canal en un archivo propio** (`cb_canal.py`): el visor y el canal se construyen
  en paralelo sin editar el mismo archivo, y quien los usa ve un solo comando.

## Preguntas abiertas

Ni el PRD ni la decisión de hogar resuelven estos puntos y el contrato los necesita. Cada uno sigue con la propuesta
por defecto, ya aplicada en el contrato, hasta que la persona responsable decida otra cosa. Las resueltas están más
abajo.

Del hogar en contexto:

| # | Pregunta | Propuesta por defecto (en el contrato) |
|---|---|---|
| 13 | ¿Qué muestra el tablero cuando la rama del repo de contexto y la rama de un repo de código no corresponden entre sí? | No se supone correspondencia. El tablero lee el mapa de la rama del tablero y dibuja cada pantalla donde su ruta existe: en la base de su origen, en los carriles que la tienen, o como tarjeta «sin ruta». La cabecera muestra la rama del tablero y la de cada origen (`contrato.md` §8). |
| 14 | ¿Cómo se asocia un comentario sobre un prototipo a un trabajo en contexto, si ahí no hay orquestador ni backlog? | Lo toma una **sesión de contexto** (`ctx-…`) con el mismo canal, y se asocia a un `trabajo`: `<épica>/<feature>` o `validate:<oportunidad>/<idea>`, deducido de la carpeta del prototipo. Si nadie atiende, queda pendiente y el tablero lo muestra. Un PRD congelado no se toca sin la persona responsable (`contrato.md` §5.8). |
| 15 | ¿Qué pasa con un producto cuyo contexto y código están en el mismo repo (`p60/` dentro del repo de código)? | Es un hogar en contexto: `p60/creative-board/`, con la app declarada con `repo: "."`. Una sola sesión, el orquestador, atiende sus apps y lo que va a contexto. La rama del tablero y la base de la app son el mismo checkout, así que una rama `tablero/…` sale de la principal y lleva solo cambios del tablero (`contrato.md` §2.1 y §12). |
| 16 | ¿Qué hace `cb.py` si `contexto:` está declarado y el repo de contexto no está en esta máquina? | Código 4. No recurre al repo de código, a diferencia de `orquestar-pb`, que sigue en construcción directa: aquí seguir abriría un segundo tablero que después habría que juntar. |
| 17 | ¿Las posiciones de las pantallas son por persona o compartidas? | **Compartidas** y versionadas, en `posiciones.json` del hogar (decisión de la persona responsable, 2026-11-10). Las vistas personales son una idea futura. |
| 18 | ¿Las copias de pantalla se versionan, ahora que el hogar puede estar en el repo de contexto? (antes #1, que sigue abierta) | No, por privacidad, peso y reversibilidad. Un comentario que cruza de máquina llega sin su copia. Alternativa: versionar solo el HTML de la copia, sin sus recursos. |
| 19 | ¿`cb.py` debe impedir que se escriba el tablero en la rama principal del repo de contexto cuando trabajan varias personas? | No: muestra la rama y la convención la da la skill. Impedirlo exigiría saber cuántas personas trabajan, que no es un dato del tablero. |
| 20 | ¿Quién commitea el hogar cuando quien trabaja es el orquestador de un repo de código? | Solo si su perfil lo autoriza («Commits en el context repo»), y solo `p60/creative-board/`. Si no, lo deja escrito y lo commitea la persona o la sesión de contexto. |
| 21 | Con el hogar en contexto, el archivo de una pantalla ya no va en el mismo commit que su código. ¿Se acepta? | Sí: es lo que permite que cada cambio de pantallas viva en una rama del repo de contexto. La red de seguridad es `cb.py chequeo --worktree` antes de entregar. |
| 22 | ¿Un producto sin repo de contexto puede juntar dos repos de código en un tablero? | No en esta versión: el modo de respaldo es de un repo. Para juntarlos se crea el repo de contexto. |
| 23 | El template del repo de contexto no nombra `p60/creative-board/`. | La implementación lo agrega al árbol y a «Dónde va cada cosa» del template, y comprueba que `p60 lint` no objete la carpeta. `templates/` es zona caliente: va como paso propio del plan. |

Que siguen de la versión anterior:

| # | Pregunta | Propuesta por defecto (en el contrato) |
|---|---|---|
| 4 | ¿Qué pasos admite un estado? El PRD dice URL, almacenamiento y clics. | Esos tres más `esperar`. Escribir en un campo de formulario queda fuera; un estado que lo necesite se declara no reproducible. |
| 5 | ¿Qué hace la puesta al día con la vigencia si no hay navegador? | Marca `por-revisar` según los archivos cambiados; el visor fija la marca exacta al abrir. |
| 8 | ¿Quién firma un comentario cuando hay una tríada? | `autor` toma la persona «Responsable» del perfil; el visor no identifica personas. Con el hogar en contexto y sin perfil, el nombre configurado en git en ese repo. Con varias personas, cada una comenta en su máquina y en su rama. |
| 10 | El ítem del canal del orquestador solo declara `skills/orquestar-pb/`, pero sus comandos viven en la skill de Creative Board. | `scripts/cb_canal.py`, archivo propio de esa pieza (`references/interfaz.md` §5). Conviene sumarlo a lo que ese ítem toca. |
| 11 | ¿El lienzo debe marcar por su cuenta las pantallas de origen `prototipo`? La condición de la persona responsable es que estén bien rotuladas. | Con varios orígenes, el lienzo rotula cada pantalla con el `nombre` de su origen («Prototipos», «Sitio de reservas»), que sale de `origenes.json` y no depende de quien escribe la pantalla. En modo de respaldo sigue valiendo el `nombre` «Prototipo · …». |
| 12 | Con un mapa parcial, `cb.py chequeo` termina con código 1 en cada vuelta. ¿Hace falta una forma de declarar rutas fuera del mapa a propósito? | No en la primera versión: el orquestador lo informa como esperado. Revisar tras la prueba en un producto real. |

**Resueltas por la persona responsable (2026-11-10):**

| # | Pregunta | Decisión |
|---|---|---|
| 2 | ¿Los prototipos HTML se ven en el mismo lienzo? (riesgo 6 del PRD) | Sí, en el mismo lienzo, siempre que estén bien rotulados. Son `origen.tipo: prototipo`. |
| 3 | ¿El builder puede acomodar las pantallas en el lienzo? | Sí: orden libre, siempre, sin congelar el tablero ni pausar agentes. Las posiciones van en un archivo que solo escribe el visor (`contrato.md` §10), compartido por el equipo (#17). |
| 6 | ¿Cuándo se considera muerta a otra sesión? | Sin señal de vida en 30 minutos (`--vida-min`) **y** sin respuesta a un ping. Nunca se retoma sola. |
| 7 | ¿Dónde va el tablero si `backlog/` vive en otro repo que el código? | Ya no depende de eso: el tablero pertenece al producto. Con repo de contexto vive ahí; sin él, en el repo de código (`contrato.md` §2.1). |
| 9 | ¿Un comentario `verificado` se puede reabrir? | No. Un comentario verificado es definitivo; lo nuevo va en un comentario nuevo. |
| — | ¿`ya-no-aplica` puesto por un agente cierra el comentario? | No: espera la confirmación de la persona builder, que lo confirma o lo reabre. |

## Changelog
| Version | Date | Author | Description |
|---------|------|--------|-------------|
| 0.1 | 2026-11-10 | Claude Fable 5.2 (Spec-Driven-Development) | Spec inicial en `draft`, con el contrato de archivos y la interfaz entre piezas. Recoge el PRD Maestro de la épica y las seis decisiones de la prueba técnica. Sin `SKILL.md` ni código todavía. |
| 0.2 | 2026-11-10 | Claude Fable 5.2 (Spec-Driven-Development) | `SKILL.md` para tres lectores (quien orquesta, quien construye una pantalla, quien recibe un comentario), `references/primer-uso.md` con los cinco pasos y el caso con trabajo en vuelo, `README.md` y ADR-004 (`proposed`). Registrada en `skills/_index.md`. Criterios cumplidos marcados; resueltas las preguntas 2 y 9 y confirmada la espera de `ya-no-aplica`. Sigue en `draft` hasta la prueba en un producto real. |
| 0.3 | 2026-11-10 | Claude Fable 5.2 (Spec-Driven-Development) | Rediseño del hogar: el tablero pertenece al producto. Con repo de contexto vive en `p60/creative-board/` y toma pantallas de varios orígenes (prototipos y apps de uno o más repos); sin él, sigue en el repo de código como modo de respaldo. Ruteo de comentarios por origen, sesión de contexto, ramas del repo de contexto, identificadores al azar, posiciones por persona y ping entre sesiones. Solo documentos: contrato, interfaz, skill, primer uso, ADR-004 y un plan de implementación temporal. Decisión de la persona responsable (2026-11-10). |
| 0.4 | 2026-11-10 | Claude Sonnet 5.5 (Software-Engineering) | Implementación del hogar en contexto (BL-014) y del orden manual (BL-010): `scripts/cb_hogar.py`, orígenes, ruteo por origen, identificadores al azar, carriles por origen, `cb.py hogar`, `POST /api/posiciones` y arrastre en el lienzo. Dos decisiones de la persona responsable: las posiciones son compartidas (`posiciones.json` en el hogar, versionado, una entrada por línea) y el comentario hecho en un carril deja un indicador en la tarjeta de la base. Desviaciones del contrato y de la interfaz anotadas en `references/`. Se borra el plan temporal. |
| 0.5 | 2026-11-10 | Claude Sonnet 5.5 (Software-Engineering) | BL-018, arreglos de la revisión independiente: una app lenta se recupera sola y reintentar no deja servidores huérfanos; un comentario ilegible se salta con aviso al listar; `ver` valida `ancla.pantalla` y `contexto.copia`; `cb.py abrir` asegura el `.gitignore` del hogar y `chequeo` avisa; `interfaz.md` al día con el código. |
| 0.6 | 2026-11-10 | Claude Fable 5.2 (Product-Design) | BL-019 y BL-024, de la primera prueba de la persona responsable: el lienzo se recorre con el trackpad (dos dedos mueven la vista, la pinza acerca hacia el cursor, también sobre una pantalla en uso; mensaje `cb:rueda`) y mover una pantalla es evidente (se arrastra entera, con cursor, asa, contorno y pista de primera visita; las de un carril dicen que no se mueven). Dos defectos que solo aparecían con un puntero real: el doble clic para usar una pantalla no llegaba, y una pantalla soltada saltaba al final de su fila. Sin cambios en el contrato ni en el servidor. |
| 0.7 | 2026-11-10 | Claude Sonnet 5.5 (Software-Engineering) | BL-020 y BL-021, de la primera prueba de la persona responsable: la persona responde en el hilo de un comentario (acción `responder`; `esperar` entrega la respuesta una sola vez a quien lo tomó, con el hilo; `tomado.hilo_visto`) y aprueba un carril desde el tablero (solicitud `.local/aprobaciones/`, comandos `aprobaciones`, `tomar-aprobacion` y `resolver-aprobacion`; el tablero no ejecuta git; aprobar integra en local, no despliega). Contrato §5.4, §5.6, §8.1 y §10; interfaz y `orquestar-pb` al día. |
| 0.8 | 2026-11-10 | Claude Fable 5.2 (Product-Design) | BL-022: barra de herramientas flotante con los modos del tablero y atajos de una tecla (Seleccionar, Mover la vista, Comentar, Comentar el lienzo), «Enviar ronda» junto a ellos y ayuda de gestos; el zoom flota abajo a la derecha. Al soltar una pantalla sobre otra acomodada queda en el lugar libre más cercano (`contrato.md` §10, propuesta por defecto del orquestador). Sin cambios en el servidor. |
