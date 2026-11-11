# Contrato de archivos de Creative Board

Lee esta referencia antes de leer o escribir cualquier archivo del tablero. Es la fuente de verdad de los formatos y
de **dónde vive el tablero** (§2): el visor, los comentarios, los carriles y el canal se construyen contra ella sin
coordinarse entre sí. Los comandos que operan sobre estos archivos están en `references/interfaz.md`.

## Contenido

1. Reglas comunes
2. Hogar del tablero: dónde vive, qué se versiona, quién escribe
3. Mapa: `mapa.json`
4. Pantalla: `pantallas/<id>.json`
5. Comentario: `comentarios/CB-ID.json`
6. Ronda: `rondas/R-ID.json`
7. Copia de pantalla: `copias/`
8. Carriles: `.local/carriles.json`
9. Sección «Creative Board» de `backlog/PERFIL.md`
10. Estado local por persona: `.local/` (visita, visor, señal de vida, ping) y el orden de las pantallas, `posiciones.json`, que es del equipo
11. Orígenes: `origenes.json`
12. Ramas del repo de contexto

Los ejemplos usan un producto ficticio, «Agenda Vecinal», donde vecinos reservan salas de una sede comunitaria. Tiene
un repo de contexto (`agenda-contexto`) y dos repos de código: `agenda-web`, el sitio donde los vecinos reservan
(origen `web`), y `agenda-panel`, el panel donde la sede aprueba las solicitudes (origen `panel`).

**Palabras que usa este contrato:**

| Palabra | Significa |
|---|---|
| **Hogar** | La carpeta del tablero. Hay una por producto (§2). |
| **Origen** | De dónde salen pantallas: una app de un repo de código, o los prototipos del repo de contexto (§11). |
| **Hogar en contexto** | El producto tiene repo de contexto y el tablero vive ahí, con uno o más orígenes. |
| **Modo de respaldo** | El producto no tiene repo de contexto: el tablero vive en el repo de código y su único origen es ese repo. |
| **`CB-ID`, `R-ID`** | Un identificador cualquiera de comentario o de ronda (§1). |

## 1. Reglas comunes

- **Formato.** Todos los archivos de datos son JSON en UTF-8, con sangría de 2 espacios, sin escapar los caracteres
  no ASCII (`ensure_ascii=False`) y con salto de línea final. Así los diffs de git quedan legibles. La única excepción
  es la sección del perfil (§9), que es Markdown porque la edita una persona.
- **Nombres de campos.** En español, minúsculas, sin tildes, con guion bajo (`huella_texto`). Los valores enumerados
  van en minúsculas con guion (`en-trabajo`, `ancla-perdida`).
- **`version`.** Cada archivo lleva `"version": 1`. Un cambio incompatible del formato sube el número; quien lee una
  versión mayor que la que conoce se detiene con un error y no escribe. Al **listar** comentarios, rondas o pantallas, un
  archivo ilegible (marcas de conflicto, versión mayor) se salta y se avisa por la salida de errores: no detiene `pendientes`,
  `esperar` ni el visor. Pedido por nombre (`ver CB-ID`), sigue siendo error 70. Todo lo que este contrato agregó para el hogar
  en contexto es aditivo: los archivos escritos antes siguen siendo válidos y la versión no sube.
- **Campos desconocidos.** Quien lee los ignora; quien reescribe un archivo los conserva.
- **Opcionales.** Un campo opcional ausente equivale a `null`. Los obligatorios están siempre, aunque valgan `null`
  cuando la tabla lo permite.
- **Fechas.** ISO 8601 en UTC con segundos y `Z`: `2026-11-10T19:20:05Z`. Python y JavaScript las producen sin
  librerías.
- **Commits.** El hash completo de 40 caracteres, nunca el abreviado. Un commit siempre es del repo de su origen
  (§11): el de una pantalla de `web` es un commit de `agenda-web`.
- **Rutas.** Relativas al hogar cuando apuntan dentro de él (`copias/CB-k3f9-w7qz.html`); relativas a la raíz del repo
  **del origen** cuando apuntan a código o a un prototipo (`src/pages/reservar.astro`). Nunca absolutas dentro de un
  archivo versionado.
- **Identificadores de pantallas, flujos, conexiones y orígenes.** Kebab-case ASCII, `[a-z0-9-]`, hasta 60 caracteres.
  Ítems del backlog: `BL-NNN`, que se leen siempre dentro del backlog del repo de su origen (dos repos pueden tener
  cada uno su `BL-014`).
- **Identificadores de comentarios y rondas: al azar, sin correlativo.** `CB-` o `R-` más ocho caracteres en dos
  grupos de cuatro: `CB-k3f9-w7qz`, `R-h4ws-8k1m`. El alfabeto es base 32 de Crockford en minúsculas
  (`0123456789abcdefghjkmnpqrstvwxyz`: sin `i`, `l`, `o` ni `u`, que se confunden al leerlos). Los genera quien crea
  el archivo, con una fuente de azar del sistema (`secrets` en Python), y crea el archivo con apertura exclusiva; si
  el nombre existe, genera otro. Así dos personas, dos ramas o dos clones nunca producen el mismo identificador por
  haber contado igual, que es lo que pasaba con el correlativo. Expresión: `^CB-[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4}$`
  (y lo mismo con `R-`). **Compatibilidad:** los archivos con el formato anterior (`CB-0007`, `R-003`) siguen siendo
  válidos y se leen igual; ya no se crean. El orden entre comentarios lo da `creado`, no el identificador.
- **Escritura atómica.** Todo archivo se escribe completo en un temporal de la misma carpeta
  (`.<nombre>.tmp-<pid>`) y se renombra sobre el definitivo. Quien lee ignora los temporales y, si encuentra un JSON
  inválido, reintenta una vez antes de reportarlo.
- **Un solo escritor a la vez.** Toda modificación de un comentario o de una ronda se hace con el candado
  `.local/candado` tomado: se crea con apertura exclusiva, se borra al terminar, y uno con más de 10 segundos se
  considera abandonado y se rompe. El navegador nunca escribe archivos: le pide al servidor del visor que lo haga.
- **Nada se borra.** Las pantallas se retiran (§4) y los comentarios se cierran (§5). Ningún comando elimina
  archivos de `pantallas/`, `comentarios/` ni `rondas/`.

## 2. Hogar del tablero: dónde vive, qué se versiona, quién escribe

### 2.1 Regla de hogar

Esta es la única definición de dónde vive el tablero. Los demás documentos la citan; ninguno la repite.

> **El tablero es uno por producto y vive donde vive la especificación del producto.**
>
> - Si el producto **tiene repo de contexto**, el hogar es `p60/creative-board/` de ese repo.
> - Si **no lo tiene** (construcción directa), el hogar es `creative-board/` en la raíz del repo de código, junto a
>   `backlog/`. Es el modo de respaldo.
>
> «Tiene repo de contexto» significa que `contexto:`, en el frontmatter de `backlog/PERFIL.md`, tiene un valor. Es el
> mismo dato, con el mismo significado, que usa `orquestar-pb`: `.` si `p60/` vive en el mismo repo que el código, una
> ruta como `../agenda-contexto` si está separado, vacío si no hay.

**Cómo se resuelve**, en este orden. Lo hace `cb.py` en cada comando; nadie arma la ruta a mano.

1. **`--dir RUTA`.** Si se pasa, esa carpeta es el hogar.
2. **El perfil.** Se busca en `--perfil RUTA` o, sin esa opción, en `backlog/PERFIL.md` del checkout principal del
   repo donde corre el comando (el primero de `git worktree list`; un agente en su worktree llega al mismo perfil).
   Si el perfil existe:
   - `contexto:` **con valor** → se resuelve relativo a la carpeta que contiene `backlog/`. El hogar es
     `<contexto>/p60/creative-board/`. Si `<contexto>/p60/` no existe en esta máquina, el comando termina con
     código 4 y nombra la ruta: **no** recurre al repo de código, porque eso abriría un segundo tablero.
   - `contexto:` **vacío o ausente** → el hogar es `creative-board/` en la raíz del checkout principal del repo de
     código.
3. **Sin perfil.** Si el checkout donde corre el comando (`git rev-parse --show-toplevel`) contiene
   `p60/creative-board/`, ese es el hogar: es el caso de una sesión que trabaja en el repo de contexto, que no tiene
   `backlog/`. Si no, código 4.

Resolver el hogar dice dónde **debe** estar. Si esa carpeta todavía no existe, los comandos terminan con código 4 y
nombran dónde crearla: eso lo hace el primer uso (`references/primer-uso.md`), nunca un comando por su cuenta.

El hogar es **una carpeta de un checkout**. En un hogar en contexto, la rama que ese checkout tiene puesta es la rama
del tablero (§12). Hay un hogar por producto y por máquina; trabajar el tablero en un segundo checkout del repo de
contexto pide `--dir` en cada comando.

**El modo lo dice el contenido.** Un hogar con `origenes.json` (§11) es un hogar en contexto y puede tener varios
orígenes. Un hogar sin ese archivo está en modo de respaldo: su único origen es el repo de código donde vive, con el
identificador `app`. Un hogar bajo `p60/` sin `origenes.json` está incompleto (código 4; lo crea el primer uso). Un
hogar en el repo de código con `origenes.json` es un error de `formato`: un producto sin repo de contexto que necesita
juntar dos repos primero crea su repo de contexto.

| Topología | `contexto:` | Hogar | Orígenes |
|---|---|---|---|
| Contexto y código en repos separados (la de P60 por defecto) | `../agenda-contexto` | `agenda-contexto/p60/creative-board/` | `contexto` más una o más apps, de uno o más repos |
| `p60/` dentro del repo de código | `.` | `p60/creative-board/` del mismo repo | `contexto` más las apps de ese repo, con `repo: "."` |
| Sin repo de contexto | vacío | `creative-board/` junto a `backlog/` | solo `app`, implícito |

### 2.2 La carpeta

```
<hogar>/
├── origenes.json             qué orígenes componen el tablero (§11). Solo en un hogar en contexto
├── mapa.json                 cabecera del mapa: tamaños, flujos, sincronización
├── posiciones.json           dónde está cada pantalla en el lienzo (orden manual, compartido; §10). Lo escribe solo el visor
├── pantallas/<id>.json       una pantalla por archivo, con su origen y sus conexiones salientes
├── comentarios/CB-ID.json    un comentario por archivo
├── rondas/R-ID.json          una ronda enviada por archivo
├── copias/                   copias de pantalla (no se versiona)
│   ├── CB-ID.html
│   └── recursos/<hash>.<ext>
├── .local/                   estado de esta máquina y de esta persona (no se versiona)
└── .gitignore                contiene `.local/` y `copias/`
```

### 2.3 Qué se versiona y quién lo escribe

`.gitignore` del hogar: `cb.py abrir` lo crea o completa con `.local/` y `copias/` si faltan (escribe un archivo dentro del tablero; no corre git), y `cb.py chequeo` avisa (clase `gitignore`) si no los ignora. Una copia es el DOM completo de la app, con los valores de los campos de texto: sin ese archivo, un `git add -A` la subiría.

| Qué | Se versiona | Quién lo escribe |
|---|---|---|
| `origenes.json` | sí | Quien conduce el tablero (ver abajo), a mano o en el primer uso. Ningún comando lo modifica. |
| `mapa.json` | sí | Quien conduce el tablero. Los trabajadores nunca. |
| `posiciones.json` | sí | **Solo** el servidor del visor, cuando alguien mueve una pantalla. Ningún comando lo modifica. |
| `pantallas/` | sí | El agente que crea o cambia una pantalla, y quien conduce el tablero. |
| `comentarios/`, `rondas/` | sí | El servidor del visor (acciones del builder) y `cb.py` (orquestadores, sesión de contexto y agentes). |
| `copias/` | **no** | El servidor del visor. |
| `.local/` | **no** | El servidor del visor y `cb.py`. |

**Quien conduce el tablero.** En modo de respaldo es el orquestador del repo de código, como siempre. En un hogar en
contexto es la persona dueña de esa rama del repo de contexto, o la sesión a la que se lo pide: la sesión de contexto
o, si `contexto:` vale `.`, el orquestador del repo.

**Las copias de pantalla no se versionan, tampoco con el hogar en contexto.** Tres razones: (1) una copia guarda todo
lo que había en pantalla, incluidos datos de una sesión o de una base local, y el repo de contexto lo clona más gente
que el de código; (2) pesan, crecen con cada comentario y nada las borra, en un repo que hoy es solo texto; (3)
dejarlas fuera es reversible y meterlas no. El comentario versionado lleva el texto, el HTML y la caja del elemento, el
archivo y la línea del código y el commit, que alcanzan para reconocer el elemento. El costo: un comentario que cruza
a otra máquina llega sin su copia; `cb.py ver` lo dice («la copia se hizo en otra máquina») y `cb.py chequeo` lo
informa como aviso, no como error.

