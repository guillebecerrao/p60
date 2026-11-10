# Interfaz entre las piezas de Creative Board

Lee esta referencia al implementar o invocar los comandos de Creative Board. Define cómo se hablan el visor, el canal
del orquestador y los agentes: los comandos de `scripts/cb.py`, las direcciones del servidor del visor y los mensajes
entre el lienzo y las pantallas. Los formatos de los archivos están en `references/contrato.md`.

## Contenido

1. `scripts/cb.py`: reglas generales
2. Comandos
3. Servidor del visor
4. Mensajes entre el lienzo y las pantallas
5. Quién construye qué

## 1. `scripts/cb.py`: reglas generales

Un solo script, Python 3.9 o superior, solo biblioteca estándar. Es la única forma en que el orquestador y los
agentes escriben comentarios y rondas; los archivos de `pantallas/` sí se editan a mano y se validan con `chequeo`.

**Dónde trabaja.** Sin opciones, `cb.py` usa `creative-board/` del **checkout principal** del repo (el primero de
`git worktree list --porcelain`), también cuando se invoca desde un worktree. Así un agente en su rama lee y responde
los comentarios vivos sin que el encargo le pase rutas. El perfil se busca en `backlog/PERFIL.md` de ese mismo
checkout.

| Opción global | Qué hace |
|---|---|
| `--dir RUTA` | Usa esa carpeta `creative-board/` en vez de la del checkout principal. |
| `--perfil RUTA` | Usa ese perfil. Para proyectos cuyo `backlog/` vive en otro repo. |
| `--json` | Imprime un solo objeto JSON por la salida estándar, en vez de texto. |

**Salida.** El resultado va por la salida estándar; los avisos y errores, por la de error, en una línea que empieza
con `cb:`. En modo texto, la primera línea es siempre un resumen. Con `--json`, cada comando imprime el objeto que su
sección describe.

**Códigos de salida**, iguales en todos los comandos:

| Código | Significa |
|---|---|
| 0 | Hecho. |
| 1 | El comando funcionó y encontró algo que atender (solo `chequeo`). |
| 2 | Uso inválido: argumento que falta o valor fuera de lista. |
| 3 | Conflicto: el comentario ya lo tomó otro, o la transición no está permitida para ese rol o desde ese estado. |
| 4 | No existe: Creative Board no está activado en el perfil, falta un dato obligatorio del perfil, o no existe la carpeta, el comentario o la pantalla nombrada. |
| 5 | Se agotó el tiempo (`esperar --tiempo`, `abrir` si el visor no responde). |
| 70 | Error interno: archivo ilegible, JSON inválido tras reintentar, formato de versión mayor a la conocida. |

**Identidad.** `--por ID` identifica a quien ejecuta. Un orquestador elige su identificador al iniciar sesión, con la
forma `orq-<AAAAMMDD>-<4 hex>`, y lo usa en todos sus comandos. Cada comando con `--por` renueva su señal de vida
(`contrato.md` §10).

**Lo que `cb.py` nunca hace:** mover un comentario a `enviado`, `reabierto` o `verificado` (son del builder y solo
existen en el visor); borrar archivos de `pantallas/`, `comentarios/` o `rondas/`; ejecutar comandos de git que
escriban.

## 2. Comandos

| Comando | Para qué | Lo usa |
|---|---|---|
| `abrir` | Levantar el visor o reutilizar el que corre | orquestador, builder |
| `cerrar` | Apagar el visor y sus servidores | orquestador, builder |
| `esperar` | Bloquear hasta el próximo envío | orquestador, en segundo plano |
| `pendientes` | Listar lo que espera entrega | orquestador |
| `ver` | Leer un comentario completo, listo para un encargo | orquestador, agentes |
| `tomar` | Tomar uno o más comentarios | orquestador |
| `responder` | Dejar una respuesta y, si corresponde, mover el estado | agentes, orquestador |
| `mover` | Mover el estado sin responder, o devolver a la ronda | orquestador |
| `chequeo` | Contrastar el mapa con las rutas reales y validar los archivos | orquestador, agentes |
| `puesta-al-dia` | Los tres pasos de inicio de sesión | orquestador |
| `sincronizar` | Anotar en el mapa el commit contra el que quedó al día | orquestador |

### `abrir`

```
cb.py abrir [--puerto N] [--sin-navegador]
```

Levanta el servidor del visor como proceso aparte, que sigue vivo cuando el comando termina, y vuelve cuando el
visor responde. Si `.local/visor.json` apunta a un visor vivo, lo reutiliza y no levanta otro. Abre el navegador del
sistema salvo con `--sin-navegador`. Puerto por defecto: 4500; si está ocupado por otra cosa, el siguiente libre.

