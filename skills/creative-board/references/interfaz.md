# Interfaz entre las piezas de Creative Board

Lee esta referencia al implementar o invocar los comandos de Creative Board. Define cómo se hablan el visor, el canal
(orquestadores y sesión de contexto) y los agentes: los comandos de `scripts/cb.py`, las direcciones del servidor del visor y los mensajes
entre el lienzo y las pantallas. Los formatos de los archivos están en `references/contrato.md`.

## Contenido

1. `scripts/cb.py`: reglas generales
2. Comandos
3. Servidor del visor
4. Mensajes entre el lienzo y las pantallas
5. Quién construye qué

## 1. `scripts/cb.py`: reglas generales

Un solo script, Python 3.9 o superior, solo biblioteca estándar. Es la única forma en que los orquestadores, la sesión
de contexto y los agentes escriben comentarios y rondas; los archivos de `pantallas/` sí se editan a mano y se validan
con `chequeo`.

**Dónde trabaja.** `cb.py` resuelve el hogar del tablero en cada comando, con la regla de hogar de `contrato.md` §2.1,
y trabaja ahí. Quien lo invoca no le pasa rutas: un agente en un worktree de `agenda-web`, el orquestador de
`agenda-panel` y una sesión en el repo de contexto llegan al mismo hogar. `cb.py hogar` dice cuál es.

| Opción global | Qué hace |
|---|---|
| `--dir RUTA` | Usa esa carpeta como hogar, sin resolver nada. |
| `--perfil RUTA` | Usa ese perfil en vez de `backlog/PERFIL.md` del repo donde corre el comando. Para repos cuyo `backlog/` vive en otro lugar. |
| `--repo RUTA` | Trata esa carpeta como el repo de código desde el que se invoca, en vez del repo de la carpeta actual. |
| `--origen ID` | Qué orígenes atiende o revisa el comando (abajo). Se puede repetir. |
| `--json` | Imprime un solo objeto JSON por la salida estándar, en vez de texto. |

Las opciones globales valen antes o después del subcomando.

**Qué atiende cada sesión.** Con el hogar en contexto, cada comentario tiene un destino (`contrato.md` §5.8) y cada
sesión ve solo lo suyo. Lo que una sesión atiende se deduce de dónde corre el comando:

| El comando corre… | Atiende |
|---|---|
| en modo de respaldo | Todo. Nada cambia. |
| en un repo de código, con el hogar en un repo de contexto separado | Los orígenes que declara el perfil de ese repo (`contrato.md` §9). |
| en un repo con `contexto: .` (contexto y código juntos) | Los orígenes de su perfil, más `contexto` y los comentarios sin origen. |
| en el repo de contexto, sin perfil | `contexto` y los comentarios sin origen. |

`--origen ID` reemplaza esa deducción: `--origen contexto` incluye los comentarios sin origen y `--origen todos`
atiende todo. Vale para `esperar`, `pendientes`, `puesta-al-dia`, `chequeo` y `sincronizar`. Los comandos que nombran
un comentario (`ver`, `responder`, `mover`) no filtran: el comentario ya dice de quién es.

**Salida.** El resultado va por la salida estándar; los avisos y errores, por la de error, en una línea que empieza
con `cb:`. En modo texto, la primera línea es siempre un resumen. Con `--json`, cada comando imprime el objeto que su
sección describe.

**Códigos de salida**, iguales en todos los comandos:

| Código | Significa |
|---|---|
| 0 | Hecho. |
| 1 | El comando funcionó y encontró algo que atender (solo `chequeo`). |
| 2 | Uso inválido: argumento que falta o valor fuera de lista. |
| 3 | Conflicto: el comentario ya lo tomó otro, es de un destino que esta sesión no atiende, o la transición no está permitida para ese rol o desde ese estado. |
| 4 | No existe: no se pudo resolver el hogar (el mensaje nombra la ruta que falta), Creative Board no está activado en el perfil, falta un dato obligatorio del perfil, el perfil declara un origen que `origenes.json` no tiene, o no existe el comentario o la pantalla nombrada en la rama actual del tablero. |
| 5 | Se agotó el tiempo (`esperar --tiempo`, `abrir` si el visor no responde). |
| 70 | Error interno: archivo ilegible, JSON inválido tras reintentar, formato de versión mayor a la conocida. |

**Identidad.** `--por ID` identifica a quien ejecuta. Una sesión elige su identificador al iniciar y lo usa en todos
sus comandos: `orq-<AAAAMMDD>-<4 hex>` si es un orquestador, `ctx-<AAAAMMDD>-<4 hex>` si es una sesión de contexto.
Cada comando con `--por` renueva su señal de vida y anota qué orígenes atiende (`contrato.md` §10).

**Lo que `cb.py` nunca hace:** mover un comentario a `enviado`, `reabierto` o `verificado` (son del builder y solo
existen en el visor); borrar archivos de `pantallas/`, `comentarios/` o `rondas/`; leer o escribir
escribir `posiciones.json` (solo el visor; `chequeo` lo lee para validar su formato); modificar `origenes.json`; ejecutar comandos de git que escriban; escribir en el repo de
contexto fuera de `p60/creative-board/`.

## 2. Comandos

| Comando | Para qué | Lo usa |
|---|---|---|
| `hogar` | Decir dónde vive el tablero, en qué rama y con qué orígenes | cualquiera |
| `abrir` | Levantar el visor o reutilizar el que corre | orquestador, sesión de contexto, builder |
| `cerrar` | Apagar el visor y sus servidores | orquestador, builder |
| `esperar` | Bloquear hasta el próximo envío | orquestador o sesión de contexto, en segundo plano |
| `pendientes` | Listar lo que espera entrega | orquestador, sesión de contexto |
| `ver` | Leer un comentario completo, listo para un encargo | orquestador, sesión de contexto, agentes |
| `tomar` | Tomar uno o más comentarios | orquestador, sesión de contexto |
| `responder` | Dejar una respuesta y, si corresponde, mover el estado | agentes, orquestador |
| `mover` | Mover el estado sin responder, o devolver a la ronda | orquestador |
| `chequeo` | Contrastar el mapa con las rutas reales y validar los archivos | orquestador, agentes |
| `puesta-al-dia` | Los tres pasos de inicio de sesión | orquestador, sesión de contexto |
| `sincronizar` | Anotar en el mapa el commit contra el que quedó al día | quien conduce el tablero |