**Zona libre.** `p60/creative-board/` es una zona libre del repo de contexto (constitución, regla 2): se escribe sin
confirmación por archivo. Es la única carpeta de `p60/` que Creative Board escribe; nunca toca un PRD, el OST ni la
evidencia.

### 2.4 Dónde se escribe cada cosa

| Qué | Hogar en contexto | Modo de respaldo |
|---|---|---|
| Comentarios, rondas, copias, `.local/` | En el hogar. | En el hogar, que es el del checkout principal: un agente en su worktree lee y escribe ahí, no en la copia de su rama. |
| `pantallas/` | **En el hogar**, sea cual sea el repo o la rama de código donde se construye la pantalla. El archivo dice su origen (§4). | En `creative-board/pantallas/` **del worktree** del agente: viaja con la rama de código y llega a la principal al integrarse. |
| `mapa.json` | En el hogar, en la rama del tablero. | En la rama principal del repo de código. |

En un hogar en contexto, una pantalla declarada cuya ruta todavía no existe en la rama principal de su origen no es un
error: el tablero la muestra donde su ruta sí existe (§8, «Dónde se dibuja una pantalla»).

En ambos modos las pantallas van una por archivo, para que dos trabajos que agregan pantallas no choquen.

### 2.5 Quién commitea

El visor nunca ejecuta comandos de git que escriban, y `cb.py` tampoco.

| Hogar | Quién commitea | Cómo |
|---|---|---|
| Modo de respaldo | El orquestador, igual que con `backlog/`. | Como hasta ahora. |
| En contexto, repo separado | La persona dueña de la rama, o la sesión de contexto. El orquestador de un repo de código solo si su perfil lo autoriza («Commits en el context repo», en «Estrategia»). | Solo la carpeta del tablero: `git add p60/creative-board`. Nunca junto con otros cambios del repo de contexto, que pueden ser de otra sesión. |
| En contexto, mismo repo (`contexto: .`) | El orquestador. | Igual: un commit que solo lleva `p60/creative-board/`. |

Se commitea antes de cambiar de rama en el repo de contexto y al cerrar cada vuelta de trabajo (§12).

## 3. Mapa: `mapa.json`

Cabecera del mapa. Las pantallas están en `pantallas/` (§4). Lo escribe solo quien conduce el tablero (§2.3).

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | Versión del formato. Hoy `1`. |
| `producto` | sí | texto | Nombre del producto, para el título del tablero. |
| `sincronizado` | sí | objeto o `null` | **Modo de respaldo:** última vez que el mapa se contrastó con el código, `{commit, fecha}` de la rama principal; `null` hasta el primer uso. **Hogar en contexto:** siempre `null`; ahí se usa `sincronizado_origenes`. |
| `sincronizado.commit` | sí | commit | Commit de la rama principal contra el que se sincronizó. |
| `sincronizado.fecha` | sí | fecha | Cuándo. |
| `sincronizado_origenes` | en un hogar en contexto | objeto | Identificador de origen → `{commit, fecha}`: contra qué commit de la rama principal **de ese origen** quedó al día el mapa. Un origen que nunca se sincronizó no figura. Para `contexto`, el commit es el de la rama del tablero. |
| `tamanos` | sí | objeto | Tamaños disponibles: nombre → `{ancho, alto}` en píxeles CSS. Deben existir `movil` y `escritorio`. |
| `flujos` | sí | lista | Flujos del producto, en el orden en que se dibujan. Puede estar vacía. |
| `flujos[].id` | sí | id | Identificador del flujo. |
| `flujos[].nombre` | sí | texto | Nombre visible. |
| `flujos[].orden` | no | lista de ids | Orden sugerido de las pantallas dentro del flujo. Las que falten van al final, por `id`. |

Un flujo es del producto, no de un repo: su `orden` puede mezclar pantallas de varios orígenes y prototipos (abajo,
la reserva empieza en el sitio y termina en el panel de la sede). Las pantallas sin `flujo`, o cuyo flujo no figura
aquí, se dibujan en un grupo «Sin flujo».

`flujos[].orden` es el orden **compartido** y el que usa el lienzo mientras nadie mueve nada. Lo que cada persona
acomoda a mano se guarda aparte, en `posiciones.json` (§10), y nunca en este archivo.

Mapa de un hogar en contexto:

```json
{
  "version": 1,
  "producto": "Agenda Vecinal",
  "sincronizado": null,
  "sincronizado_origenes": {
    "web": {"commit": "9b1f0c4e7a2d5b8c3e6f1a0d4c7b2e5f8a1d3c6b", "fecha": "2026-11-10T19:20:05Z"},
    "panel": {"commit": "5e2c8a1f4b7d0936c5e2a8f1b4d7093c6e5a2f18", "fecha": "2026-11-10T19:21:40Z"},
    "contexto": {"commit": "7a3d9e0c2b6f4815d7a3c9e0b2f64815a7d3e9c0", "fecha": "2026-11-10T19:22:10Z"}
  },
  "tamanos": {
    "movil": {"ancho": 390, "alto": 844},
    "escritorio": {"ancho": 1440, "alto": 900}
  },
  "flujos": [
    {"id": "reserva", "nombre": "Reservar una sala", "orden": ["inicio", "reservar", "reservar--sala-ocupada", "reserva-confirmada", "panel-solicitudes"]},
    {"id": "reserva-recurrente", "nombre": "Reserva recurrente (en diseño)", "orden": ["proto-reserva-recurrente"]},
    {"id": "mis-reservas", "nombre": "Mis reservas"}
  ]
}
```

Mapa en modo de respaldo (un solo repo, sin `sincronizado_origenes`):

```json
{
  "version": 1,
  "producto": "Agenda Vecinal",
  "sincronizado": {
    "commit": "9b1f0c4e7a2d5b8c3e6f1a0d4c7b2e5f8a1d3c6b",
    "fecha": "2026-11-10T19:20:05Z"
  },
  "tamanos": {
    "movil": {"ancho": 390, "alto": 844},
    "escritorio": {"ancho": 1440, "alto": 900}
  },
  "flujos": [
    {"id": "reserva", "nombre": "Reservar una sala", "orden": ["inicio", "reservar", "reservar--sala-ocupada", "reserva-confirmada"]},
    {"id": "mis-reservas", "nombre": "Mis reservas"}
  ]
}
```

## 4. Pantalla: `pantallas/<id>.json`

Un archivo describe **una ruta o un prototipo de un origen, en un estado**, en uno o más tamaños. Cada combinación con un tamaño es una pantalla
del lienzo y se nombra `<id>@<tamano>` (`reservar--sala-ocupada@movil`). El nombre del archivo es el `id`.

Los casos de borde son archivos distintos con el mismo `origen`: el lienzo los pone uno al lado del otro, con el
estado `normal` primero. Convención de `id`: `<pantalla>` para el estado normal y `<pantalla>--<estado>` para los demás.

El `id` es único en todo el tablero, no por origen. Cuando dos orígenes tienen una pantalla con el mismo nombre
natural, se antepone el origen: `panel-inicio`. Para los prototipos se recomienda el prefijo `proto-`.

**Dónde se escribe el archivo** depende del hogar (§2.4): con el hogar en contexto, en `pantallas/` del hogar; en modo
de respaldo, en `creative-board/pantallas/` del worktree donde se construye. `cb.py hogar` imprime la carpeta exacta.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `id` | sí | id | Igual al nombre del archivo sin `.json`. |
| `nombre` | sí | texto | Nombre visible en el lienzo. |
| `flujo` | no | id | Flujo al que pertenece. |
| `origen` | sí | objeto | De dónde sale la pantalla. |
| `origen.de` | en un hogar en contexto | id de origen | De qué origen viene (§11): una app (`web`) o `contexto`. Si falta: en modo de respaldo vale `app`; en un hogar en contexto vale `contexto` para un `prototipo` y, para una `ruta`, la única app declarada (si hay más de una, es un error de `formato`). |
| `origen.tipo` | sí | `ruta` \| `prototipo` | `ruta`: una ruta de la app corriendo en local. `prototipo`: un archivo HTML. |
| `origen.valor` | sí | texto | Con `ruta`: la ruta, empieza con `/`, sin dominio ni parámetros. Con `prototipo`: ruta del archivo relativa a la raíz del repo de su origen (para `contexto`, la raíz del repo de contexto: `p60/handoff-delivery/…/prototipo/index.html`). |
| `estado` | sí | objeto | Cómo se llega a esta variante. |
| `estado.nombre` | sí | id | `normal` para la pantalla sin preparar; si no, un nombre corto (`vacio`, `sala-ocupada`). |
| `estado.reproducible` | sí | booleano | `false` si no se puede llegar con los pasos admitidos (requiere sesión iniciada, datos reales). El lienzo muestra una tarjeta «no reproducible» con la nota. |
| `estado.pasos` | sí | lista | Pasos para llegar, en orden. Vacía en el estado `normal` y cuando `reproducible` es `false`. |
| `estado.nota` | no | texto | Explicación para personas; obligatoria si `reproducible` es `false`. |
| `tamanos` | sí | lista | Uno o más nombres de `mapa.json` → `tamanos`. |
| `item` | sí | `BL-NNN` o `null` | Ítem del backlog **del repo de su origen** al que pertenece la pantalla hoy (el que la está construyendo o cambiando). `null` si ninguno, y siempre `null` en las pantallas de `contexto`, que no tiene backlog. |
| `trabajo` | no | texto | Solo para pantallas de `contexto`: a qué trabajo de la especificación pertenece el prototipo. `<épica>/<feature>` para una feature de `handoff-delivery/`, o `validate:<oportunidad>/<idea>`. Si falta, se deduce de la carpeta del prototipo; si no se puede deducir, `null`. Es una cita, no una ruta. |
| `archivos` | no | lista de rutas | Archivos que dibujan esta pantalla, relativos a la raíz del repo de su origen; admite `*` y `**`. Sirven para saber qué pantallas afecta un commit o una rama. En un prototipo, el propio archivo HTML y lo que cargue. |
| `conexiones` | sí | lista | Conexiones que **salen** de esta pantalla. Puede estar vacía. |
| `retirada` | sí | objeto o `null` | `null` mientras la pantalla está en el flujo. |

**Pasos admitidos** (`estado.pasos[]`). Se aplican en este orden: primero todos los de `almacenamiento`, luego la
carga con los parámetros de `url`, luego `clic` y `esperar` en el orden escrito.

| `accion` | Campos | Qué hace |
|---|---|---|
| `url` | `consulta` | Agrega parámetros a la ruta: `"?demo=ocupada"`. A lo más uno por pantalla. |
| `almacenamiento` | `donde` (`local` \| `sesion`), `clave`, `valor` | Deja un valor en el almacenamiento del navegador antes de cargar. |
| `clic` | `selector` | Hace clic en el primer elemento que cumple el selector. |
| `esperar` | `selector` o `ms` | Espera a que aparezca un elemento, o un tiempo fijo (máximo 5000 ms). |

Si un paso falla (el selector no existe), la pantalla se muestra igual, con el aviso «no se pudo reproducir el estado:
paso N». Un estado que necesita algo fuera de esta lista se declara con `reproducible: false`.

**Conexiones** (`conexiones[]`).

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `id` | sí | id | Único dentro de la pantalla. Una conexión se cita como `<pantalla>#<id>`. |
| `desde` | sí | objeto o `null` | Elemento que la dispara: `{selector, texto}`. `null` si sale de la pantalla completa (redirección, tiempo). El visor hace nacer la flecha de ese elemento, medido en vivo en la pantalla (no se guarda ninguna posición; `interfaz.md`, «Flechas que nacen de su disparador»). |
| `hacia` | sí | id | Pantalla de destino. Debe existir en `pantallas/`. |
| `tipo` | sí | `navegacion` \| `cambio-estado` \| `error` | Clase de transición. |
| `nota` | no | texto | Condición o aclaración («si la sala ya está tomada»). |

**Retirada** (`retirada`). Cuando un comentario pide eliminar una pantalla y se resuelve, el archivo se queda y este
campo se llena. La pantalla sale del flujo y aparece en la zona «Retiradas» con sus comentarios.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `fecha` | sí | fecha | Cuándo se retiró. |
| `commit` | sí | commit | Commit en que dejó de existir en el código. |
| `motivo` | sí | texto | Por qué. |
| `comentario` | no | `CB-ID` | Comentario que lo pidió. |
| `copia` | no | ruta | Última copia disponible de la pantalla (la de alguno de sus comentarios). `null` si no hay. |