Imprime: `visor http://127.0.0.1:4500/ · nuevo · pid 48190` (o `· reutilizado ·`).
Con `--json`: `{"url", "puerto", "pid", "reutilizado"}`.

Códigos: 0; 4 si no está activado o falta `mapa.json` (el primer uso lo crea la skill, no este comando); 5 si el
visor no responde en 15 segundos.

### `cerrar`

```
cb.py cerrar
```

Apaga el visor y todos los servidores de desarrollo que levantó. Sin visor corriendo, termina con 0 y lo dice.

### `esperar`

```
cb.py esperar --por ID [--tiempo SEGUNDOS]
```

Hecho para correr en segundo plano. Termina apenas hay algo **pendiente de entrega** (`contrato.md` §5.4): un
comentario `enviado` por el camino `ahora`, una ronda con su archivo escrito, o un comentario `reabierto`, siempre con
`tomado` en `null`. Si ya hay pendientes al arrancar, termina de inmediato: nada se pierde por enviar mientras nadie
esperaba. Detecta un envío nuevo en 2 segundos o menos. No toma nada ni cambia ningún comentario; solo renueva la
señal de vida del orquestador. No necesita que el visor esté abierto.

Imprime un resumen y una línea por comentario, primero los de `ahora` y los reabiertos, luego cada ronda:

```
2 envíos: 1 ahora, 1 ronda (R-003, 3 comentarios)
CB-0007 · ahora · elemento · reservar@movil · carril BL-014 · «Este botón se pierde contra el fondo. Que use…»
R-003
CB-0009 · ronda · conexion · reservar--sala-ocupada#elegir-otro-horario · base · «Después de un error no debería…»
CB-0010 · ronda · pantalla · inicio@escritorio · base · «Falta un acceso a mis reservas…»
CB-0011 · ronda · lienzo · — · base · «El flujo de reserva tiene un paso de más…»
```

Con `--json`: `{"ahora": [resumen…], "rondas": [{"id", "enviada", "comentarios": [resumen…]}]}`, donde cada resumen
es `{"id", "camino", "estado", "ancla_tipo", "pantalla", "tamano", "carril", "item", "texto"}`.

Códigos: 0 si hay envíos; 5 si pasó `--tiempo` sin ninguno (sin `--tiempo`, espera sin límite); 4 si no está activado.

Dos orquestadores que esperan despiertan con el mismo envío; se lo queda el primero que lo toma. Después de despertar
hay que `tomar` antes de volver a `esperar`, o el comando termina de inmediato con lo mismo.

### `pendientes`

```
cb.py pendientes [--camino ahora|ronda] [--todos]
```

Lista lo pendiente de entrega, con el mismo formato que `esperar`, sin bloquear. Con `--todos` agrega dos grupos: los
`en-trabajo` (con quién los tomó y a qué agente fueron) y los que esperan al builder (`resuelto` y `ya-no-aplica` sin
confirmar). Sin pendientes imprime `sin pendientes` y termina con 0.

### `ver`

```
cb.py ver CB-NNNN
```

Imprime todo lo que un agente necesita para trabajar el comentario sin abrir otros archivos: texto, autor, camino,
estado, el ancla (selector, texto, HTML del elemento, archivo y línea del código si existen), la pantalla y cómo
llegar a su estado, rama y commit sobre los que se comentó, si había cambios sin commitear, la **ruta absoluta** de
la copia, la marca de vigencia y el hilo. Con `--json`, el archivo del comentario más `copia_absoluta` y la pantalla
citada. Código 4 si el comentario no existe.

### `tomar`

```
cb.py tomar CB-NNNN [CB-NNNN …] --por ID [--agente NOMBRE] [--item BL-NNN] [--retomar]
```

Para cada comentario, con el candado tomado: si está `enviado` o `reabierto` y `tomado` es `null`, escribe `tomado`,
lo pasa a `en-trabajo` y registra el cambio en el `historial`. `--agente` anota a quién se entrega e `--item` el ítem
del backlog asociado; ambos se pueden completar después con otro `tomar` del mismo `--por`, que no cambia el estado.

`--retomar` permite quedarse con un comentario `en-trabajo` que tomó **otro** orquestador. Es para los huérfanos que
señala `puesta-al-dia`; queda registrado en el `historial` con la nota `retomado de <id anterior>`.

Imprime una línea por comentario: `CB-0007 tomado` o `CB-0007 ya lo tomó orq-20261111-b7c1 (hace 4 min)`.