En esta sección, «orquestador» nombra a la sesión que atiende: un orquestador de Build o una sesión de contexto
(`contrato.md` §5.4).

### `hogar`

```
cb.py hogar
```

Dice dónde vive el tablero y qué ve esta sesión. No escribe nada y funciona aunque Creative Board no esté activado en
el perfil: sirve para diagnosticar.

```
hogar /ruta/a/agenda-contexto/p60/creative-board · en contexto · rama tablero/ana-reserva · 2 archivos sin commitear
pantallas /ruta/a/agenda-contexto/p60/creative-board/pantallas
atiendes web
web · app · /ruta/a/agenda-web · main · listo
panel · app · /ruta/a/agenda-panel · main · listo
contexto · prototipos · /ruta/a/agenda-contexto · tablero/ana-reserva · listo
```

`pantallas` es la carpeta donde quien construye una pantalla escribe su archivo (`contrato.md` §2.4): con el hogar en
contexto, la del hogar; en modo de respaldo, `creative-board/pantallas/` del worktree donde corre el comando. Un
origen que no se pudo resolver aparece como `sin-repo`, con el motivo.

Con `--json`: `{"hogar", "modo": "contexto" | "respaldo", "pantallas", "tablero": {"rama", "commit", "sucio"} | null,
"atiende": […], "origenes": [{"id", "nombre", "tipo", "repo", "perfil", "rama", "estado": "listo" | "sin-repo",
"motivo"}]}`. `tablero` es `null` en modo de respaldo.

Códigos: 0; 4 si no se pudo resolver el hogar, o si la carpeta donde debe estar todavía no existe (el mensaje dice
cuál es, para que el primer uso la cree).

### `abrir`

```
cb.py abrir [--puerto N] [--sin-navegador]
```

Levanta el servidor del visor como proceso aparte, que sigue vivo cuando el comando termina, y vuelve cuando el
visor responde. Si `.local/visor.json` apunta a un visor vivo, lo reutiliza y no levanta otro. Abre el navegador del
sistema salvo con `--sin-navegador`. Puerto por defecto: 4500; si está ocupado por otra cosa, el siguiente libre.

Imprime: `visor http://127.0.0.1:4500/ · nuevo · pid 48190` (o `· reutilizado ·`).
Con `--json`: `{"url", "puerto", "pid", "reutilizado"}`.

Se puede ejecutar desde cualquier repo del producto o desde el repo de contexto: hay un solo visor por hogar.

Códigos: 0; 4 si no está activado, o falta `mapa.json` u `origenes.json` en un hogar en contexto (el primer uso los
crea la skill, no este comando); 5 si el visor no responde en 15 segundos.

### `cerrar`

```
cb.py cerrar
```

Apaga el visor y todos los servidores de desarrollo que levantó. Sin visor corriendo, termina con 0 y lo dice.

### `esperar`

```
cb.py esperar --por ID [--tiempo SEGUNDOS] [--origen ID …]
```

Hecho para correr en segundo plano. Termina apenas hay algo **pendiente de entrega para esta sesión**
(`contrato.md` §5.4 y §5.8): un
comentario `enviado` por el camino `ahora`, una ronda con su archivo escrito, o un comentario `reabierto`, siempre con
`tomado` en `null`. Si ya hay pendientes al arrancar, termina de inmediato: nada se pierde por enviar mientras nadie
esperaba. Detecta un envío nuevo en 2 segundos o menos. No toma nada ni cambia ningún comentario; solo renueva la
señal de vida de la sesión. No necesita que el visor esté abierto. En cada vuelta responde los pings que otra sesión
le haya dejado, renovando su señal de vida, sin dejar de esperar (`contrato.md` §10).

Imprime un resumen y una línea por comentario, primero los de `ahora` y los reabiertos, luego cada ronda:

```
2 envíos: 1 ahora, 1 ronda (R-h4ws-8k1m, 3 comentarios)
CB-k3f9-w7qz · ahora · elemento · reservar@movil · carril BL-014 · «Este botón se pierde contra el fondo. Que use…»
R-h4ws-8k1m
CB-m2xa-91tb · ronda · conexion · reservar--sala-ocupada#elegir-otro-horario · base · «Después de un error no debería…»
CB-p8dn-4c6h · ronda · pantalla · inicio@escritorio · base · «Falta un acceso a mis reservas…»
CB-t5vy-0jr3 · ronda · lienzo · — · base · «El flujo de reserva tiene un paso de más…»
```

Con el hogar en contexto, cada línea lleva el origen después de la pantalla (`… · reservar@movil · web · carril
BL-014 · …`; `contexto` para un prototipo, `producto` para un comentario sin origen), y una ronda trae solo los
comentarios que esta sesión atiende.

Además entrega, como tipos propios y distinguibles de un comentario:

- **Respuestas de la persona** (`contrato.md` §5.4, «Responder»): una por cada comentario `en-trabajo` de esta sesión al
  que la persona contestó desde el visor. Salen **una sola vez** (después de imprimir, `esperar` anota
  `tomado.hilo_visto`) y solo a quien lo tiene tomado; llevan el comentario y su hilo completo, para que se la pases al
  agente que lo atendió:
  ```
  CB-k3f9-w7qz · respuesta de la persona · agente agente-form-reserva · tomado por orq-20261111-a3f2 · «Sí, quita también el otro.»
    comentario: «Este botón se pierde contra el fondo…»
    [2026-11-11T14:09:51Z] agente agente-form-reserva: ¿Quieres quitar también el otro?
    [2026-11-11T14:12:03Z] builder Ana: Sí, quita también el otro.
  ```
  Una respuesta a un comentario `resuelto` lo deja `reabierto` y llega como un reabierto más.