Las conexiones de otras pantallas que apuntan a una retirada no se dibujan y `cb.py chequeo` las señala.

```json
{
  "version": 1,
  "id": "reservar--sala-ocupada",
  "nombre": "Reservar · sala ocupada",
  "flujo": "reserva",
  "origen": {"de": "web", "tipo": "ruta", "valor": "/reservar/"},
  "estado": {
    "nombre": "sala-ocupada",
    "reproducible": true,
    "pasos": [
      {"accion": "almacenamiento", "donde": "local", "clave": "av:demo", "valor": "sala-ocupada"},
      {"accion": "url", "consulta": "?sala=salon-multiuso"},
      {"accion": "clic", "selector": "#form-reserva button[type=submit]"},
      {"accion": "esperar", "selector": "[data-testid=\"aviso-ocupada\"]"}
    ],
    "nota": "El formulario responde que la sala ya está tomada en ese horario."
  },
  "tamanos": ["movil", "escritorio"],
  "item": "BL-014",
  "archivos": ["src/pages/reservar.astro", "src/components/FormReserva.astro"],
  "conexiones": [
    {
      "id": "elegir-otro-horario",
      "desde": {"selector": "[data-testid=\"aviso-ocupada\"] a", "texto": "Elegir otro horario"},
      "hacia": "reservar",
      "tipo": "cambio-estado",
      "nota": null
    }
  ],
  "retirada": null
}
```

Un prototipo del repo de contexto, que vive junto a su PRD:

```json
{
  "version": 1,
  "id": "proto-reserva-recurrente",
  "nombre": "Prototipo · Reserva recurrente",
  "flujo": "reserva-recurrente",
  "origen": {
    "de": "contexto",
    "tipo": "prototipo",
    "valor": "p60/handoff-delivery/epicas/reservas/features/reserva-recurrente/prototipo/index.html"
  },
  "estado": {"nombre": "normal", "reproducible": true, "pasos": []},
  "tamanos": ["movil"],
  "item": null,
  "trabajo": "reservas/reserva-recurrente",
  "archivos": ["p60/handoff-delivery/epicas/reservas/features/reserva-recurrente/prototipo/**"],
  "conexiones": [
    {
      "id": "al-panel",
      "desde": {"selector": "#confirmar", "texto": "Pedir la serie"},
      "hacia": "panel-solicitudes",
      "tipo": "navegacion",
      "nota": "La sede aprueba la serie completa en el panel."
    }
  ],
  "retirada": null
}
```

Una conexión puede unir pantallas de orígenes distintos, como la de arriba: del prototipo a una pantalla del panel.
El lienzo la dibuja igual; no hay navegación real entre ambas.

Ejemplo de una pantalla retirada:

```json
{
  "version": 1,
  "id": "bienvenida-antigua",
  "nombre": "Bienvenida (antigua)",
  "flujo": "reserva",
  "origen": {"de": "web", "tipo": "ruta", "valor": "/bienvenida/"},
  "estado": {"nombre": "normal", "reproducible": true, "pasos": []},
  "tamanos": ["escritorio"],
  "item": null,
  "conexiones": [],
  "retirada": {
    "fecha": "2026-11-12T15:02:40Z",
    "commit": "4d7e2a9c1b5f8e3a6d0c2b7f9e4a1d8c5b3f6e0a",
    "motivo": "Duplicaba el inicio; el builder pidió eliminarla.",
    "comentario": "CB-b7ge-zq2n",
    "copia": "copias/CB-b7ge-zq2n.html"
  }
}
```

## 5. Comentario: `comentarios/CB-ID.json`

Un archivo por comentario. El servidor del visor genera el identificador al azar (§1) y crea el archivo con apertura
exclusiva; si el nombre ya existe, genera otro. No hay numeración: dos ramas o dos clones no pueden producir el mismo
identificador por haber contado igual.

### 5.1 Campos

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `id` | sí | `CB-ID` | Igual al nombre del archivo. |
| `origen` | en un hogar en contexto | id de origen o `null` | A qué origen se refiere el comentario, y por lo tanto a quién le llega (§5.8). Lo fija el servidor del visor al crearlo: el `origen.de` de la pantalla del ancla; en un ancla de `conexion`, el de la pantalla de la que sale; en un ancla de `lienzo`, `null`. No cambia después. Si falta (archivos anteriores o modo de respaldo), se deduce igual, de la pantalla. |
| `texto` | sí | texto | Lo que escribió el builder. No vacío. Solo se edita en `borrador`; después, lo nuevo va al `hilo`. |
| `autor` | sí | texto | Quién lo escribió. Por defecto, la persona «Responsable» del perfil del repo desde el que se abrió el visor. Si el visor se abrió desde el repo de contexto, que no tiene perfil, el nombre configurado en git en ese repo; si tampoco hay, `builder`. |
| `creado`, `actualizado` | sí | fecha | Creación y última escritura. |
| `camino` | sí | `ahora` \| `ronda` | Cómo se entrega (§5.3). |
| `estado` | sí | enumerado | Ver §5.4. |
| `ancla` | sí | objeto | A qué se refiere (§5.2). |
| `contexto` | sí | objeto | Lo que el builder tenía delante al comentar. |
| `contexto.url` | sí | texto o `null` | Ruta con parámetros que estaba cargada. `null` en anclas de conexión y de lienzo. |
| `contexto.rama` | sí | texto | Rama **del repo del origen** que mostraba la pantalla (`main`, o la del carril). Para un prototipo de `contexto` y para un ancla de `lienzo`, la rama del tablero. |
| `contexto.commit` | sí | commit | `HEAD` de esa rama, en ese repo, al comentar. |
| `contexto.sucio` | sí | booleano | `true` si había cambios sin commitear en ese worktree: el commit no describe del todo lo que se vio y la copia manda. |
| `contexto.carril` | sí | `BL-NNN`, texto o `null` | Carril sobre el que se comentó (§8, su `id`, que es único dentro de su origen). `null` si fue sobre la base. |
| `contexto.tablero_rama` | no | texto | Solo en un hogar en contexto: rama del repo de contexto en la que se escribió el comentario (§12). |
| `contexto.vista` | sí | objeto o `null` | `{ancho, alto, scroll_x, scroll_y}` de la pantalla al comentar. `null` en conexión y lienzo. |
| `contexto.copia` | sí | ruta o `null` | Copia de la pantalla (§7). `null` en conexión y lienzo, o si la copia falló. |
| `contexto.copia_error` | no | texto | Por qué no hay copia, cuando debía haberla. |
| `vigencia` | sí | objeto | Resultado de la última revisión contra la versión actual (§5.5). |
| `tomado` | sí | objeto o `null` | Qué sesión lo tomó (§5.6). `null` si nadie. |
| `ronda` | sí | `R-ID` o `null` | Ronda en la que se envió. `null` en el camino `ahora` y mientras es borrador. |
| `item` | sí | `BL-NNN` o `null` | Ítem asociado, del backlog del repo de su origen: el del retrabajo, el ítem corrido de ajustes del día, o la historia que nació del comentario. Siempre `null` en un comentario que va a contexto. |
| `trabajo` | no | texto | Solo en un comentario que va a contexto: el trabajo de la especificación al que se asocia, con la misma forma que el `trabajo` de una pantalla (§4). Lo copia el servidor del visor de la pantalla; quien lo toma puede corregirlo con `tomar --trabajo`. |
| `hilo` | sí | lista | Respuestas, de la más antigua a la más nueva. Puede estar vacía. |
| `hilo[].fecha` | sí | fecha | Cuándo. |
| `hilo[].rol` | sí | `builder` \| `orquestador` \| `agente` | Quién habla. |
| `hilo[].por` | sí | texto | Nombre de la persona, identificador del orquestador, de la sesión de contexto o del agente. |
| `hilo[].texto` | sí | texto | La respuesta. |
| `hilo[].commit` | no | commit | Commit donde quedó el cambio, si lo hay. |
| `historial` | sí | lista | Un registro por cambio de estado: `{estado, fecha, rol, por}` y, si aplica, `nota`. Nunca se reescribe. |

### 5.2 Ancla

`ancla.tipo` decide qué campos lleva.

| `tipo` | Campos obligatorios | Qué señala |
|---|---|---|
| `elemento` | `pantalla`, `tamano`, y los de la tabla siguiente | Un componente de la pantalla. |
| `region` | `pantalla`, `tamano`, `caja`; opcional `cerca` | Un rectángulo dibujado por el builder. `cerca` describe el elemento más pequeño que contiene la región, con los campos de un ancla de elemento. |
| `pantalla` | `pantalla`, `tamano` | La pantalla completa. |
| `conexion` | `pantalla`, `conexion` | Una transición: `pantalla` es la de origen y `conexion` el `id` dentro de ella. |
| `lienzo` | ninguno; opcional `flujo` | El flujo entero o el producto. |

`pantalla` es el `id` del archivo de la pantalla y `tamano` uno de sus tamaños.

Campos del ancla de elemento. Combinan tres formas de volver a encontrarlo, porque ninguna basta sola: el selector
se rompe si se inserta un hermano, y el texto cambia si se corrige una palabra.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `selector` | sí | texto | Selector CSS estructural: sube hasta un `id` único, un `data-testid` único o `body`, con etiqueta y `:nth-of-type`. No usa clases. |
| `etiqueta` | sí | texto | Nombre de la etiqueta en minúsculas (`button`). |
| `texto` | sí | texto | Texto visible normalizado (espacios colapsados), hasta 300 caracteres. Puede ser `""`. |
| `huella_texto` | sí | texto | Huella del texto visible completo normalizado. |
| `huella_html` | sí | texto | Huella del HTML del elemento normalizado. |
| `html` | sí | texto | HTML normalizado, hasta 600 caracteres. Le sirve al agente para reconocer el elemento sin abrir la copia. |
| `caja` | sí | objeto | `{x, y, ancho, alto}` en píxeles CSS **respecto de la página**, no de la ventana: así el pin queda en su lugar aunque el elemento esté bajo el pliegue. |
| `fuente` | sí | objeto o `null` | `{archivo, linea, columna}` del elemento en el código, cuando el framework lo entrega en desarrollo. `archivo` relativo a la raíz del repo. `null` si no. |

**Huellas.** Las calcula solo el script que el visor inyecta en la pantalla, siempre igual: `h = 5381`; por cada
unidad UTF-16 del texto, `h = (h * 33 + código) mod 2^32`; el resultado en base 36. El HTML se normaliza antes:
`outerHTML` sin los atributos que solo existen en desarrollo o que agrega el visor (`data-astro-source-*`, `data-cb-*`)
y con los espacios colapsados. Cambiar el algoritmo o la normalización obliga a subir `version`, porque invalida la
comparación con los comentarios ya guardados.

### 5.3 Camino

| `camino` | Cuándo sale | Valor por defecto del visor |
|---|---|---|
| `ahora` | Al guardarlo: nace en `enviado`. | Anclas de `elemento` y `region`. |
| `ronda` | Nace en `borrador` y sale cuando el builder pulsa «Enviar ronda» (§6). | Anclas de `pantalla`, `conexion` y `lienzo`. |

El builder cambia el camino con un clic mientras el comentario es `borrador`. Adelantar uno de ronda a `ahora` lo
pasa a `enviado` en el acto. El orquestador puede devolver a la ronda uno que llegó por `ahora` y resultó mayor
(§5.4, transición a `borrador`).

### 5.4 Estados y quién mueve cada uno

```
borrador → enviado → en-trabajo → resuelto → verificado
                         ↓            ↓
                    ya-no-aplica → reabierto → en-trabajo
```