Códigos: 0 si tomó todos; 3 si al menos uno no se pudo tomar (los demás quedan tomados y la salida dice cuáles); 4 si
alguno no existe.

### `responder`

```
cb.py responder CB-NNNN "texto" --rol agente|orquestador --por NOMBRE [--estado resuelto|ya-no-aplica] [--commit HASH]
```

Agrega una entrada al `hilo`. Con `--estado`, además mueve el comentario; solo desde `en-trabajo`. El texto es
obligatorio y no puede quedar vacío: `resuelto` exige decir qué se hizo y `ya-no-aplica`, por qué. `--commit` anota
dónde quedó el cambio. Sin `--estado`, sirve para dejar una nota o una pregunta sin mover nada.

Códigos: 0; 3 si `--estado` no se permite desde el estado actual; 4 si el comentario no existe.

### `mover`

```
cb.py mover CB-NNNN ESTADO --rol orquestador|agente --por NOMBRE [--nota "texto"] [--camino ronda] [--item BL-NNN]
```

Mueve el estado según la tabla de `contrato.md` §5.4 y registra el cambio. Estados que acepta: `resuelto` y
`ya-no-aplica` (equivalen a `responder --estado`, y `--nota` es obligatoria), y `borrador` con `--camino ronda`, que
es la devolución a la ronda: solo con `--rol orquestador`, desde `enviado` o `en-trabajo`, con `--nota` obligatoria;
vacía `tomado` y deja la nota en el hilo. `--item` solo actualiza el ítem asociado y se puede usar sin cambiar de
estado, repitiendo el estado actual.

Códigos: 0; 2 si el estado pedido es `enviado`, `reabierto`, `verificado` o `en-trabajo` (este último es de `tomar`);
3 si la transición no corresponde al estado actual o al rol; 4 si no existe.

### `chequeo`

```
cb.py chequeo [--worktree RUTA] [--sin-rutas]
```

Red de seguridad del mapa. Valida todos los archivos contra el contrato y compara las pantallas con las rutas reales
que entrega el comando «Listar rutas» del perfil. Con `--worktree`, revisa las `pantallas/` y las rutas de ese
worktree (para que un agente lo corra antes de entregar). `--sin-rutas` salta la comparación de rutas y deja solo la
validación.

Una línea por hallazgo, `<clase> · <dónde> · <detalle>`:

| Clase | Qué encontró |
|---|---|
| `ruta-sin-pantalla` | Una ruta real que ninguna pantalla vigente tiene como origen. |
| `pantalla-sin-ruta` | Una pantalla vigente de origen `ruta` cuya ruta ya no existe. Candidata a retirarse. |
| `prototipo-sin-archivo` | Una pantalla de origen `prototipo` cuyo archivo no existe. |
| `conexion-rota` | Una conexión hacia una pantalla inexistente o retirada. |
| `formato` | Un archivo que no cumple el contrato: campo obligatorio ausente, valor fuera de lista, `id` distinto del nombre. |
| `estado-ilegitimo` | Un `historial` que atribuye `enviado`, `reabierto` o `verificado` a un rol que no es `builder`, o una transición fuera de la tabla. |
| `ronda-incompleta` | Una ronda que nombra un comentario inexistente, o un comentario con `ronda` sin su archivo. |
| `copia-ausente` | Un comentario abierto cuya `contexto.copia` apunta a un archivo que no está. Es aviso: no cambia el código de salida. |

Con `--json`: `{"hallazgos": [{"clase", "donde", "detalle"}], "rutas": N, "pantallas": N}`.

Códigos: 0 sin hallazgos (los avisos no cuentan); 1 con hallazgos; 4 si no está activado; 70 si el comando «Listar
rutas» falla (la validación de formato se imprime igual).

### `puesta-al-dia`

```
cb.py puesta-al-dia --por ID [--vida-min 30]
```

Los tres pasos que Creative Board agrega a la reconciliación de inicio de sesión del orquestador. Imprime tres
bloques, siempre en este orden y aunque estén vacíos:

1. **Sin atender.** Los pendientes de entrega, y los `en-trabajo` clasificados en: `propio` (los tomó este `--por`),
   `ajeno-vivo` (los tomó otro orquestador cuya señal de vida tiene menos de `--vida-min` minutos) y `huerfano` (los
   tomó uno sin señal de vida reciente). Los huérfanos y los propios se vuelven a entregar; los ajenos vivos no se
   tocan. No toma nada: eso lo decide el orquestador con `tomar --retomar`.