- **Aprobaciones de carril** (`contrato.md` §8.1): una línea por solicitud `pedida` de un origen que atiendes:
  `AP-taah-jrs1 · aprobación · carril BL-021 · web · rama feat/… · agrega 1, cambia 2 pantallas · 3 comentarios abiertos`.
  Hay que `tomar-aprobacion` antes de volver a esperar.

Con `--json`: `{"ahora": [resumen…], "rondas": [{"id", "enviada", "comentarios": [resumen…]}], "respuestas": [{…resumen,
"tomado", "respuestas": [entradas nuevas], "hilo": [todo el hilo]}], "aprobaciones": [la solicitud completa]}`, donde cada
resumen es `{"id", "camino", "estado", "ancla_tipo", "pantalla", "tamano", "origen", "carril", "item", "trabajo", "texto"}`.

Códigos: 0 si hay envíos; 5 si pasó `--tiempo` sin ninguno (sin `--tiempo`, espera sin límite); 4 si no está activado.

Dos sesiones que atienden el mismo origen y esperan despiertan con el mismo envío; se lo queda la primera que lo
toma. Dos sesiones que atienden orígenes distintos no se despiertan entre sí. Después de despertar
hay que `tomar` antes de volver a `esperar`, o el comando termina de inmediato con lo mismo.

### `pendientes`

```
cb.py pendientes [--camino ahora|ronda] [--todos] [--origen ID …]
```

Lista lo pendiente de entrega, con el mismo formato que `esperar` (incluidas respuestas de la persona y aprobaciones de
carril, que no se consumen aquí; con `--por`, solo las respuestas de lo que esa sesión tiene tomado), sin bloquear. Con `--todos` agrega dos grupos: los
`en-trabajo` (con quién los tomó y a qué agente fueron) y los que esperan al builder (`resuelto` y `ya-no-aplica` sin
confirmar). Sin pendientes imprime `sin pendientes` y termina con 0. Lista solo lo que esta sesión atiende; con el
hogar en contexto agrega una última línea con lo que espera en otros destinos (`otros destinos: panel 2 · contexto 1`),
para que nadie crea que el tablero está vacío.

### `ver`

```
cb.py ver CB-ID
```

Imprime todo lo que un agente necesita para trabajar el comentario sin abrir otros archivos: texto, autor, camino,
estado, el ancla (selector, texto, HTML del elemento, archivo y línea del código si existen), la pantalla y cómo
llegar a su estado, rama y commit sobre los que se comentó, si había cambios sin commitear, la **ruta absoluta** de
la copia, la marca de vigencia y el hilo. Con el hogar en contexto agrega el origen, la ruta absoluta del repo de ese
origen en esta máquina (donde está el código que hay que tocar) y, si va a contexto, el `trabajo`. Si el comentario
nombra una copia que no está en esta máquina, lo dice en una línea («la copia se hizo en otra máquina») en vez de
dar una ruta que no existe. Con `--json`, el archivo del comentario más `copia_absoluta` (o `null`), `repo_origen` y
la pantalla citada. Código 4 si el comentario no existe en la rama actual del tablero; el mensaje nombra esa rama.

### `tomar`

```
cb.py tomar CB-ID [CB-ID …] --por ID [--agente NOMBRE] [--item BL-NNN] [--trabajo REF] [--retomar]
```

Para cada comentario, con el candado tomado: si está `enviado` o `reabierto` y `tomado` es `null`, escribe `tomado`,
lo pasa a `en-trabajo` y registra el cambio en el `historial`. `--agente` anota a quién se entrega e `--item` el ítem
del backlog asociado; ambos se pueden completar después con otro `tomar` del mismo `--por`, que no cambia el estado.
`--trabajo` es el equivalente de `--item` para un comentario que va a contexto: el trabajo de la especificación al que
se asocia (`contrato.md` §4). `--item` se rechaza con código 2 en un comentario que va a contexto, y `--trabajo` en
uno que va a una app.

Una sesión solo toma comentarios de los orígenes que atiende. Uno de otro destino se rechaza con código 3 y la salida
dice a quién le corresponde (`CB-x2hc-7m4e es de contexto: lo toma una sesión de contexto`).

`--retomar` permite quedarse con un comentario `en-trabajo` que tomó **otro** orquestador. Es para los huérfanos que
señala `puesta-al-dia`; queda registrado en el `historial` con la nota `retomado de <id anterior>`.

Imprime una línea por comentario: `CB-k3f9-w7qz tomado` o `CB-k3f9-w7qz ya lo tomó orq-20261111-b7c1 (hace 4 min)`.

Códigos: 0 si tomó todos; 3 si al menos uno no se pudo tomar, porque lo tomó otro o porque es de otro destino (los
demás quedan tomados y la salida dice cuáles); 4 si alguno no existe.

### `responder`

```
cb.py responder CB-ID "texto" --rol agente|orquestador --por NOMBRE [--estado resuelto|ya-no-aplica] [--commit HASH]
```

Agrega una entrada al `hilo`. Con `--estado`, además mueve el comentario; solo desde `en-trabajo`. El texto es
obligatorio y no puede quedar vacío: `resuelto` exige decir qué se hizo y `ya-no-aplica`, por qué. `--commit` anota
dónde quedó el cambio. Sin `--estado`, sirve para dejar una nota o una pregunta sin mover nada.

Códigos: 0; 3 si `--estado` no se permite desde el estado actual; 4 si el comentario no existe.