| Estado | Significa | Lo mueve |
|---|---|---|
| `borrador` | Guardado, sin enviar. | **builder** al crear por el camino `ronda`. **orquestador** al devolver a la ronda uno `enviado` o `en-trabajo`, con nota obligatoria; pasa a `camino: ronda` y se vacía `tomado`. |
| `enviado` | Salió hacia el orquestador. Vale como palabra de la persona responsable. | **builder**: al guardar por `ahora`, al adelantar un borrador o al enviar la ronda. |
| `en-trabajo` | Un orquestador lo tomó y lo entregó a un agente o lo asoció a un ítem. | **orquestador**, con `cb.py tomar`, desde `enviado` o `reabierto`. |
| `resuelto` | El cambio está hecho y espera la mirada del builder. | **agente** u **orquestador**, desde `en-trabajo`, con una respuesta en el hilo obligatoria. |
| `ya-no-aplica` | El comentario no corresponde a lo que hay. | **agente** u **orquestador**, desde `en-trabajo`, con el motivo en el hilo («ya no aplica porque…»). **builder**, para descartar un `borrador` o para confirmar el de un agente. |
| `reabierto` | El builder no quedó conforme, lo reformuló o contestó a lo que se le preguntó. Vuelve a entregarse. | **builder**, desde `resuelto` o `ya-no-aplica`, con texto en el hilo (al «Reabrir» o al «Responder», que aquí es lo mismo). Vacía `tomado`. |
| `verificado` | El builder comprobó el resultado. Terminal. | **Solo builder**, desde `resuelto`. |

Reglas:

- **«Orquestador» es quien tomó el comentario.** Para un comentario que va a contexto (§5.8) ese papel lo ocupa la
  sesión de contexto, con las mismas transiciones y `--rol orquestador`; su identificador empieza con `ctx-` para
  que se distinga de un orquestador de Build.
- **Solo el builder marca `verificado`, `reabierto` y `enviado`.** Esas transiciones existen únicamente en la
  interfaz del visor; `cb.py` no tiene comando que las haga y `cb.py chequeo` denuncia cualquier registro del
  `historial` que las atribuya a otro rol.
- **Responder (BL-020).** El builder contesta en el hilo, desde el visor, mientras el comentario no esté cerrado: el
  agente suele preguntar («¿quieres quitar también el otro?») y la persona necesita dónde contestar. La respuesta es una
  entrada del `hilo` con `rol: builder` y su efecto sobre el estado es el más simple que respeta las invariantes
  (solo el builder deja `enviado`, `reabierto` y `verificado`):

  | El comentario está… | Al responder el builder |
  |---|---|
  | `borrador` | Se rechaza (409): se edita o se envía. |
  | `enviado` o `reabierto`, sin tomar | Se agrega al hilo, sin cambio de estado. Llega al orquestador junto con el comentario, con su hilo. |
  | `en-trabajo` | Se agrega al hilo, sin cambio de estado. Queda **sin entregar** hasta que `esperar` se la entrega, una sola vez, a quien lo tiene tomado (§5.6, `tomado.hilo_visto`). |
  | `resuelto`, o `ya-no-aplica` sin confirmar | Pasa a `reabierto` con la respuesta como motivo y vacía `tomado`: es la transición `reabierto` de siempre, que ya se entrega al orquestador. |
  | `verificado`, o `ya-no-aplica` confirmado | Se rechaza (409): terminal. Lo nuevo va en un comentario nuevo. |

  Un agente o un orquestador sigue respondiendo con `cb.py responder` sin `--estado`; el hilo muestra a todos en orden,
  cada entrada con su `rol`.
- Toda transición fuera de esta tabla se rechaza. No hay forma de forzarla.
- **Abiertos:** `borrador`, `enviado`, `en-trabajo`, `reabierto`. **Esperan al builder:** `resuelto`, y `ya-no-aplica`
  cuando el último registro del `historial` no es del builder. **Cerrados:** `verificado`, y `ya-no-aplica` cuando el
  último registro del `historial` es del builder.
- **Pendiente de entrega:** `enviado` o `reabierto`, con `tomado` en `null`. Un `enviado` por el camino `ronda` solo
  cuenta cuando existe el archivo de su ronda (§6).
- Un comentario nunca se borra. Descartar un borrador es moverlo a `ya-no-aplica`.

### 5.5 Vigencia

`vigencia` dice si el comentario sigue correspondiendo a lo que hay. Se recalcula solo para comentarios abiertos y
para los que esperan al builder.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `marca` | sí | `vigente` \| `cambio` \| `ancla-perdida` \| `por-revisar` | Ver abajo. |
| `revisado` | sí | fecha | Cuándo se calculó. |
| `commit` | sí | commit | Contra qué commit, del repo del origen del comentario. |
| `detalle` | no | objeto | `{texto, html, movida}`, booleanos: qué cambió, y si el elemento se encontró por contenido en otro lugar. |

| `marca` | Significa | Qué ve el builder |
|---|---|---|
| `vigente` | El ancla sigue igual. Incluye el elemento que se movió sin cambiar (`detalle.movida`); el visor actualiza `selector` y `caja`. | El comentario en su lugar. |
| `cambio` | El ancla existe pero cambió desde el comentario («la pantalla cambió»). | Aviso, con acceso a la copia original. |
| `ancla-perdida` | El elemento, la conexión o la pantalla ya no existe. | El comentario sube al nivel de la pantalla (o a «Retiradas»), con la copia original. |
| `por-revisar` | El código de esa pantalla cambió y nadie la ha mirado en el navegador todavía. | Igual que `vigente`, con un punto de «sin revisar» hasta que el visor la carga. |

Quién calcula qué:

- **El visor**, al cargar una pantalla, compara cada ancla contra el documento vivo y deja `vigente`, `cambio` o
  `ancla-perdida`. Es el único que puede hacerlo con exactitud, porque necesita un navegador.
- **`cb.py puesta-al-dia`**, sin navegador, solo distingue entre `vigente` (ningún archivo de la pantalla ni
  `ancla.fuente.archivo` cambió desde `vigencia.commit`) y `por-revisar` (alguno cambió, o la pantalla no declara
  `archivos`). También deja `ancla-perdida` cuando la pantalla fue retirada o la conexión ya no está en el mapa.
- Las anclas de `lienzo` son siempre `vigente`.

### 5.6 Quién lo tomó

Cada comentario lo toma una sola sesión: un orquestador o, si va a contexto, una sesión de contexto. `tomado` queda
escrito en el archivo para que una segunda sesión lo vea.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `por` | sí | texto | Identificador de quien lo tomó (el `--por` de `cb.py`): `orq-<AAAAMMDD>-<4 hex>` para un orquestador, `ctx-<AAAAMMDD>-<4 hex>` para una sesión de contexto. |
| `fecha` | sí | fecha | Cuándo lo tomó. |
| `agente` | sí | texto o `null` | Agente al que se lo entregó. `null` mientras no lo entrega. |
| `hilo_visto` | no | entero | Cuántas entradas del `hilo` ya vio quien lo tomó. Lo escribe `tomar` (largo del hilo al tomar) y `esperar` (largo que tenía el hilo al leerlo, tras imprimir). Las entradas `builder` del `hilo` desde esa posición, con el comentario `en-trabajo`, son **respuestas sin entregar** (§5.4, «Responder»). Sin el campo (tomado antes de que existiera) no hay respuestas por entregar; el visor lo inicializa en la primera respuesta. |

### 5.7 Ejemplo

```json
{
  "version": 1,
  "id": "CB-k3f9-w7qz",
  "origen": "web",
  "texto": "Este botón se pierde contra el fondo. Que use el color principal y diga «Reservar sala».",
  "autor": "Ana",
  "creado": "2026-11-11T14:03:22Z",
  "actualizado": "2026-11-11T14:09:51Z",
  "camino": "ahora",
  "estado": "resuelto",
  "ancla": {
    "tipo": "elemento",
    "pantalla": "reservar",
    "tamano": "movil",
    "selector": "#form-reserva > div:nth-of-type(3) > button",
    "etiqueta": "button",
    "texto": "Enviar",
    "huella_texto": "1k9x2af",
    "huella_html": "z81mq4",
    "html": "<button type=\"submit\" class=\"btn btn-suave\">Enviar</button>",
    "caja": {"x": 24, "y": 1312, "ancho": 342, "alto": 48},
    "fuente": {"archivo": "src/components/FormReserva.astro", "linea": 41, "columna": 5}
  },
  "contexto": {
    "url": "/reservar/?sala=salon-multiuso",
    "rama": "feat/form-reserva",
    "commit": "c2a94f1e8b3d7065a9c4e2f1b8d3a7065c9e4f21",
    "sucio": true,
    "carril": "BL-014",
    "vista": {"ancho": 390, "alto": 844, "scroll_x": 0, "scroll_y": 760},
    "copia": "copias/CB-k3f9-w7qz.html",
    "tablero_rama": "tablero/ana-reserva"
  },
  "vigencia": {
    "marca": "cambio",
    "revisado": "2026-11-11T14:10:02Z",
    "commit": "e71b0d3a5c9f2486b1d7e0a3c5f9248617bd0e3a",
    "detalle": {"texto": true, "html": true, "movida": false}
  },
  "tomado": {"por": "orq-20261111-a3f2", "fecha": "2026-11-11T14:03:25Z", "agente": "agente-form-reserva"},
  "ronda": null,
  "item": "BL-014",
  "hilo": [
    {
      "fecha": "2026-11-11T14:09:51Z",
      "rol": "agente",
      "por": "agente-form-reserva",
      "texto": "Listo: el botón usa el color principal y dice «Reservar sala».",
      "commit": "e71b0d3a5c9f2486b1d7e0a3c5f9248617bd0e3a"
    }
  ],
  "historial": [
    {"estado": "enviado", "fecha": "2026-11-11T14:03:22Z", "rol": "builder", "por": "Ana"},
    {"estado": "en-trabajo", "fecha": "2026-11-11T14:03:25Z", "rol": "orquestador", "por": "orq-20261111-a3f2"},
    {"estado": "resuelto", "fecha": "2026-11-11T14:09:51Z", "rol": "agente", "por": "agente-form-reserva"}
  ]
}
```

El `BL-014` del ejemplo es un ítem del backlog de `agenda-web`, el repo del origen `web`.

Un borrador por el camino `ronda`, anclado a una conexión:

```json
{
  "version": 1,
  "id": "CB-m2xa-91tb",
  "origen": "web",
  "texto": "Después de un error no debería volver al formulario vacío: que conserve lo que ya escribí.",
  "autor": "Ana",
  "creado": "2026-11-11T14:20:10Z",
  "actualizado": "2026-11-11T14:20:10Z",
  "camino": "ronda",
  "estado": "borrador",
  "ancla": {"tipo": "conexion", "pantalla": "reservar--sala-ocupada", "conexion": "elegir-otro-horario"},
  "contexto": {
    "url": null,
    "rama": "main",
    "commit": "9b1f0c4e7a2d5b8c3e6f1a0d4c7b2e5f8a1d3c6b",
    "sucio": false,
    "carril": null,
    "vista": null,
    "copia": null
  },
  "vigencia": {"marca": "vigente", "revisado": "2026-11-11T14:20:10Z", "commit": "9b1f0c4e7a2d5b8c3e6f1a0d4c7b2e5f8a1d3c6b"},
  "tomado": null,
  "ronda": null,
  "item": null,
  "hilo": [],
  "historial": [
    {"estado": "borrador", "fecha": "2026-11-11T14:20:10Z", "rol": "builder", "por": "Ana"}
  ]
}
```

Un comentario sobre un prototipo, que va a contexto y ya fue tomado por una sesión de contexto:

```json
{
  "version": 1,
  "id": "CB-x2hc-7m4e",
  "origen": "contexto",
  "texto": "La serie debería poder saltarse los feriados. Hoy el prototipo no deja elegirlo.",
  "autor": "Ana",
  "creado": "2026-11-11T16:02:11Z",
  "actualizado": "2026-11-11T16:05:40Z",
  "camino": "ahora",
  "estado": "en-trabajo",
  "ancla": {"tipo": "pantalla", "pantalla": "proto-reserva-recurrente", "tamano": "movil"},
  "contexto": {
    "url": "/p60/handoff-delivery/epicas/reservas/features/reserva-recurrente/prototipo/index.html",
    "rama": "tablero/ana-reserva",
    "commit": "7a3d9e0c2b6f4815d7a3c9e0b2f64815a7d3e9c0",
    "sucio": false,
    "carril": null,
    "vista": {"ancho": 390, "alto": 844, "scroll_x": 0, "scroll_y": 0},
    "copia": "copias/CB-x2hc-7m4e.html",
    "tablero_rama": "tablero/ana-reserva"
  },
  "vigencia": {"marca": "vigente", "revisado": "2026-11-11T16:02:11Z", "commit": "7a3d9e0c2b6f4815d7a3c9e0b2f64815a7d3e9c0"},
  "tomado": {"por": "ctx-20261111-c41e", "fecha": "2026-11-11T16:05:40Z", "agente": null},
  "ronda": null,
  "item": null,
  "trabajo": "reservas/reserva-recurrente",
  "hilo": [],
  "historial": [
    {"estado": "enviado", "fecha": "2026-11-11T16:02:11Z", "rol": "builder", "por": "Ana"},
    {"estado": "en-trabajo", "fecha": "2026-11-11T16:05:40Z", "rol": "orquestador", "por": "ctx-20261111-c41e"}
  ]
}
```