2. **Mapa contra código.** Los commits de la rama principal desde `mapa.json` → `sincronizado.commit`, y por cada
   pantalla afectada (sus `archivos` cruzan con los archivos cambiados), qué commits la tocaron. Aparte, los archivos
   cambiados que parecen de interfaz y no pertenecen a ninguna pantalla, y las pantallas sin `archivos`, que no se
   pueden evaluar. Si `sincronizado` es `null`, lo dice y no compara.
3. **Vigencia.** Recalcula `vigencia` de cada comentario abierto o que espera al builder, con la regla sin navegador
   de `contrato.md` §5.5, **escribe** el resultado en cada comentario y lista los que cambiaron de marca.

Este comando escribe solo `vigencia` y la señal de vida. No actualiza `sincronizado`: eso es `sincronizar`, después
de que el mapa quedó al día.

Con `--json`: `{"sin_atender": {"pendientes": […], "propios": […], "ajenos_vivos": […], "huerfanos": […]},
"mapa": {"desde", "hasta", "commits": N, "pantallas_afectadas": [{"id", "commits": […]}], "archivos_sin_pantalla":
[…], "pantallas_sin_archivos": […]}, "vigencia": [{"id", "antes", "ahora"}]}`.

Códigos: 0 (haya o no novedades); 4 si no está activado.

### `sincronizar`

```
cb.py sincronizar [--commit HASH]
```

Escribe en `mapa.json` → `sincronizado` el commit dado (por defecto, `HEAD` de la rama principal) y la fecha. Se
ejecuta en la rama principal, después de actualizar las pantallas que `puesta-al-dia` señaló. Rechaza con código 3
si `chequeo --sin-rutas` encuentra errores de formato.

## 3. Servidor del visor

Un proceso de Python que levanta `cb.py abrir`. Escucha solo en `127.0.0.1`. Tiene dos clases de puertos:

| Puerto | Qué sirve |
|---|---|
| **Lienzo** (4500 por defecto) | La página del tablero y la interfaz de datos `/api/`. |
| **Intermediarios** (4510 en adelante, uno por servidor de desarrollo: la base y cada carril abierto) | La app del producto, reenviada desde su servidor de desarrollo (4530 en adelante) con el script del visor agregado a cada página HTML. Necesitan puerto propio porque la app usa rutas absolutas. |

Los puertos reales quedan en `.local/visor.json` y `.local/carriles.json`; nadie los supone.

**Reglas del intermediario** (decisiones de la prueba técnica):

- Reenvía todo al servidor de desarrollo y agrega una etiqueta de script antes de `</head>` en cada respuesta HTML.
- **La recarga en caliente pasa**: las conexiones WebSocket se reenvían tal cual como un túnel, presentando al
  servidor de desarrollo el `Host` y el `Origin` que espera. No se bloquean ni se desactivan.
- Quita de las respuestas las cabeceras que impiden mostrar la página dentro del lienzo (`X-Frame-Options`,
  `Content-Security-Policy` y afines). Solo en este intermediario local; el producto no se modifica.
- Todo lo propio vive bajo el prefijo `/__cb/`, reservado: la app no debe tener rutas que empiecen así.
- Si el servidor de desarrollo no responde, entrega un 502 con un texto que lo dice; la pantalla lo muestra y se
  recupera sola cuando el servidor vuelve.
- **Analítica bloqueada por defecto**: el script agregado impide que la pantalla envíe datos a los destinos de
  «Analítica a bloquear» del perfil, y el intermediario no reenvía peticiones hacia ellos.
- Los prototipos (`origen.tipo: prototipo`) se sirven como archivos estáticos desde un intermediario propio, con el
  mismo script agregado.

**Interfaz de datos** en el puerto del lienzo. Toda escritura exige que la cabecera `Origin` sea la del propio
lienzo; cualquier otra se rechaza con 403. Las respuestas son JSON.