La persona responde por el visor, no por este comando (`POST /api/comentarios/<id>/accion`, acción `responder`); su
entrada del hilo lleva `rol: builder`.

### `mover`

```
cb.py mover CB-ID ESTADO --rol orquestador|agente --por NOMBRE [--nota "texto"] [--camino ronda] [--item BL-NNN]
```

Mueve el estado según la tabla de `contrato.md` §5.4 y registra el cambio. Estados que acepta: `resuelto` y
`ya-no-aplica` (equivalen a `responder --estado`, y `--nota` es obligatoria), y `borrador` con `--camino ronda`, que
es la devolución a la ronda: solo con `--rol orquestador`, desde `enviado` o `en-trabajo`, con `--nota` obligatoria;
vacía `tomado` y deja la nota en el hilo. `--item` solo actualiza el ítem asociado y se puede usar sin cambiar de
estado, repitiendo el estado actual.

Códigos: 0; 2 si el estado pedido es `enviado`, `reabierto`, `verificado` o `en-trabajo` (este último es de `tomar`);
3 si la transición no corresponde al estado actual o al rol; 4 si no existe.

### `aprobaciones`, `tomar-aprobacion` y `resolver-aprobacion`

```
cb.py aprobaciones [AP-ID] [--todas] [--por ID]
cb.py tomar-aprobacion AP-ID --por ID
cb.py resolver-aprobacion AP-ID --por ID --estado hecha|rechazada [--nota "texto"] [--commit HASH]
```

La solicitud de aprobar un carril (`contrato.md` §8.1). `aprobaciones` lista las `pedida` y `tomada` de lo que esta
sesión atiende (`--todas` suma las cerradas); con un `AP-ID`, la muestra completa: rama, commit, worktree, pantallas y
comentarios abiertos. `tomar-aprobacion` pasa `pedida` a `tomada`, una sola vez; la misma sesión que repite recibe
`tomada (sin cambios)`. `resolver-aprobacion` cierra una tomada por esa misma sesión: `hecha` cuando la rama quedó
integrada a la principal, `rechazada` con `--nota` obligatoria (la persona la lee en el carril). **El comando no ejecuta
git:** integrar la rama lo hace el orquestador, según el modo de entrega de su perfil, antes de marcarla `hecha`.

Códigos: 0; 2 si falta la nota al rechazar o el identificador es inválido; 3 si ya la tomó otra sesión, no está en el
estado que corresponde, no la tomaste tú, o es de otro destino; 4 si no existe.

### `chequeo`

```
cb.py chequeo [--worktree RUTA] [--sin-rutas] [--origen ID …]
```

Red de seguridad del mapa. Valida todos los archivos del hogar contra el contrato y compara las pantallas con las
rutas reales que entrega el comando «Listar rutas» del perfil de cada origen. `--sin-rutas` salta la comparación de
rutas y deja solo la validación.

- **Modo de respaldo.** Como hasta ahora. Con `--worktree`, revisa las `pantallas/` y las rutas de ese worktree.
- **Hogar en contexto.** La validación de formato cubre todo el hogar. La comparación de rutas se hace para los
  orígenes que la sesión atiende (o los de `--origen`), contra la base de cada uno. Con `--worktree`, que debe ser un
  worktree del repo de uno de esos orígenes, compara las rutas **de ese worktree** con las pantallas del hogar: es lo
  que un agente corre antes de entregar, para comprobar que declaró las pantallas que su rama agrega.

Una línea por hallazgo, `<clase> · <dónde> · <detalle>`:

| Clase | Qué encontró |
|---|---|
| `ruta-sin-pantalla` | Una ruta real que ninguna pantalla vigente tiene como origen. |
| `pantalla-sin-ruta` | Una pantalla vigente de origen `ruta` cuya ruta ya no existe. Candidata a retirarse. Con el hogar en contexto, solo si la ruta no existe en la base **ni en ningún carril** de su origen: una pantalla cuyo código aún no se integra no es un hallazgo. |
| `prototipo-sin-archivo` | Una pantalla de origen `prototipo` cuyo archivo no existe en el checkout de su origen. |
| `origen` | Un origen de `origenes.json` que no se pudo resolver en esta máquina (repo, perfil o sección). Es aviso: no cambia el código de salida, y sus rutas no se comparan. |
| `conexion-rota` | Una conexión hacia una pantalla inexistente o retirada. |
| `formato` | Un archivo que no cumple el contrato: campo obligatorio ausente, valor fuera de lista, `id` distinto del nombre, una pantalla o un comentario que nombra un origen no declarado, un JSON inválido (por ejemplo, con marcas de conflicto de un merge), o un `origenes.json` en un hogar del repo de código. |
| `estado-ilegitimo` | Un `historial` que atribuye `enviado`, `reabierto` o `verificado` a un rol que no es `builder`, o una transición fuera de la tabla. |
| `ronda-incompleta` | Una ronda que nombra un comentario inexistente, o un comentario con `ronda` sin su archivo. |
| `gitignore` | El `.gitignore` del hogar no tiene `.local/` o `copias/`. Es aviso: no cambia el código de salida. `cb.py abrir` lo crea o completa. |
| `copia-ausente` | Un comentario abierto cuya `contexto.copia` apunta a un archivo que no está. Es aviso: no cambia el código de salida. Es lo normal en un comentario que se hizo en otra máquina. |

Con `--json`: `{"hallazgos": [{"clase", "donde", "detalle"}], "rutas": N, "pantallas": N}`. Con el hogar en contexto,
cada hallazgo de rutas lleva además `"origen"`.

Códigos: 0 sin hallazgos (los avisos no cuentan); 1 con hallazgos; 4 si no está activado; 70 si el comando «Listar
rutas» falla (la validación de formato se imprime igual).

### `puesta-al-dia`