### 5.8 Origen y destino: a quién le llega

El destino de un comentario se deduce de su `origen` y no se guarda aparte. Es la regla de ruteo del tablero:

| El comentario es sobre… | `origen` | Le llega a | Quién lo toma |
|---|---|---|---|
| Una pantalla de una app | el id de esa app (`web`) | El orquestador **del repo de esa app** | Un `orq-…` cuyo perfil declara ese origen (§9) |
| Un prototipo del repo de contexto | `contexto` | Quien itera el prototipo y su PRD en el repo de contexto | Una sesión de contexto, `ctx-…` |
| El lienzo, un flujo o el producto | `null` | Contexto: es una observación sobre la especificación, no sobre un repo | Una sesión de contexto, `ctx-…` |
| Una conexión | el de la pantalla de la que sale | El destino de esa pantalla | — |
| Cualquier cosa, en modo de respaldo | `app` (o ausente) | El orquestador del repo, como hasta ahora | `orq-…` |

Reglas:

- **Cada sesión recibe solo lo suyo.** `esperar`, `pendientes` y `puesta-al-dia` filtran por los orígenes que la
  sesión atiende (`references/interfaz.md` §1, «Qué atiende cada sesión»). Un comentario para otro destino no la
  despierta ni lo puede tomar: `tomar` responde con código 3 y nombra el destino.
- **Con `contexto: .`** (contexto y código en el mismo repo) hay una sola sesión para todo: el orquestador atiende
  sus apps, `contexto` y los comentarios sin origen.
- **Un comentario que va a contexto no tiene ítem de backlog.** Se asocia a un `trabajo` (una feature o una idea en
  validación). Si `trabajo` es `null`, quien lo toma lo completa o lo deja como observación general del producto.
- **Una sesión de contexto no modifica un PRD congelado.** Si el comentario pide cambiar algo que ya está en
  `activas/`, responde en el hilo con lo que implica y lo deja `en-trabajo` hasta que la persona responsable decida
  (constitución, regla 5). El prototipo y los PRD en zona libre sí los itera.
- **Si nadie atiende un destino,** el comentario queda pendiente en sus archivos, como siempre. El tablero muestra
  cuántos pendientes tiene cada destino y si alguna sesión lo está atendiendo (§10, señal de vida).
- **Una ronda puede traer comentarios para varios destinos** (§6): cada sesión recibe la ronda con los suyos.
- **Reasignar.** Si un comentario llegó al destino equivocado (se comentó sobre el prototipo algo que es de la app),
  quien lo tomó lo dice en el hilo y lo devuelve a la ronda; la persona builder lo vuelve a escribir sobre la pantalla
  correcta. `origen` no se edita: es lo que la persona tenía delante.

## 6. Ronda: `rondas/R-ID.json`

Al pulsar «Enviar ronda», el servidor del visor genera el identificador de la ronda al azar (§1), mueve a `enviado`
cada borrador del camino `ronda` que el builder confirmó, les escribe `ronda`, y **al final** crea este archivo. El archivo es la señal de que la ronda está completa:
quien espera envíos no ve una ronda a medio escribir.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `id` | sí | `R-ID` | Igual al nombre del archivo. |
| `enviada` | sí | fecha | Cuándo se envió. |
| `comentarios` | sí | lista de `CB-ID` | Los comentarios de la ronda, en el orden en que se escribieron. Al menos uno. |

```json
{
  "version": 1,
  "id": "R-h4ws-8k1m",
  "enviada": "2026-11-11T15:40:00Z",
  "comentarios": ["CB-m2xa-91tb", "CB-p8dn-4c6h", "CB-t5vy-0jr3"]
}
```

Una ronda es de la persona que la envía, no de un repo: puede traer comentarios de varios orígenes. Cada sesión que
espera recibe la ronda con los comentarios que le tocan (§5.8) y no ve los demás; la ronda está completa para todos
desde que existe su archivo.

Una ronda sin borradores no se crea. Los borradores cuya pantalla cambió (`vigencia.marca` distinta de `vigente`) se
muestran antes de enviar para confirmarlos, editarlos o descartarlos; los que el builder no confirma siguen en
`borrador`.

## 7. Copia de pantalla: `copias/`

Cada comentario anclado a un elemento, una región o una pantalla guarda una copia de lo que el builder tenía delante.
La copia se abre desde el disco, sin el servidor de desarrollo, sin el visor y sin red. Vale igual para una pantalla
de una app que para un prototipo.

`copias/` no se versiona en ningún hogar (§2.3): una copia existe solo en la máquina donde se hizo el comentario.

```
copias/
├── CB-k3f9-w7qz.html
└── recursos/
    ├── 3fa91c07b2e4d865.woff2
    └── a04be7715cd9f320.webp
```

**`copias/<CB-ID>.html`** — un documento HTML completo:

- El DOM tal como estaba al comentar, con el estado que dejó el JavaScript (clases, textos, valores de formularios).
  Se copia lo que estaba a la vista y cargado; **no se recorre la página** para forzar animaciones de entrada.
- Todos los estilos aplicados, en un solo `<style data-cb-estilos>`.
- Ningún `<script>` de la app. El único script es el que devuelve cada desplazamiento a su posición.
- Imágenes, fuentes y demás archivos binarios **no** van incrustados: se referencian con ruta relativa
  `recursos/<hash>.<ext>`.
- Lo que no se puede copiar (contenido incrustado de otro origen, como un mapa) queda como un recuadro gris con el
  texto «contenido incrustado no copiado». Un recurso que no se pudo descargar conserva su dirección original.
- Nunca se copia el valor de un campo de contraseña ni de un campo de archivo.
- Primera etiqueta del `<head>`: los datos de la copia.

```html
<meta name="cb-copia" content='{"version":1,"comentario":"CB-k3f9-w7qz","url":"/reservar/?sala=salon-multiuso","fecha":"2026-11-11T14:03:22Z","commit":"c2a94f1e8b3d7065a9c4e2f1b8d3a7065c9e4f21","vista":{"ancho":390,"alto":844,"scroll_x":0,"scroll_y":760}}'>
```

El contenido del atributo es este JSON:

```json
{
  "version": 1,
  "comentario": "CB-k3f9-w7qz",
  "url": "/reservar/?sala=salon-multiuso",
  "fecha": "2026-11-11T14:03:22Z",
  "commit": "c2a94f1e8b3d7065a9c4e2f1b8d3a7065c9e4f21",
  "vista": {"ancho": 390, "alto": 844, "scroll_x": 0, "scroll_y": 760}
}
```

**`copias/recursos/<hash>.<ext>`** — recursos compartidos entre todas las copias:

- `<hash>` son los primeros 16 caracteres hexadecimales del SHA-256 del contenido del archivo; `<ext>` es la
  extensión original en minúsculas, o `bin` si no tiene.
- Si el archivo ya existe, no se vuelve a escribir. Así la misma foto o la misma fuente se guarda una sola vez aunque
  aparezca en cien comentarios.
- Nunca se borran por separado: no hay recuento de referencias.

Si la copia falla, el comentario se guarda igual, con `contexto.copia` en `null` y el motivo en
`contexto.copia_error`. El comentario sigue llevando el texto, el HTML y la caja del elemento, y el commit.

## 8. Carriles: `.local/carriles.json`

Un **carril** es un worktree en curso de un repo de código, que el tablero puede mostrar junto a la base de ese
origen. Este archivo lo escribe solo el servidor del visor y no se versiona: es estado de esta máquina. Se **deriva**,
no se declara: por cada origen de tipo app hay un carril por cada worktree de `git worktree list` de su repo, distinto
del checkout principal. Si un ítem del backlog de ese repo (el `backlog/` que está junto a su perfil) en `en-curso`,
`en-revision` o `en-validacion` tiene ese worktree o esa rama en su `asignacion`, el carril toma su `BL-NNN`.

En modo de respaldo hay un solo origen, `app`, y todo funciona como hasta ahora. El origen `contexto` no tiene
carriles: su «rama» es la rama del tablero (§12).

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `actualizado` | sí | fecha | Última vez que se derivó. |
| `bases` | sí | objeto | Identificador de origen → `{rama, commit, servidor}`: la rama principal de cada origen, con `servidor` como en la tabla siguiente. En modo de respaldo tiene una sola clave, `app`. Incluye `contexto`, con la rama del tablero. |
| `base` | en modo de respaldo | objeto | Lo mismo que `bases.app`. Se conserva para quien lee el formato anterior; en un hogar en contexto no se escribe. |
| `carriles` | sí | lista | Uno por worktree en curso, de todos los orígenes. Puede estar vacía. |

Cada carril:

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `origen` | sí | id de origen | De qué origen es el worktree. `app` en modo de respaldo. |
| `id` | sí | texto | El `BL-NNN` del ítem; si el worktree no tiene ítem, el nombre de la rama. Único dentro de su origen: un carril se identifica por el par `origen` + `id`. |
| `item` | sí | `BL-NNN` o `null` | Ítem del backlog del repo del origen. |
| `rama` | sí | texto | Rama del worktree. |
| `worktree` | sí | ruta absoluta | Dónde está. Las rutas absolutas del contrato viven solo en `.local/`. |
| `commit` | sí | commit | `HEAD` del worktree al derivar. |
| `pantallas` | sí | objeto | `{agrega, cambia}`: listas de `id` de pantalla. |
| `origen_pantallas` | sí | `mapa` \| `rutas` | Cómo se calcularon (abajo). |
| `servidor` | sí | objeto | Servidor de desarrollo del carril. |
| `servidor.estado` | sí | `apagado` \| `levantando` \| `vivo` \| `en-construccion` \| `error` \| `sin-repo` | `en-construccion`: el carril no puede correr aislado; se muestra sin pantalla viva. `sin-repo`: solo en una base, cuando el repo del origen no está en esta máquina o su perfil no lo activa (§11). |
| `servidor.puerto` | sí | entero o `null` | Puerto del servidor de desarrollo. |
| `servidor.intermediario` | sí | entero o `null` | Puerto del intermediario que sirve ese carril al lienzo. |
| `servidor.pid` | sí | entero o `null` | Proceso del servidor de desarrollo. |
| `servidor.ultimo_uso` | sí | fecha o `null` | Última vez que una pantalla suya estuvo a la vista. |
| `servidor.error` | no | texto | Últimas líneas de la salida, si `estado` es `error`. |

**8.2 Qué comentarios son de un carril.** Una sola fuente: el comentario. `GET /api/estado` agrega a cada carril
`comentarios`: los `id` de los comentarios que le pertenecen. Un comentario pertenece a un carril si (a) su
`contexto.carril` es el `id` del carril, o (b) algún `commit` registrado en su hilo (`responder --commit`) es de la
rama del carril y no de la base (`git rev-list <base>..HEAD` del worktree; el commit puede venir abreviado, desde 7
caracteres). Se deriva siempre de git, sin guardar nada más: cuando la rama se integra, el carril desaparece. La
cabecera del carril los cuenta («N comentarios») y los lista con su estado. En `.local/carriles.json` no van.

**Qué pantallas muestra un carril.** Hay dos formas de calcularlo, según dónde viven los archivos de pantalla (§2.4):

- **`origen_pantallas: mapa`** — solo en modo de respaldo, cuando la rama trae `creative-board/pantallas/`.
  `agrega`: pantallas cuyo archivo existe en el worktree y no en la base. `cambia`: pantallas cuyo archivo difiere del
  de la base, o cuyos `archivos` cruzan con `git diff --name-only <base>...<rama>` más los cambios sin commitear.
- **`origen_pantallas: rutas`** — siempre con el hogar en contexto, y en modo de respaldo cuando la rama no trae la
  carpeta (rama anterior a Creative Board). Se compara lo que el comando «Listar rutas» entrega en el worktree con lo
  que entrega en la base del mismo origen. `agrega`: por cada ruta que está en el worktree y no en la base, la
  pantalla del hogar que la declara (mismo `origen.de` y misma ruta); si ninguna la declara, una pantalla provisoria en
  estado normal y tamaño `escritorio`. `cambia`: las pantallas de ese origen cuyos `archivos` cruzan con
  `git diff --name-only <base>...<rama>` más los cambios sin commitear del worktree.

**Dónde se dibuja una pantalla** (hogar en contexto). El archivo de una pantalla vive en el hogar y no dice en qué
rama de código existe; eso lo responden las rutas reales de cada checkout:

| La ruta de la pantalla… | Se dibuja |
|---|---|
| existe en la base de su origen | En la base, y además en cada carril que la cambia. |
| existe solo en uno o más carriles | Solo en esos carriles, como pantalla que el carril agrega. Es una pantalla declarada cuyo código todavía no se integra. |
| no existe en ningún checkout del origen en esta máquina | Como tarjeta «sin ruta», con el nombre de la pantalla y de su origen. No se oculta. `cb.py chequeo` la informa como `pantalla-sin-ruta`. |
| no se puede saber: «Listar rutas» falla en ese origen | En la base, con un aviso en el origen. |

Un prototipo se dibuja si su archivo existe en el checkout de su origen; si no, como tarjeta «prototipo sin archivo».
El tablero nunca supone que la rama del repo de contexto y la rama de un repo de código se llaman igual ni que se
corresponden: cada pantalla se muestra donde su ruta existe.

**Vida de los servidores.** El servidor de una app se levanta con el comando «Levantar la app» de su perfil (§9),
ejecutado en la carpeta de la app del checkout que corresponde (el principal para la base, el worktree para un carril)
y con `{puerto}` reemplazado por un puerto libre; la base de un origen que declara «Puerto» usa exactamente ese. Se
da por vivo cuando responde a una petición HTTP; si no responde dentro de «Espera de arranque», queda en `error`.

- Al abrir el visor se levantan las bases de los orígenes de tipo app, en el orden de `origenes.json`, hasta llegar al
  tope. Las que no caben quedan `apagado` y se levantan cuando el builder las abre.
- Un carril se levanta cuando el builder lo abre.
- **Tope.** Cuenta cada servidor de desarrollo, bases y carriles de todos los orígenes. En un hogar en contexto es
  `tope_servidores` de `origenes.json` (§11); en modo de respaldo, «Tope de servidores» del perfil. Al llegar al tope
  se apaga el carril de `ultimo_uso` más antiguo que no tenga pantallas a la vista; si todos las tienen, el servidor
  nuevo queda `apagado` con el aviso de tope alcanzado. Las bases son las últimas en apagarse: solo ceden su lugar a
  otra base que el builder abre a mano.
- Los prototipos se sirven como archivos estáticos desde el checkout de su origen. No son un servidor de desarrollo
  y no cuentan para el tope.

**Al integrarse la rama**, el worktree desaparece de `git worktree list` y el carril deja de derivarse. Sus pantallas
ya se dibujan en la base, y los comentarios hechos sobre el carril conservan `contexto.carril` como dato histórico: se
muestran sobre la pantalla de la base.

**Comentarios hechos en un carril.** El pin va solo en la tarjeta de ese carril, donde su ancla es válida. En la tarjeta de la
base de la misma pantalla, y en la «integrada» del carril, el lienzo muestra un **indicador** aparte, «N comentarios en
<carril>», que abre esos comentarios en la bandeja (y desde ahí se va a la tarjeta del carril). Nunca se ubica el ancla
sobre la base: el elemento puede no existir ahí y daría un «ancla perdida» falso. El contador de comentarios de la tarjeta
de la base no suma los del carril. Si la pantalla solo existe en la rama, no hay tarjeta de base y el indicador no aplica.

Carriles de un hogar en contexto:

```json
{
  "version": 1,
  "actualizado": "2026-11-11T14:02:00Z",
  "bases": {
    "web": {
      "rama": "main",
      "commit": "9b1f0c4e7a2d5b8c3e6f1a0d4c7b2e5f8a1d3c6b",
      "servidor": {"estado": "vivo", "puerto": 4530, "intermediario": 4510, "pid": 48211, "ultimo_uso": "2026-11-11T14:01:58Z"}
    },
    "panel": {
      "rama": "main",
      "commit": "5e2c8a1f4b7d0936c5e2a8f1b4d7093c6e5a2f18",
      "servidor": {"estado": "vivo", "puerto": 5180, "intermediario": 4511, "pid": 48260, "ultimo_uso": "2026-11-11T13:59:12Z"}
    },
    "contexto": {
      "rama": "tablero/ana-reserva",
      "commit": "7a3d9e0c2b6f4815d7a3c9e0b2f64815a7d3e9c0",
      "servidor": {"estado": "vivo", "puerto": null, "intermediario": 4512, "pid": null, "ultimo_uso": "2026-11-11T14:00:30Z"}
    }
  },
  "carriles": [
    {
      "origen": "web",
      "id": "BL-014",
      "item": "BL-014",
      "rama": "feat/form-reserva",
      "worktree": "/ruta/a/agenda-web-form-reserva",
      "commit": "c2a94f1e8b3d7065a9c4e2f1b8d3a7065c9e4f21",
      "pantallas": {"agrega": ["reservar--sala-ocupada"], "cambia": ["reservar"]},
      "origen_pantallas": "rutas",
      "servidor": {"estado": "vivo", "puerto": 4531, "intermediario": 4513, "pid": 48377, "ultimo_uso": "2026-11-11T14:01:40Z"}
    },
    {
      "origen": "panel",
      "id": "fix/pie-de-pagina",
      "item": null,
      "rama": "fix/pie-de-pagina",
      "worktree": "/ruta/a/agenda-panel-pie",
      "commit": "0a6d3f9b2c8e5174d0a6c3f9b2e85174a0d6c3f9",
      "pantallas": {"agrega": [], "cambia": ["panel-solicitudes"]},
      "origen_pantallas": "rutas",
      "servidor": {"estado": "apagado", "puerto": null, "intermediario": null, "pid": null, "ultimo_uso": null}
    }
  ]
}
```

Carriles en modo de respaldo (`base` y `bases.app` dicen lo mismo):

```json
{
  "version": 1,
  "actualizado": "2026-11-11T14:02:00Z",
  "base": {
    "rama": "main",
    "commit": "9b1f0c4e7a2d5b8c3e6f1a0d4c7b2e5f8a1d3c6b",
    "servidor": {"estado": "vivo", "puerto": 4530, "intermediario": 4510, "pid": 48211, "ultimo_uso": "2026-11-11T14:01:58Z"}
  },
  "bases": {
    "app": {
      "rama": "main",
      "commit": "9b1f0c4e7a2d5b8c3e6f1a0d4c7b2e5f8a1d3c6b",
      "servidor": {"estado": "vivo", "puerto": 4530, "intermediario": 4510, "pid": 48211, "ultimo_uso": "2026-11-11T14:01:58Z"}
    }
  },
  "carriles": [
    {
      "origen": "app",
      "id": "BL-014",
      "item": "BL-014",
      "rama": "feat/form-reserva",
      "worktree": "/ruta/al/proyecto-form-reserva",
      "commit": "c2a94f1e8b3d7065a9c4e2f1b8d3a7065c9e4f21",
      "pantallas": {"agrega": ["reservar--sala-ocupada"], "cambia": ["reservar"]},
      "origen_pantallas": "mapa",
      "servidor": {"estado": "vivo", "puerto": 4531, "intermediario": 4511, "pid": 48377, "ultimo_uso": "2026-11-11T14:01:40Z"}
    }
  ]
}
```

### 8.1 Aprobar un carril: `.local/aprobaciones/AP-ID.json`

La persona builder ve el cambio de un agente en su carril y quiere quedarse con esa versión: **aprobar** el carril. El
tablero **no ejecuta git**. Aprobar es una **solicitud** que viaja por el mismo canal que los comentarios; la recibe el
orquestador del origen de ese carril (la misma regla de §5.8), integra la rama según el «Modo» de entrega de su perfil y
responde por el canal. **Aprobar integra la rama a la principal, en local. No despliega ni hace push:** producción sigue
siendo una autorización aparte.

Un archivo por solicitud, JSON, escritura atómica, identificador al azar (`AP-` más ocho caracteres, §1) y con el
candado. Vive en `.local/` y no se versiona: habla de una rama de esta máquina y su worktree. Nada se borra.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version`, `id` | sí | | `1` y el nombre del archivo. |
| `estado` | sí | `pedida` \| `tomada` \| `hecha` \| `rechazada` \| `retirada` | Ver abajo. |
| `origen`, `carril` | sí | | A qué carril se refiere (§8: el par). Fija a quién le llega. |
| `item`, `titulo`, `rama`, `base`, `commit`, `worktree`, `sucio` | sí | | Lo que el orquestador necesita para integrar: el ítem, la rama, la rama principal del origen, el `HEAD` del carril al pedir, el worktree (ruta absoluta: vive en `.local/`) y si tenía cambios sin commitear. |
| `resumen` | sí | objeto | `{agrega, cambia, comentarios_abiertos, comentarios}`: lo que la persona vio al confirmar. Lo calcula el servidor del visor, no el navegador. |
| `autor`, `pedida`, `actualizado` | sí | | Quién y cuándo. |
| `tomada` | sí | `{por, fecha}` o `null` | Qué sesión la tomó. |
| `cierre` | sí | `{fecha, por, nota, commit}` o `null` | Cómo terminó: `nota` obligatoria si fue `rechazada`; `commit` opcional, donde quedó integrada. |
| `historial` | sí | lista | `{estado, fecha, por}` y `nota` si aplica. Nunca se reescribe. |

| Transición | La hace | Cómo |
|---|---|---|
| → `pedida` | **builder** | Botón «Aprobar» de la cabecera del carril, tras una confirmación que resume qué pantallas agrega o cambia la rama y cuántos comentarios abiertos tiene. Una sola `pedida` o `tomada` por carril. |
| `pedida` → `tomada` | **orquestador** | `cb.py tomar-aprobacion`. Una sola vez: la segunda sesión recibe código 3. |
| `tomada` → `hecha` | **orquestador** que la tomó | `cb.py resolver-aprobacion --estado hecha` después de integrar la rama. |
| `tomada` → `rechazada` | **orquestador** que la tomó | `--estado rechazada --nota «motivo»`: la persona lo lee en el carril y puede pedirla de nuevo. |
| `pedida` → `retirada` | **builder** | «Retirar», mientras nadie la haya tomado. |

`esperar` y `pendientes` entregan las `pedida` de lo que la sesión atiende, como un tipo propio (`aprobaciones`),
distinguible de un comentario. Mientras está `pedida` o `tomada`, el carril dice «aprobado, esperando al
orquestador» o «aprobado, integrando…». Al integrarse la rama el worktree desaparece y el carril deja de derivarse
(§8, «Al integrarse la rama»): los comentarios abiertos pasan a la base como siempre.

## 9. Sección «Creative Board» de `backlog/PERFIL.md`

Cómo se levanta y se recorre **la app de un repo de código** vive en el perfil de orquestación de ese repo, en una
sección con este título exacto. Es Markdown, en el estilo del resto del perfil, y `cb.py` la lee línea por línea. Cada
sección declara un origen de tipo app. En un hogar en contexto, qué orígenes componen el tablero lo dice
`origenes.json` (§11), que apunta a estos perfiles y no repite sus datos.

Del mismo perfil se lee `contexto:`, en el frontmatter, para resolver el hogar (§2.1): el texto que sigue a
`contexto:` hasta un `#`, sin espacios ni comillas en los bordes.

Perfil de `agenda-web`:

```markdown
---
proyecto: agenda-web
contexto: ../agenda-contexto
revisado: 2026-11-10
---

## Creative Board

- **Activado:** sí
- **Origen:** `web`
- **Levantar la app:** `npm run dev -- --port {puerto} --host 127.0.0.1`
- **Carpeta de la app:** `.`
- **Listar rutas:** `python3 herramientas/rutas.py`
- **Espera de arranque:** 60
- **Analítica a bloquear:** por defecto, `telemetria.agenda-vecinal.example`
```