| Método y dirección | Qué hace |
|---|---|
| `GET /api/estado` | Todo lo que el lienzo necesita para dibujar: `mapa`, `pantallas`, `comentarios`, `rondas`, `carriles`, `visita`, `perfil` (solo los datos de la sección) y `commit` actual. |
| `GET /api/eventos` | Flujo de eventos del servidor (`text/event-stream`). Emite `cambio` con `{tipo: pantalla\|comentario\|ronda\|mapa\|carril, id}` cuando un archivo cambia en disco, lo haya escrito quien lo haya escrito. |
| `POST /api/comentarios` | Crea un comentario. Recibe `texto`, `camino`, `ancla` y `contexto` sin `copia`; asigna `id`, completa `commit`, `rama` y `sucio`, y responde el comentario creado. |
| `POST /api/comentarios/<id>/copia` | Guarda la copia del comentario. Recibe el HTML y los recursos; los escribe según `contrato.md` §7. |
| `POST /api/comentarios/<id>/accion` | Acciones del builder: `editar` (solo en borrador), `cambiar-camino`, `adelantar`, `descartar`, `verificar`, `reabrir`, `confirmar-no-aplica`. Aquí viven las transiciones que solo el builder puede hacer. |
| `POST /api/comentarios/<id>/vigencia` | Guarda la marca que el lienzo calculó al cargar la pantalla. |
| `POST /api/rondas` | Envía la ronda con los borradores que el builder confirmó. Responde la ronda creada. |
| `POST /api/visita` | Actualiza `visita.json`: pantallas vistas, posición del lienzo, cierre de la visita. |
| `POST /api/carriles/<id>/abrir` · `/cerrar` | Levanta o apaga el servidor de un carril. |

Códigos de respuesta: 200 hecho; 400 petición inválida; 403 origen ajeno; 404 no existe; 409 transición no permitida
o candado ocupado tras reintentar.

## 4. Mensajes entre el lienzo y las pantallas

Cada pantalla es un marco (`iframe`) que carga la app desde su intermediario. El lienzo y el script agregado se
hablan con `postMessage`. El script solo acepta mensajes del origen del lienzo y solo le responde a él.

| Mensaje | Dirección | Contenido | Para qué |
|---|---|---|---|
| `cb:lista` | pantalla → lienzo | `url`, `titulo`, `alto` | La página terminó de cargar. |
| `cb:preparar` | lienzo → pantalla | `pasos` | Aplica los pasos del estado (`contrato.md` §4). Responde `cb:preparada` con `{ok, paso_fallido}`. |
| `cb:modo` | lienzo → pantalla | `comentar` (booleano) | Entra o sale del modo comentar: la app deja de reaccionar a los clics. |
| `cb:elegido` | pantalla → lienzo | `ancla` (elemento, con los campos de `contrato.md` §5.2) o `caja` (región) | El builder señaló algo. |
| `cb:ubicar` | lienzo → pantalla | `anclas` | Pide reubicar anclas guardadas. |
| `cb:ubicado` | pantalla → lienzo | por ancla: `id`, `marca`, `detalle`, `selector`, `caja` | Resultado, para dibujar los pines y guardar la vigencia. |
| `cb:copiar` | lienzo → pantalla | `comentario` | Pide la copia de lo que está a la vista. |
| `cb:copia-lista` | pantalla → lienzo | `ok`, `bytes`, `error` | La copia quedó guardada, o por qué no. |

**Carga de pantallas.** El lienzo carga una pantalla cuando entra en la vista y no la descarga al salir.

## 5. Quién construye qué

Para que los trabajadores no se pisen dentro de `scripts/`, cada pieza tiene archivos propios:

| Pieza | Archivos | Depende de |
|---|---|---|
| Visor y mapa | `scripts/cb.py`: punto de entrada, lectura y validación de archivos, `abrir`, `cerrar`, `chequeo`, `sincronizar`, servidor, intermediario, `GET /api/estado`, `GET /api/eventos`, `POST /api/visita`. `scripts/visor/`: página del lienzo y script agregado (`cb:lista`, `cb:preparar`) | Este contrato |
| Canal del orquestador | `scripts/cb_canal.py`: `esperar`, `pendientes`, `ver`, `tomar`, `responder`, `mover`, `puesta-al-dia`. En `skills/orquestar-pb/`: cuándo invocarlos | Este contrato; no necesita el visor |
| Comentarios | Sobre lo anterior: escritura de comentarios, rondas y copias y el resto de `/api/`; en `scripts/visor/`: modo comentar, bandeja, retiradas, vigencia (`cb:modo`, `cb:elegido`, `cb:ubicar`, `cb:copiar`) | Visor y mapa |
| Carriles | Sobre lo anterior: derivación de carriles y vida de sus servidores; carriles en el lienzo | Visor y mapa |

**Cómo se juntan el visor y el canal**, que se construyen en paralelo. `cb_canal.py` es autosuficiente: trae su
propia lectura y escritura de comentarios (atómica y con candado, `contrato.md` §1), se puede ejecutar solo
(`python3 cb_canal.py esperar --por …`) y expone una función `registrar(subcomandos)` que agrega sus comandos a un
analizador de argumentos. `cb.py` la llama si el archivo existe. Así ninguno de los dos edita el archivo del otro, y
al integrarse hay un solo comando: `cb.py`. El canal se prueba sin visor: basta escribir a mano archivos de
comentario y de ronda que cumplan el contrato.