```
cb.py puesta-al-dia --por ID [--vida-min 30] [--ping-espera 10] [--origen ID …]
```

Los tres pasos que Creative Board agrega a la reconciliación de inicio de sesión del orquestador. Imprime tres
bloques, siempre en este orden y aunque estén vacíos:

1. **Sin atender.** De lo que esta sesión atiende: los pendientes de entrega, y los `en-trabajo` clasificados en
   `propio` (los tomó este `--por`), `ajeno-vivo` (los tomó otra sesión cuya señal de vida tiene menos de
   `--vida-min` minutos, o que respondió un ping) y `huerfano` (los tomó una sin señal de vida reciente y que no
   respondió). Antes de clasificar como huérfano, el comando **deja un ping** a cada sesión sin señal reciente y
   espera su respuesta hasta `--ping-espera` segundos (`0` no deja pings); el mecanismo está en `contrato.md` §10.
   Los huérfanos y los propios se vuelven a entregar; los ajenos vivos no se tocan. No toma nada: eso lo decide quien
   corre el comando, con `tomar --retomar`. Con el hogar en contexto, el bloque empieza con la rama del tablero y
   termina con lo que espera en otros destinos y si alguien los atiende.
2. **Mapa contra código.** Por cada origen que la sesión atiende (uno solo en modo de respaldo): los commits de su
   rama principal desde el commit de su última sincronización (`mapa.json` → `sincronizado`, o
   `sincronizado_origenes` con el hogar en contexto), y por cada
   pantalla afectada (sus `archivos` cruzan con los archivos cambiados), qué commits la tocaron. Aparte, los archivos
   cambiados que parecen de interfaz y no pertenecen a ninguna pantalla, y las pantallas sin `archivos`, que no se
   pueden evaluar. Si ese origen nunca se sincronizó, lo dice y no compara.
3. **Vigencia.** Recalcula `vigencia` de cada comentario abierto o que espera al builder, con la regla sin navegador
   de `contrato.md` §5.5, **escribe** el resultado en cada comentario y lista los que cambiaron de marca.

Este comando escribe solo `vigencia` y la señal de vida. No actualiza `sincronizado`: eso es `sincronizar`, después
de que el mapa quedó al día.

Con `--json`: `{"sin_atender": {"pendientes": […], "propios": […], "ajenos_vivos": […], "huerfanos": […]},
"mapa": {"desde", "hasta", "commits": N, "pantallas_afectadas": [{"id", "commits": […]}], "archivos_sin_pantalla":
[…], "pantallas_sin_archivos": […]}, "vigencia": [{"id", "antes", "ahora"}]}`. Con el hogar en contexto se agregan
`"tablero": {"rama", "commit", "sucio"}`, `"mapas": {<origen>: {…igual que "mapa"…}}` y `"otros_destinos":
[{"origen", "pendientes", "atendido_por": […]}]`; `"mapa"` se conserva cuando la sesión atiende un solo origen.

Códigos: 0 (haya o no novedades); 4 si no está activado.

### `sincronizar`

```
cb.py sincronizar [--commit HASH] [--origen ID]
```

Anota en `mapa.json` contra qué commit quedó al día el mapa, con la fecha. Se ejecuta después de actualizar las
pantallas que `puesta-al-dia` señaló. Rechaza con código 3 si `chequeo --sin-rutas` encuentra errores de formato.

- **Modo de respaldo:** escribe `sincronizado` con el commit dado (por defecto, `HEAD` de la rama principal). Se
  ejecuta en la rama principal.
- **Hogar en contexto:** escribe `sincronizado_origenes[<origen>]` con el commit dado (por defecto, `HEAD` de la rama
  principal del repo de ese origen; para `contexto`, `HEAD` de la rama del tablero). El origen es el de `--origen`
  o, si la sesión atiende uno solo, ese; si atiende varios y no se dice cuál, código 2. El cambio queda en la rama
  del tablero.

## 3. Servidor del visor

Un proceso de Python que levanta `cb.py abrir`. Escucha solo en `127.0.0.1`. Tiene dos clases de puertos:

| Puerto | Qué sirve |
|---|---|
| **Lienzo** (4500 por defecto) | La página del tablero y la interfaz de datos `/api/`. |
| **Intermediarios** (4510 en adelante, uno por servidor de desarrollo: la base de cada origen y cada carril abierto; y uno por cada origen que tenga prototipos) | La app de un origen, reenviada desde su servidor de desarrollo (4530 en adelante, o el «Puerto» de su perfil) con el script del visor agregado a cada página HTML. Necesitan puerto propio porque la app usa rutas absolutas. |

Los puertos reales quedan en `.local/visor.json` y `.local/carriles.json`; nadie los supone.

**Reglas del intermediario** (decisiones de la prueba técnica):

- Reenvía todo al servidor de desarrollo y agrega la etiqueta del script **al inicio del `<head>`** de cada respuesta HTML (no antes de `</head>`: así corre antes que cualquier otro script de la página y puede impedir que la analítica salga). Sin `<head>`, va tras `<html>` o tras el doctype.
- **La recarga en caliente pasa**: las conexiones WebSocket se reenvían tal cual como un túnel, presentando al
  servidor de desarrollo el `Host` y el `Origin` que espera. No se bloquean ni se desactivan.
- Quita de las respuestas las cabeceras que impiden mostrar la página dentro del lienzo (`X-Frame-Options`,
  `Content-Security-Policy` y afines). Solo en este intermediario local; el producto no se modifica.
- Todo lo propio vive bajo el prefijo `/__cb/`, reservado: la app no debe tener rutas que empiecen así.
- Si el servidor de desarrollo no responde, entrega un 502 con un texto que lo dice; la pantalla lo muestra y se
  recupera sola cuando el servidor vuelve.
- **Analítica bloqueada por defecto**: el script agregado impide que la pantalla envíe datos a los destinos de
  «Analítica a bloquear» del perfil de su origen, y el intermediario no reenvía peticiones hacia ellos.