| Clave | Oblig. | Valor | Significado |
|---|---|---|---|
| `Activado` | sí | `sí` \| `no` | `no` deja anotado que se ofreció y no se quiso: no se vuelve a preguntar. Puede seguirle un motivo entre paréntesis. |
| `Origen` | con el hogar en contexto | id de origen | Con qué identificador figura esta app en `origenes.json`. Con él, el orquestador de este repo sabe qué comentarios son suyos sin comparar rutas. Si falta, vale `app`, que es lo correcto en modo de respaldo. No puede ser `contexto`. |
| `Levantar la app` | si está activado | comando | Levanta el servidor de desarrollo. Debe contener `{puerto}` y escuchar en `127.0.0.1`. Se ejecuta en la carpeta de la app del checkout principal o del worktree del carril. |
| `Carpeta de la app` | no | ruta | Relativa a la raíz del repo. Por defecto `.`. |
| `Listar rutas` | si está activado | comando | Imprime una ruta por línea, empezando con `/`. Las líneas que no empiezan con `/` se ignoran. Una ruta con parámetros se escribe con corchetes (`/salas/[id]/`) y calza con cualquier valor en ese segmento. |
| `Puerto` | no | entero | Puerto fijo para la **base** de este origen: `{puerto}` se reemplaza por él. Sirve cuando otra app la llama por un puerto conocido. Si está ocupado por otra cosa, la base queda en `error` y lo dice. Sin esta clave, el puerto se asigna solo (desde 4530). Los carriles siempre reciben un puerto libre. |
| `Espera de arranque` | no | segundos | Cuánto esperar a que el servidor responda. Por defecto 60. |
| `Tope de servidores` | no | entero ≥ 1 | Solo en modo de respaldo: servidores de desarrollo simultáneos, contando el de la base. Por defecto 3. Con el hogar en contexto se ignora: manda `tope_servidores` de `origenes.json`. |
| `Analítica a bloquear` | no | lista | `por defecto` (la lista de servicios de analítica conocidos que trae el visor), más dominios o patrones propios entre comillas invertidas; o `ninguna` para no bloquear nada. Si falta, vale `por defecto`. Vale para las pantallas de este origen. |

**Cómo se lee.** La sección va desde la línea `## Creative Board` hasta el siguiente encabezado `## `. Cada dato es
una línea `- **Clave:** valor`. Si el valor trae texto entre comillas invertidas, el dato es ese texto (en
«Analítica a bloquear», todos los tramos entre comillas invertidas más las palabras `por defecto` o `ninguna`); si
no, es el texto de la línea hasta un paréntesis de apertura, sin espacios en los bordes. Las claves desconocidas se
ignoran.

**Un repo con más de una app.** Cada app adicional va en una sección propia, titulada `## Creative Board: <id>`, con
las mismas claves salvo `Activado`, `Origen` y `Tope de servidores`: el identificador del origen es el del título y
la activación es la de la sección principal. Ejemplo, en un repo que además sirve una página de estado:

```markdown
## Creative Board: estado

- **Levantar la app:** `npm run dev:estado -- --port {puerto} --host 127.0.0.1`
- **Carpeta de la app:** `apps/estado`
- **Listar rutas:** `python3 herramientas/rutas.py apps/estado`
- **Puerto:** 5190
```

**Tres situaciones** de la sección principal, por repo de código:

| El perfil… | Significa | Qué hace quien lo lee |
|---|---|---|
| no tiene la sección | Nunca se ofreció | El orquestador lo ofrece una vez y escribe la sección con la respuesta. |
| dice `Activado: no` | Se ofreció y no se quiso | Nada. `cb.py` termina con código 4. |
| dice `Activado: sí` | En uso | Se leen los demás datos; si falta uno obligatorio, `cb.py` termina con código 4 y nombra el que falta. |

**Qué significa «activado» en cada hogar:**

- **Modo de respaldo:** lo dice la sección, como hasta ahora.
- **Hogar en contexto:** el tablero existe si existe el hogar con su `origenes.json`; no depende de ningún perfil,
  porque puede haber tablero antes de que exista un repo de código (solo prototipos). Cada app participa si el perfil
  de su repo dice `Activado: sí` y declara su `Origen`. Un comando que corre en un repo de código cuyo perfil dice
  `Activado: no`, o no tiene la sección, termina con código 4 aunque el tablero exista.

La rama principal no se repite aquí: se lee de «Repo y verificación» → «Rama principal» del mismo perfil, y vale
para los orígenes de ese repo.

Sección de un proyecto que lo descartó:

```markdown
## Creative Board

- **Activado:** no (2026-11-10, el producto no tiene interfaz)
```

## 10. Estado local por persona: `.local/`

Nada de esta carpeta se versiona ni se comparte, y no cambia al cambiar de rama. Si se borra, el tablero funciona
igual: se pierde el resumen de novedades y hay que volver a levantar el visor. (El orden de las pantallas, `posiciones.json`, no está aquí: vive en el hogar y es del equipo.)

| Archivo | Qué guarda | Quién lo escribe |
|---|---|---|
| `visita.json` | La última visita del builder y la posición del lienzo. | Servidor del visor. |
| `visor.json` | El visor que está corriendo, para reutilizarlo. | `cb.py abrir`. |
| `carriles.json` | Bases, carriles y sus servidores (§8). | Servidor del visor. |
| `aprobaciones/AP-ID.json` | Solicitudes de aprobar un carril (§8.1). | Servidor del visor (pedir, retirar) y `cb.py` (tomar, resolver). |
| `origenes.json` | Dónde está en esta máquina el repo de cada origen, cuando no está donde dice el hogar (§11). | `cb.py`, solo. |
| `orquestadores/<id>.json` | Señal de vida de cada sesión que atiende comentarios. | `cb.py`, en cada comando con `--por`. |
| `pings/ping-<destino>--<emisor>.json` | Pregunta «¿sigues viva?» de una sesión a otra. | `cb.py puesta-al-dia`; lo borra `cb.py esperar`. |
| `candado` | Candado de escritura (§1). | Quien escribe. |

**`visita.json`** — con esto el visor arma el resumen de novedades al volver: pantallas nuevas (no figuran en
`vistas`), pantallas que cambiaron (sus `archivos` cambiaron entre el commit de la última visita y el actual, en el
repo de su origen) y comentarios que pasaron a `resuelto` o `ya-no-aplica` después de `ultima_visita.fecha`.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `ultima_visita` | sí | objeto o `null` | `{fecha, commit}` de la última vez que el visor estuvo abierto. En modo de respaldo, `commit` es el de la rama principal. |
| `ultima_visita.commits` | en un hogar en contexto | objeto | Identificador de origen → commit de su rama principal en esa visita. Ahí `ultima_visita.commit` es el del origen `contexto`. |
| `vistas` | sí | objeto | Pantalla (`<id>@<tamano>`) → fecha en que el builder la miró por última vez. Una pantalla deja de ser «nueva» cuando entra aquí. |
| `lienzo` | no | objeto | `{x, y, zoom}`: dónde quedó el lienzo. |

```json
{
  "version": 1,
  "ultima_visita": {
    "fecha": "2026-11-11T15:41:10Z",
    "commit": "7a3d9e0c2b6f4815d7a3c9e0b2f64815a7d3e9c0",
    "commits": {
      "web": "9b1f0c4e7a2d5b8c3e6f1a0d4c7b2e5f8a1d3c6b",
      "panel": "5e2c8a1f4b7d0936c5e2a8f1b4d7093c6e5a2f18",
      "contexto": "7a3d9e0c2b6f4815d7a3c9e0b2f64815a7d3e9c0"
    }
  },
  "vistas": {
    "inicio@escritorio": "2026-11-11T13:58:02Z",
    "reservar@movil": "2026-11-11T14:03:00Z"
  },
  "lienzo": {"x": -420, "y": 80, "zoom": 0.6}
}
```

**`posiciones.json`** — el orden manual del lienzo. Alguien arrastra una pantalla y el tablero recuerda dónde la dejó.
Es **compartido por el equipo y versionado**: vive en el hogar, junto a `mapa.json` (no en `.local/`), cambia de rama
con el tablero y se integra por merge como el resto (§12). Se describe aquí por su lugar en el lienzo.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `pantallas` | sí | objeto | Pantalla (`<id>@<tamano>`) → `{x, y}`: esquina superior izquierda de su marco, en coordenadas del lienzo (píxeles CSS con zoom 1), enteros que pueden ser negativos. Puede estar vacío. |

```json
{
  "version": 1,
  "pantallas": {
    "inicio@escritorio": {"x": 0, "y": 0},
    "panel-solicitudes@escritorio": {"x": 2460, "y": 0},
    "proto-reserva-recurrente@movil": {"x": 1560, "y": 1040},
    "reservar--sala-ocupada@movil": {"x": 2010, "y": 0},
    "reservar@movil": {"x": 1560, "y": 0}
  }
}
```

**Forma exacta del archivo.** El visor lo escribe con las claves ordenadas, **una entrada por línea** y sin fechas ni
nada que cambie en cada escritura: así git solo marca conflicto si dos ramas movieron la misma pantalla (o dos
entradas contiguas; en ese caso se conservan ambas líneas). El archivo se crea la primera vez que alguien mueve una
pantalla; para que dos ramas no lo creen a la vez, el primer uso lo deja ya creado, con `pantallas` vacío.

Reglas:

1. **Solo lo escribe el servidor del visor**, cuando alguien mueve una pantalla (`POST /api/posiciones`,
   `references/interfaz.md` §3). Ningún comando de `cb.py` lo escribe y ningún agente lo toca: por eso se puede ordenar
   mientras los agentes trabajan. `cb.py chequeo` solo valida su formato (un conflicto de merge sin resolver es un
   `formato`). Si el archivo no se puede leer, el visor no lo sobrescribe: responde 409 y lo dice.
2. **Pantalla con entrada = acomodada.** Se dibuja en ese lugar. Mover una pantalla acomodada solo cambia su entrada.
3. **Pantalla sin entrada = libre.** El lienzo la ubica solo, y no guarda esa ubicación:
   - Si nadie acomodó nada, vale el orden automático: por flujo, según `flujos[].orden` de `mapa.json`.
   - Si su flujo tiene pantallas acomodadas, aparece **junto a su flujo**: a la derecha de la pantalla que la precede
     en el orden del flujo y a su misma altura; si es la primera del flujo, a la izquierda de la que la sigue. Si ese
     lugar está ocupado por una pantalla acomodada, se corre a la derecha, de a un ancho de pantalla, hasta encontrar
     espacio.
   - Si su flujo no tiene ninguna pantalla acomodada, el flujo entero se dibuja en orden automático, debajo de todo
     lo acomodado.
   - **Una pantalla nueva nunca mueve una acomodada.** Aparece marcada como nueva (por `visita.json`), igual que
     hasta ahora.
   - **Legibilidad con orden manual.** Al soltar una pantalla encima de otra acomodada, el visor la deja en el lugar libre más
     cercano a donde se soltó, pegada a uno de sus lados. El
     rótulo de una tarjeta se acorta si la vecina de la derecha empieza antes. Las bandas de flujo se ocultan y cada
     pantalla muestra su flujo con una insignia y un marco del color del flujo. Las conexiones se dibujan en ángulo recto,
     por el hueco entre dos pantallas o por un carril bajo todas, sin cruzar ninguna pantalla ni su rótulo; si no hay un
     camino así van como curva. Una etiqueta nunca cae dentro de una pantalla.
4. **Volver al orden automático.** El visor ofrece quitar las entradas de un flujo o todas. Es la única forma en que
   una entrada se borra.
5. **Entradas sin pantalla.** Una clave cuya pantalla no existe en la rama actual del tablero, o está retirada, se
   ignora y se conserva: puede ser de otra rama (§12).
6. **Carriles.** La clave nombra la pantalla, no el carril. Las tarjetas de un carril **no se mueven**: se quedan dentro de la
   banda de su carril, que siempre las envuelve y baja lo justo para quedar bajo todo lo de la base. Una pantalla que solo
   existe en un carril se puede acomodar cuando su rama se integra y pasa a la base. Los pines de comentarios siguen a su
   pantalla.
7. **Dos pestañas a la vez.** Cada movimiento envía solo las claves que cambió; el servidor las mezcla en el archivo
   y gana la última escritura de cada clave.

Por qué compartido: el equipo tiene una sola fuente de verdad sobre cómo se ve el tablero, y es lo más simple. El costo
es que cada arrastre cambia un archivo del repo de contexto, que se commitea con el resto del tablero (§2.5); la forma
del archivo (una entrada por línea, claves ordenadas) acota los conflictos. Una disposición propia de cada persona
(«vistas personales») queda fuera de esta versión.

**`visor.json`** — hay un solo visor por hogar. `cb.py abrir` lo lee: si el proceso `pid` vive y `url` responde,
lo reutiliza; si no, lo reemplaza.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `pid` | sí | entero | Proceso del servidor del visor. |
| `puerto` | sí | entero | Puerto del lienzo. |
| `url` | sí | texto | Dirección para abrir en el navegador. |
| `iniciado` | sí | fecha | Cuándo arrancó. |

```json
{
  "version": 1,
  "pid": 48190,
  "puerto": 4500,
  "url": "http://127.0.0.1:4500/",
  "iniciado": "2026-11-11T13:55:40Z"
}
```