- Los prototipos (`origen.tipo: prototipo`) se sirven como archivos estáticos desde un intermediario propio por
  origen, con el mismo script agregado. La raíz es la del repo de su origen: para `contexto`, la del repo de
  contexto en la rama del tablero.
- Cada intermediario sirve un solo origen. Una pantalla se carga siempre desde el intermediario de su origen (o del
  carril de su origen); el lienzo nunca mezcla dos apps en un mismo puerto.

**Interfaz de datos** en el puerto del lienzo. Toda escritura exige que la cabecera `Origin` sea la del propio
lienzo; cualquier otra se rechaza con 403. Las respuestas son JSON.

| Método y dirección | Qué hace |
|---|---|
| `GET /api/estado` | Todo lo que el lienzo necesita para dibujar: `mapa`, `pantallas`, `comentarios`, `rondas`, `carriles`, `visita`, `posiciones`, `perfil` (solo los datos de la sección) y `commit` actual. Además: `hogar` (`{modo, ruta}`), `tablero` (`{rama, commit, sucio}`, o `null` en modo de respaldo), `origenes` (lista de `{id, nombre, tipo, estado, motivo, rama, commit, intermediario}`, con `contexto` incluido; en modo de respaldo, solo `app`), `perfiles` (origen → datos de su sección) y `destinos` (lista de `{origen, pendientes, atendido_por}`: cuántos comentarios esperan en cada destino y qué sesiones vivas lo atienden). En modo de respaldo, `perfil` y `commit` son los del único origen. |
| `GET /api/eventos` | Flujo de eventos del servidor (`text/event-stream`). Emite `cambio` con `{tipo: pantalla\|comentario\|ronda\|mapa\|carril\|origen\|posiciones\|tablero, id}` cuando un archivo cambia en disco, lo haya escrito quien lo haya escrito. `tablero` avisa que cambió la rama del repo de contexto: el lienzo recarga todo y lo dice. |
| `POST /api/comentarios` | Crea un comentario. Recibe `texto`, `camino`, `ancla` y `contexto` sin `copia`; genera `id`, fija `origen` y `trabajo` a partir de la pantalla del ancla, completa `commit`, `rama` y `sucio` con los del checkout del origen que mostraba la pantalla, y `tablero_rama`, y responde el comentario creado. |
| `POST /api/comentarios/<id>/copia` | Guarda la copia del comentario. Recibe el HTML y los recursos; los escribe según `contrato.md` §7. |
| `POST /api/comentarios/<id>/accion` | Acciones del builder: `editar` (solo en borrador), `cambiar-camino`, `adelantar`, `descartar`, `verificar`, `reabrir`, `confirmar-no-aplica` y `responder` (agrega al hilo; en `resuelto` o `ya-no-aplica` sin confirmar lo reabre; rechaza `borrador` y los terminales: `contrato.md` §5.4). Aquí viven las transiciones que solo el builder puede hacer. |
| `POST /api/comentarios/<id>/vigencia` | Guarda la marca que el lienzo calculó al cargar la pantalla. |
| `POST /api/rondas` | Envía la ronda con los borradores que el builder confirmó. Responde la ronda creada. |
| `POST /api/visita` | Actualiza `visita.json`: pantallas vistas, posición del lienzo, cierre de la visita. |
| `POST /api/posiciones` | Guarda el orden manual (`contrato.md` §10). Recibe `{"mover": {"<id>@<tamano>": {"x", "y"}}, "quitar": ["<id>@<tamano>"], "quitar_todo": false}`, los tres opcionales; mezcla solo esas claves en `posiciones.json` del hogar (compartido y versionado; claves ordenadas, una entrada por línea) y responde el archivo completo. Es la única escritura de ese archivo; con el archivo ilegible responde 409. |
| `POST /api/aprobaciones` · `POST /api/aprobaciones/<AP-ID>/retirar` | Pide aprobar un carril (`{"origen", "carril"}`; el servidor calcula el resumen y guarda la solicitud) o la retira mientras nadie la tomó. **No ejecuta git.** Responden la solicitud; 404 si el carril no existe, 409 si ya tiene una activa o no está `pedida`. El estado de las solicitudes va en `GET /api/estado` (`aprobaciones`: la última de cada carril, sin las retiradas). |
| `POST /api/carriles/<id>/abrir` · `/cerrar` | Levanta o apaga el servidor de un carril. Con el hogar en contexto, el cuerpo lleva `{"origen": "<id>"}`, porque el `id` de un carril es único solo dentro de su origen; sin cuerpo vale `app`. |
| `POST /api/origenes/<id>/abrir` · `/cerrar` | Levanta o apaga la base de un origen de tipo app (la que no cupo en el tope al abrir, o la que el builder quiere apagar). Abrir una base en `error` apaga primero el servidor anterior. Una app que tarda más que «Espera de arranque» queda en `error` mientras no responde y pasa sola a `vivo` cuando responde. |
| `GET /api/ping` | Responde `{visor, pid, dir}`; `cb.py abrir` lo usa para saber que el visor está listo y es el de este tablero. |
| `GET /api/retiradas` | Las pantallas retiradas con su última copia y sus comentarios (la zona «Retiradas»). |
| `POST /api/vigencia/retiradas` | Revisa los comentarios abiertos de pantallas o conexiones que ya no están y deja `ancla-perdida`. Responde `{cambiados}`. |
| `GET /copias/CB-ID.html` · `/copias/recursos/<hash>.<ext>` | Sirve una copia guardada para abrirla en otra pestaña, con `Content-Security-Policy: sandbox allow-scripts`. Solo esas dos formas de ruta. |

Códigos de respuesta: 200 hecho; 400 petición inválida; 403 origen ajeno; 404 no existe; 409 transición no permitida
o candado ocupado tras reintentar.