**`origenes.json` (el local)** — el `origenes.json` del hogar dice dónde debería estar el repo de cada origen, con una
ruta relativa (§11). Si en esta máquina está en otro lugar, aquí queda la ruta real. Lo escribe `cb.py` solo: cuando
un comando corre desde un repo de código cuyo perfil declara un origen, y ese repo no es el que resulta de la ruta
del hogar, anota aquí dónde está. Se puede editar a mano.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `repos` | sí | objeto | Identificador de origen → ruta absoluta del checkout principal de su repo en esta máquina. Tiene prioridad sobre `repo` del hogar. |

```json
{
  "version": 1,
  "repos": {"panel": "/ruta/a/otro-lugar/agenda-panel"}
}
```

**`orquestadores/<id>.json`** — señal de vida de una sesión que atiende comentarios: un orquestador (`orq-…`) o una
sesión de contexto (`ctx-…`). Sirve para distinguir un comentario que otra sesión viva está trabajando de uno que
quedó huérfano, y para que el tablero diga si alguien atiende cada destino. Un identificador de sesión no lleva dos
guiones seguidos.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `id` | sí | texto | Identificador de la sesión. |
| `latido` | sí | fecha | Último comando de `cb.py` que ejecutó con `--por`. `cb.py esperar` lo renueva cada 60 segundos mientras espera, y cada vez que responde un ping. |
| `atiende` | no | lista | Orígenes que esta sesión atiende (§5.8); `null` dentro de la lista nombra los comentarios sin origen. Si falta, todos: es lo que vale en modo de respaldo. |

```json
{
  "version": 1,
  "id": "orq-20261111-a3f2",
  "latido": "2026-11-11T14:09:51Z",
  "atiende": ["web"]
}
```

**`pings/ping-<destino>--<emisor>.json`** — antes de dar por caída a otra sesión, se le pregunta. Una sesión viva pero
ocupada puede pasar más de 30 minutos sin ejecutar un comando y parecer muerta; el ping lo resuelve en segundos cuando
esa sesión tiene su `esperar` en curso.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `para` | sí | texto | Identificador de la sesión a la que se le pregunta. |
| `de` | sí | texto | Identificador de la sesión que pregunta. |
| `enviado` | sí | fecha | Cuándo se dejó. |

```json
{
  "version": 1,
  "para": "orq-20261111-b7c1",
  "de": "orq-20261111-a3f2",
  "enviado": "2026-11-11T14:31:02Z"
}
```

Cómo funciona:

1. **Quién lo deja.** `cb.py puesta-al-dia --por A`, por cada otra sesión que tiene comentarios `en-trabajo` y cuya
   señal de vida es más vieja que `--vida-min` (30 minutos por defecto). Deja un archivo por destino.
2. **Quién responde.** El `cb.py esperar` en curso del destino revisa esta carpeta en cada vuelta (cada 2 segundos o
   menos). Si hay pings para él, renueva su `latido` y los borra. No deja de esperar ni cambia ningún comentario.
3. **Cuánto se espera.** `puesta-al-dia` relee las señales de vida hasta `--ping-espera` segundos (10 por defecto;
   `0` no deja pings). Si la del destino se renovó, sus comentarios se clasifican como `ajeno-vivo`; si no, como
   `huerfano`. Nunca se retoman solos: lo decide quien corre `puesta-al-dia`, con `tomar --retomar`.
4. **Dos pings al mismo destino** (dos sesiones preguntan a la vez) son dos archivos, porque el nombre lleva al
   emisor; una sola renovación responde a ambos.
5. **Basura.** Un ping con más de 10 minutos se borra: lo limpia cualquier comando que deje o responda pings.
6. **Límite conocido.** Una sesión viva que no tiene un `esperar` en curso no responde y aparece como huérfana. Por
   eso el ping decide la clasificación y nunca la acción.

## 11. Orígenes: `origenes.json`

Solo en un hogar en contexto. Dice **qué orígenes componen el tablero del producto y dónde encontrar cada uno**. No
dice cómo se levanta cada app: eso vive en el perfil del repo de esa app (§9), que es quien lo sabe y lo comprueba.
Cada dato vive en un solo lugar:

| Dato | Dónde vive | Por qué ahí |
|---|---|---|
| Qué apps tiene el producto, en qué repo está cada una y dónde está su perfil | `origenes.json`, en el hogar | Es un dato del producto: lo comparten todas las personas y todos los repos, y se versiona con la especificación. |
| Cómo se levanta cada app, cómo se listan sus rutas, su puerto, su rama principal | Sección «Creative Board» del perfil de su repo | Cambia con el código de ese repo y lo mantiene quien orquesta ahí; `orquestar-pb` ya lo escribe y lo comprueba. Copiarlo al repo de contexto lo dejaría derivar. |
| Qué origen es este repo | Clave `Origen` de esa misma sección | Así una sesión en un repo de código sabe qué comentarios son suyos leyendo solo su perfil, sin comparar rutas de disco. |
| Dónde está cada repo en esta máquina, si no está donde dice el hogar | `.local/origenes.json` (§10) | Es de la máquina, no del producto. |

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `tope_servidores` | no | entero ≥ 1 | Servidores de desarrollo simultáneos en el tablero, contando bases y carriles de todos los orígenes (§8). Por defecto, 2 más la cantidad de apps. |
| `origenes` | sí | lista | Las apps del producto, en el orden en que se levantan y se listan. Puede estar vacía: un tablero solo con prototipos. |
| `origenes[].id` | sí | id de origen | Identificador. Único. No puede ser `contexto`. |
| `origenes[].nombre` | sí | texto | Nombre visible en el lienzo, para rotular las pantallas de este origen. |
| `origenes[].tipo` | sí | `app` | Hoy el único tipo declarable. |
| `origenes[].repo` | sí | ruta | Dónde está el checkout principal del repo de código, relativa a la raíz del repo de contexto (`../agenda-web`). `.` si el código vive en el mismo repo que `p60/`. |
| `origenes[].perfil` | no | ruta | Perfil que declara esta app, relativo a `repo`. Por defecto `backlog/PERFIL.md`. Sirve cuando el backlog de ese repo vive en otro lugar. |

**El origen `contexto` existe siempre y no se declara.** Son los prototipos del repo de contexto: se sirven como
archivos desde la raíz de ese repo, en la rama del tablero. Su nombre visible es «Prototipos».

```json
{
  "version": 1,
  "tope_servidores": 4,
  "origenes": [
    {"id": "web", "nombre": "Sitio de reservas", "tipo": "app", "repo": "../agenda-web"},
    {"id": "panel", "nombre": "Panel de la sede", "tipo": "app", "repo": "../agenda-panel", "perfil": "backlog/PERFIL.md"}
  ]
}
```

Producto con `p60/` dentro de su único repo de código (`contexto: .`):

```json
{
  "version": 1,
  "origenes": [
    {"id": "web", "nombre": "Sitio de reservas", "tipo": "app", "repo": "."}
  ]
}
```

**Cómo se resuelve un origen**, al abrir el visor y en cada comando que lo necesita:

1. **El repo:** `.local/origenes.json` → `repos[id]` si existe; si no, `repo` relativo a la raíz del repo de contexto.
2. **El perfil:** `perfil` relativo a ese repo.
3. **La sección:** la sección «Creative Board» de ese perfil cuyo origen es `id` (la principal, por su clave `Origen`,
   o una `## Creative Board: <id>`).

| Qué falla | Qué pasa |
|---|---|
| El repo no está en esta máquina | El origen queda `sin-repo` (§8): sus pantallas se muestran como tarjetas con el aviso y cómo arreglarlo (correr cualquier comando de `cb.py` desde ese repo lo registra solo). El resto del tablero funciona. |
| El perfil no existe, no tiene una sección para ese origen, o dice `Activado: no` | Igual: `sin-repo`, con el motivo. |
| Una pantalla o un comentario nombra un origen que no está en `origenes.json` | Error de `formato` en `cb.py chequeo`; el lienzo no dibuja esa pantalla y la lista entre los errores. |
| Un comando corre desde un repo cuyo perfil declara un `Origen` que `origenes.json` no tiene | Código 4: nombra el origen y el archivo donde declararlo. |
| Dos entradas con el mismo `id`, o una con `id: contexto` | Error de `formato`; `cb.py abrir` termina con código 4. |

Un origen se agrega editando este archivo, en una rama del repo de contexto (§12), y activando la sección en el
perfil de su repo. Un origen que deja de existir no se borra mientras tenga pantallas o comentarios: se retiran sus
pantallas (§4) y la entrada se queda.

## 12. Ramas del repo de contexto

En un hogar en contexto, el tablero se versiona con la especificación. **La rama del tablero es la rama que tiene
puesta el checkout del repo de contexto donde está el hogar** (§2.1). Todo lo versionado del hogar que se escribe
mientras esa rama está puesta —pantallas, mapa, orígenes, comentarios y rondas— queda en ella.

**Con qué rama se trabaja:**

| Quién trabaja en el producto | Convención |
|---|---|
| Una persona | Puede trabajar el tablero en la rama principal del repo de contexto. |
| Dos o más (devs, PM) | Cada conjunto de cambios al tablero va en una rama de quien lo hace, `tablero/<persona>-<tema>`, y entra a la principal por merge, como cualquier otro cambio del repo de contexto. Deshacer un cambio de pantallas es deshacer ese merge. |

`cb.py` no impone la convención: muestra la rama del tablero en `cb.py hogar`, en `puesta-al-dia` y en la cabecera del
lienzo, para que nadie escriba en la rama equivocada sin verlo.

**Por qué los merges no chocan:**

- Una pantalla, un comentario y una ronda son un archivo cada uno. Dos ramas chocan solo si tocan el mismo.
- Los identificadores de comentarios y rondas son al azar (§1): dos ramas o dos clones nunca crean el mismo archivo.
- Lo que no es de la rama no se versiona: copias, señal de vida, carriles y pings viven en `.local/` y `copias/`.
- Los archivos compartidos son `mapa.json`, `origenes.json` y `posiciones.json`. Los dos primeros son chicos y solo los edita
  quien conduce el tablero; el tercero lo escribe el visor, una entrada por línea.

**Cuando sí chocan**, se resuelve a mano y después `cb.py chequeo` debe pasar:

| Choque | Cómo se resuelve |
|---|---|
| El mismo comentario cambió en dos ramas | `historial` e `hilo` solo crecen: se conservan los registros de ambas, ordenados por `fecha`, y `estado` es el del último registro del `historial`. `tomado` es el de la rama donde se sigue trabajando. |
| La misma pantalla cambió en dos ramas | Es un choque real de diseño: lo decide quien conduce el tablero. |
| `mapa.json` → `sincronizado_origenes` | Por cada origen, queda el de `fecha` más nueva; después se corre `cb.py sincronizar`. |
| `mapa.json` → `flujos`, u `origenes.json` | A mano, por quien conduce el tablero. |
| `posiciones.json` | Dos ramas que movieron pantallas distintas se integran solas. Si movieron la misma, git marca el conflicto en esa línea: se elige la posición que se quiere (o se conservan ambas líneas si solo eran contiguas) y se borran las marcas; el archivo debe quedar como JSON válido. Mientras tenga marcas el visor no lo escribe y `cb.py chequeo` lo informa como `formato`. |

Un archivo que quedó con marcas de conflicto no es JSON válido: `cb.py chequeo` lo informa como `formato`, el lienzo
lo lista entre los errores y no lo dibuja, y ningún comando escribe sobre él.

**Cambiar de rama.** Lo que no se ha commiteado viaja con el cambio de rama y quedaría en la rama equivocada. Por eso:

1. Antes de cambiar de rama se commitea el hogar (§2.5).
2. No se cambia de rama con comentarios `en-trabajo` tomados en esta máquina: en la otra rama no existen, y el agente
   que responda recibirá código 4 con el nombre de la rama actual del tablero.
3. El visor nota el cambio (la rama del tablero viene en `GET /api/estado`), recarga todo el tablero y lo dice. El
   estado local no cambia con la rama; una posición o una copia de una pantalla que no está en la rama actual se
   ignora.

**Un comentario vive en la rama donde se escribió** hasta que esa rama se integra. Mientras tanto no se ve en las
otras ramas ni en otras máquinas: lo atiende la sesión de la máquina donde se hizo. Para que lo atienda otra persona,
la rama se comparte como cualquier rama.

**Con `contexto: .`** el hogar está en el checkout principal del repo, que es también la base de la app. Una rama
`tablero/…` puesta ahí cambia las dos cosas a la vez, así que debe salir de la rama principal y llevar solo cambios
del tablero.