## 4. Mensajes entre el lienzo y las pantallas

Cada pantalla es un marco (`iframe`) que carga la app desde su intermediario. El lienzo y el script agregado se
hablan con `postMessage`. El script solo acepta mensajes del origen del lienzo y solo le responde a él.

| Mensaje | Dirección | Contenido | Para qué |
|---|---|---|---|
| `cb:lista` | pantalla → lienzo | `url`, `titulo`, `alto` | La página terminó de cargar. |
| `cb:preparar` | lienzo → pantalla | `pasos` | Aplica los pasos del estado (`contrato.md` §4). Responde `cb:preparada` con `{ok, paso_fallido}`. |
| `cb:rueda` | pantalla → lienzo | `dy`, `x`, `y` | La pinza del trackpad (rueda con Ctrl) ocurrió sobre la pantalla, en el punto `x`, `y` de su ventana. La pantalla la frena, para que el navegador no agrande la página, y el lienzo acerca su vista hacia ese punto. El desplazamiento sin Ctrl no se avisa: es de la pantalla. |
| `cb:pan` | pantalla → lienzo | `dx`, `dy`, `shift` | La rueda sin Ctrl ocurrió sobre una pantalla que no tiene nada que desplazar en esa dirección: la pantalla la frena y el lienzo se mueve. |
| `cb:espacio` | pantalla → lienzo | `abajo` | La barra espaciadora se presionó (`true`) o se soltó (`false`) con el foco dentro de la pantalla (fuera de campos y botones): el lienzo pasa a «mano» mientras dure. |
| `cb:cajas` | lienzo → pantalla | `selectores` | Pide medir los elementos que disparan transiciones (`desde.selector` de las conexiones de esa pantalla). Se manda al cargar, tras `cb:preparada` y cuando cambian los selectores del mapa. |
| `cb:cajas-listas` | pantalla → lienzo | `cajas` | Por cada selector, su caja `{x, y, w, h}` en la ventana de la pantalla, o `null` si no existe o no se ve. La pantalla la reenvía al desplazarse, al cambiar de tamaño y poco después de la petición (por si la página termina de pintarse). Nada se guarda: la posición del elemento se mide en vivo, así que el mapa sigue siendo la única fuente. |
| `cb:modo` | lienzo → pantalla | `comentar` (booleano) | Entra o sale del modo comentar: la app deja de reaccionar a los clics. |
| `cb:elegido` | pantalla → lienzo | `ancla` (elemento, con los campos de `contrato.md` §5.2) o `caja` (región) | El builder señaló algo. |
| `cb:ubicar` | lienzo → pantalla | `anclas` | Pide reubicar anclas guardadas. |
| `cb:ubicado` | pantalla → lienzo | por ancla: `id`, `marca`, `detalle`, `selector`, `caja` | Resultado, para dibujar los pines y guardar la vigencia. |
| `cb:copiar` | lienzo → pantalla | `comentario` | Pide la copia de lo que está a la vista. |
| `cb:copia-lista` | pantalla → lienzo | `comentario`, `ok`, `bytes`, `error`, `datos` (`{html, recursos}`), `fallidos` | La copia está armada: el lienzo la guarda con `POST /api/comentarios/<id>/copia` usando `datos`; `fallidos` lista los recursos que no se pudieron bajar. Si no, `ok: false` y por qué en `error`. |

**Carga de pantallas.** El lienzo carga una pantalla cuando entra en la vista y no la descarga al salir.

## 5. Quién construye qué

Para que los trabajadores no se pisen dentro de `scripts/`, cada pieza tiene archivos propios:

| Pieza | Archivos | Depende de |
|---|---|---|
| Visor y mapa | `scripts/cb.py`: punto de entrada, resolución del hogar y de los orígenes, lectura y validación de archivos, `hogar`, `abrir`, `cerrar`, `chequeo`, `sincronizar`, servidor, intermediario, `GET /api/estado`, `GET /api/eventos`, `POST /api/visita`, `POST /api/posiciones`. `scripts/visor/`: página del lienzo y script agregado (`cb:lista`, `cb:preparar`) | Este contrato |
| Canal | `scripts/cb_canal.py`: `esperar`, `pendientes`, `ver`, `tomar`, `responder`, `mover`, `puesta-al-dia`, el filtro por origen y el ping. En `skills/orquestar-pb/`: cuándo los invoca un orquestador. En `SKILL.md` de esta skill: cuándo los invoca una sesión de contexto | Este contrato; no necesita el visor |
| Comentarios | Sobre lo anterior: escritura de comentarios, rondas y copias y el resto de `/api/`; en `scripts/visor/`: modo comentar, bandeja, retiradas, vigencia (`cb:modo`, `cb:elegido`, `cb:ubicar`, `cb:copiar`) | Visor y mapa |
| Carriles | Sobre lo anterior: derivación de carriles por origen, bases de cada origen y vida de sus servidores; carriles en el lienzo | Visor y mapa |

**Una sola resolución del hogar.** La regla de hogar, la lectura de `origenes.json` y de las secciones del perfil, qué
atiende cada sesión y la generación de identificadores viven en un módulo propio, `scripts/cb_hogar.py`, sin
dependencias, que importan las cuatro piezas. Ninguna resuelve el hogar por su cuenta.

**Cómo se juntan el visor y el canal**, que se construyen en paralelo. `cb_canal.py` trae su propia lectura y
escritura de comentarios (atómica y con candado, `contrato.md` §1), se puede ejecutar solo
(`python3 cb_canal.py esperar --por …`) y expone una función `registrar(subcomandos)` que agrega sus comandos a un
analizador de argumentos. `cb.py` la llama si el archivo existe. Así ninguno de los dos edita el archivo del otro, y
al integrarse hay un solo comando: `cb.py`. El canal se prueba sin visor: basta escribir a mano archivos de
comentario y de ronda que cumplan el contrato.

## 6. Desviaciones de la implementación (versión 0.4)

Lo que el código hace distinto de lo escrito arriba, por decisión de la implementación:

- **`--dir` hacia un hogar bajo `p60/`.** El repo desde el que se invoca es el de la carpeta actual (o `--repo`), no el
  padre de `--dir`: así `--dir` sigue sirviendo para apuntar al hogar y el comando sabe qué origen atiende. Con un hogar
  de respaldo (`creative-board/`), el padre de `--dir` sigue siendo el repo.
- **`ver` y la copia ausente.** `copia_absoluta` es `null` y se dice «la copia se hizo en otra máquina» solo con el hogar
  en contexto; en modo de respaldo se mantiene la ruta de siempre, con el aviso «el archivo no está».
- **Moverse por el lienzo.** Dos dedos en el trackpad, o la rueda, desplazan la vista en cualquier dirección (Mayús + rueda,
  de lado). La pinza y Ctrl/⌘ + rueda acercan hacia el cursor. Arrastrar con clic también mueve la vista. Una pantalla
  encendida recibe el mouse, el teclado y la rueda directamente, sin paso previo para «usarla». Sobre una pantalla en «Vista» la
  rueda desplaza solo la pantalla, también al llegar a su final; sobre una sin nada que desplazar (la de «Página completa», o
  una página que cabe entera) mueve el lienzo (`cb:pan`). Mantener la barra espaciadora y arrastrar mueve el lienzo aunque
  el puntero esté sobre una pantalla (mientras tanto sus marcos no reciben el puntero; `cb:espacio` avisa cuando el foco está
  dentro de ella). La pinza sigue acercando el lienzo (`cb:rueda`). Una pantalla que muestra su copia guardada no es
  interactiva. Las pantallas se mueven arrastrando su cabecera.
- **Scroll en pareja (BL-037).** Al desplazar una pantalla en «Vista», su hermana (misma pantalla, mismo carril, otro tamaño)
  también en «Vista» se desplaza a la parte equivalente, en ambos sentidos. La pantalla informa `cb:scroll-pareja {id, f, p}`:
  el elemento con `id` más específico que cruza su borde superior, la fracción `f` ya recorrida y la proporción `p` del
  desplazamiento total; el lienzo se lo reenvía a la hermana como `cb:scroll-de-pareja` y ella se lleva ese elemento a su
  borde (sin ancla común, por proporción). El scroll provocado se marca y no se reemite; se emite a lo más una vez por cuadro.
  No aplica a «Página completa» ni a pantallas de copia guardada. El botón «Scroll en pareja» de la barra de herramientas lo
  apaga (encendido por defecto); la preferencia queda en `localStorage` del navegador. La lógica pura es `visor/scrollpareja.js`.
- **Barra de herramientas.** Flota abajo y al centro del lienzo, con los modos del tablero y su atajo de una tecla:
  Seleccionar (V), Mover la vista (H), Comentar (C) y Comentar el lienzo (L). El modo activo va relleno y con su nombre
  escrito; al pasar el cursor por un botón se ven su nombre, su tecla y para qué sirve. «Enviar ronda · N» aparece en la
  misma barra cuando hay borradores sin enviar, y «?» abre los gestos y atajos. El zoom flota abajo a la derecha. Otra
  pieza de `scripts/visor/` suma un modo con `CB.registrarHerramienta`.
- **Gesto para mover una pantalla.** Con la herramienta de selección (la de entrada; tecla V) se arrastra la pantalla
  entera: su imagen, su cabecera o su rótulo. Que se puede mover lo dicen el cursor, un asa en la cabecera, el contorno
  al pasar por encima y una pista en la primera visita. Arrastrar el lienzo vacío mueve la vista; con la mano (tecla H,
  o la barra espaciadora o el botón del medio mientras duren) y en modo comentar, arrastrar siempre mueve la vista.
  Solo se mueven las pantallas de la base: las tarjetas de un carril se quedan en la banda de su carril, y al intentar
  arrastrarlas el lienzo lo dice. Al soltar encima de otra pantalla acomodada, queda en el lugar libre más cercano; las
  libres no cuentan: se reubican solas (`contrato.md` §10).
  Con alguna pantalla acomodada, las bandas de flujo se ocultan (cada pantalla lleva su flujo en una insignia y un marco
  de color) y las conexiones se redibujan en ángulo recto evitando las pantallas (`contrato.md` §10).
- **`POST /api/carriles/vista`.** `vistos` admite `base`, `base:<origen>` y `<origen>/<id>` además del `id` del carril.
- **`estado`.** Con el hogar en contexto agrega `sin_ruta`, `solo_en_carril` y `sin_archivo` (listas de `id` de
  pantalla), que dicen dónde se dibuja cada pantalla (`contrato.md` §8).

## Flechas que nacen de su disparador (BL-029)

La flecha de una transición nace del elemento `desde.selector` de su pantalla de origen (un punto en el elemento, que se
resalta con su texto al pasar el mouse por la flecha o su etiqueta), baja hasta el borde de la tarjeta y sigue su ruta.
Es la misma ruta de siempre; solo cambia dónde empieza. Se recalcula al mover pantallas y con el zoom. Casos:

| Caso | Qué se ve |
|---|---|
| `desde` con selector y elemento a la vista | Nace del elemento. Al enfocar la flecha, el elemento se enmarca y muestra `desde.texto`. |
| `desde: null` | Sale del borde, con la etiqueta «automática» (el contrato no distingue una redirección de un tiempo). |
| Selector que no se encuentra, o elemento fuera de la ventana de la tarjeta | Sale del borde, con un signo «!» discreto en la etiqueta que explica que la pantalla pudo cambiar. No rompe nada. |
| Pantalla sin cargar todavía | Sale del borde, sin aviso, hasta que la pantalla conteste. |
