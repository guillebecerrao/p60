# Contrato de archivos de Creative Board

Lee esta referencia antes de leer o escribir cualquier archivo de `creative-board/`. Es la fuente de verdad de los
formatos: el visor, los comentarios, los carriles y el canal del orquestador se construyen contra ella sin coordinarse
entre sí. Los comandos que operan sobre estos archivos están en `references/interfaz.md`.

## Contenido

1. Reglas comunes
2. Carpeta `creative-board/`
3. Mapa: `mapa.json`
4. Pantalla: `pantallas/<id>.json`
5. Comentario: `comentarios/CB-NNNN.json`
6. Ronda: `rondas/R-NNN.json`
7. Copia de pantalla: `copias/`
8. Carriles: `.local/carriles.json`
9. Sección «Creative Board» de `backlog/PERFIL.md`
10. Estado local por persona: `.local/`

Los ejemplos usan un producto ficticio, «Agenda Vecinal», donde vecinos reservan salas de una sede comunitaria.

## 1. Reglas comunes

- **Formato.** Todos los archivos de datos son JSON en UTF-8, con sangría de 2 espacios, sin escapar los caracteres
  no ASCII (`ensure_ascii=False`) y con salto de línea final. Así los diffs de git quedan legibles. La única excepción
  es la sección del perfil (§9), que es Markdown porque la edita una persona.
- **Nombres de campos.** En español, minúsculas, sin tildes, con guion bajo (`huella_texto`). Los valores enumerados
  van en minúsculas con guion (`en-trabajo`, `ancla-perdida`).
- **`version`.** Cada archivo lleva `"version": 1`. Un cambio incompatible del formato sube el número; quien lee una
  versión mayor que la que conoce se detiene con un error y no escribe.
- **Campos desconocidos.** Quien lee los ignora; quien reescribe un archivo los conserva.
- **Opcionales.** Un campo opcional ausente equivale a `null`. Los obligatorios están siempre, aunque valgan `null`
  cuando la tabla lo permite.
- **Fechas.** ISO 8601 en UTC con segundos y `Z`: `2026-11-10T19:20:05Z`. Python y JavaScript las producen sin
  librerías.
- **Commits.** El hash completo de 40 caracteres, nunca el abreviado.
- **Rutas.** Relativas a `creative-board/` cuando apuntan dentro de la carpeta (`copias/CB-0007.html`); relativas a la
  raíz del repo cuando apuntan al código (`src/pages/reservar.astro`). Nunca absolutas dentro de un archivo
  versionado.
- **Identificadores.** Pantallas, flujos y conexiones: kebab-case ASCII, `[a-z0-9-]`, hasta 60 caracteres.
  Comentarios `CB-NNNN`, rondas `R-NNN`, ítems del backlog `BL-NNN`.
- **Escritura atómica.** Todo archivo se escribe completo en un temporal de la misma carpeta
  (`.<nombre>.tmp-<pid>`) y se renombra sobre el definitivo. Quien lee ignora los temporales y, si encuentra un JSON
  inválido, reintenta una vez antes de reportarlo.
- **Un solo escritor a la vez.** Toda modificación de un comentario o de una ronda se hace con el candado
  `.local/candado` tomado: se crea con apertura exclusiva, se borra al terminar, y uno con más de 10 segundos se
  considera abandonado y se rompe. El navegador nunca escribe archivos: le pide al servidor del visor que lo haga.
- **Nada se borra.** Las pantallas se retiran (§4) y los comentarios se cierran (§5). Ningún comando elimina
  archivos de `pantallas/`, `comentarios/` ni `rondas/`.

## 2. Carpeta `creative-board/`

Vive en la raíz del repo de código del producto, junto a `backlog/`.

```
creative-board/
├── mapa.json                 cabecera del mapa: tamaños, flujos, commit de la última sincronización
├── pantallas/<id>.json       una pantalla por archivo, con sus conexiones salientes
├── comentarios/CB-NNNN.json  un comentario por archivo
├── rondas/R-NNN.json         una ronda enviada por archivo
├── copias/                   copias de pantalla (no se versiona)
│   ├── CB-NNNN.html
│   └── recursos/<hash>.<ext>
├── .local/                   estado de esta máquina y de esta persona (no se versiona)
└── .gitignore                contiene `.local/` y `copias/`
```

| Qué | Se versiona | Quién lo escribe |
|---|---|---|
| `mapa.json` | sí | El orquestador, en la rama principal. Nadie más. |
| `pantallas/` | sí | El agente que crea o cambia una pantalla, en su rama; el orquestador en la principal. |
| `comentarios/`, `rondas/` | sí | El servidor del visor (acciones del builder) y `cb.py` (orquestador y agentes). |
| `copias/` | no | El servidor del visor. |
| `.local/` | no | El servidor del visor y `cb.py`. |

**Dos lugares, dos reglas.** El tablero tiene una sola carpeta «viva»: la del checkout principal del repo (el primero
de `git worktree list`). Ahí están los comentarios, las rondas, las copias y `.local/`; un agente que trabaja en un
worktree los lee y escribe **ahí**, no en la copia de su rama (`cb.py` resuelve esa carpeta solo, ver
`references/interfaz.md` §1). En cambio `pantallas/` viaja con cada rama: el agente edita las de su worktree y llegan
a la principal al integrarse. Por eso las pantallas van una por archivo y `mapa.json` solo lo toca el orquestador:
dos carriles que agregan pantallas no chocan al mergear.

Quien commitea `creative-board/` es el orquestador, igual que con `backlog/`. El visor nunca ejecuta comandos de git
que escriban.

## 3. Mapa: `mapa.json`

Cabecera del mapa. Las pantallas están en `pantallas/` (§4).

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | Versión del formato. Hoy `1`. |
| `producto` | sí | texto | Nombre del producto, para el título del tablero. |
| `sincronizado` | sí | objeto o `null` | Última vez que el mapa se contrastó con el código. `null` hasta el primer uso. |
| `sincronizado.commit` | sí | commit | Commit de la rama principal contra el que se sincronizó. |
| `sincronizado.fecha` | sí | fecha | Cuándo. |
| `tamanos` | sí | objeto | Tamaños disponibles: nombre → `{ancho, alto}` en píxeles CSS. Deben existir `movil` y `escritorio`. |
| `flujos` | sí | lista | Flujos del producto, en el orden en que se dibujan. Puede estar vacía. |
| `flujos[].id` | sí | id | Identificador del flujo. |
| `flujos[].nombre` | sí | texto | Nombre visible. |
| `flujos[].orden` | no | lista de ids | Orden sugerido de las pantallas dentro del flujo. Las que falten van al final, por `id`. |

Las pantallas sin `flujo`, o cuyo flujo no figura aquí, se dibujan en un grupo «Sin flujo». El lienzo ordena las
pantallas solo; no se guardan posiciones.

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

Un archivo describe un **origen en un estado**, en uno o más tamaños. Cada combinación con un tamaño es una pantalla
del lienzo y se nombra `<id>@<tamano>` (`reservar--sala-ocupada@movil`). El nombre del archivo es el `id`.

Los casos de borde son archivos distintos con el mismo `origen`: el lienzo los pone uno al lado del otro, con el
estado `normal` primero. Convención de `id`: `<pantalla>` para el estado normal y `<pantalla>--<estado>` para los demás.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `id` | sí | id | Igual al nombre del archivo sin `.json`. |
| `nombre` | sí | texto | Nombre visible en el lienzo. |
| `flujo` | no | id | Flujo al que pertenece. |
| `origen` | sí | objeto | De dónde sale la pantalla. |
| `origen.tipo` | sí | `ruta` \| `prototipo` | `ruta`: una ruta de la app corriendo en local. `prototipo`: un archivo HTML. |
| `origen.valor` | sí | texto | Con `ruta`: la ruta, empieza con `/`, sin dominio ni parámetros. Con `prototipo`: ruta del archivo relativa a la raíz del repo. |
| `estado` | sí | objeto | Cómo se llega a esta variante. |
| `estado.nombre` | sí | id | `normal` para la pantalla sin preparar; si no, un nombre corto (`vacio`, `sala-ocupada`). |
| `estado.reproducible` | sí | booleano | `false` si no se puede llegar con los pasos admitidos (requiere sesión iniciada, datos reales). El lienzo muestra una tarjeta «no reproducible» con la nota. |
| `estado.pasos` | sí | lista | Pasos para llegar, en orden. Vacía en el estado `normal` y cuando `reproducible` es `false`. |
| `estado.nota` | no | texto | Explicación para personas; obligatoria si `reproducible` es `false`. |
| `tamanos` | sí | lista | Uno o más nombres de `mapa.json` → `tamanos`. |
| `item` | sí | `BL-NNN` o `null` | Ítem del backlog al que pertenece la pantalla hoy (el que la está construyendo o cambiando). `null` si ninguno. |
| `archivos` | no | lista de rutas | Archivos del código que dibujan esta pantalla, relativos a la raíz del repo; admite `*` y `**`. Sirven para saber qué pantallas afecta un commit o una rama. |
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
| `desde` | sí | objeto o `null` | Elemento que la dispara: `{selector, texto}`. `null` si sale de la pantalla completa (redirección, tiempo). |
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
| `comentario` | no | `CB-NNNN` | Comentario que lo pidió. |
| `copia` | no | ruta | Última copia disponible de la pantalla (la de alguno de sus comentarios). `null` si no hay. |

Las conexiones de otras pantallas que apuntan a una retirada no se dibujan y `cb.py chequeo` las señala.

```json
{
  "version": 1,
  "id": "reservar--sala-ocupada",
  "nombre": "Reservar · sala ocupada",
  "flujo": "reserva",
  "origen": {"tipo": "ruta", "valor": "/reservar/"},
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

Ejemplo de una pantalla retirada:

```json
{
  "version": 1,
  "id": "bienvenida-antigua",
  "nombre": "Bienvenida (antigua)",
  "flujo": "reserva",
  "origen": {"tipo": "ruta", "valor": "/bienvenida/"},
  "estado": {"nombre": "normal", "reproducible": true, "pasos": []},
  "tamanos": ["escritorio"],
  "item": null,
  "conexiones": [],
  "retirada": {
    "fecha": "2026-11-12T15:02:40Z",
    "commit": "4d7e2a9c1b5f8e3a6d0c2b7f9e4a1d8c5b3f6e0a",
    "motivo": "Duplicaba el inicio; el builder pidió eliminarla.",
    "comentario": "CB-0012",
    "copia": "copias/CB-0012.html"
  }
}
```

## 5. Comentario: `comentarios/CB-NNNN.json`

Un archivo por comentario. El servidor del visor asigna el número (el siguiente al mayor existente, con cuatro
dígitos) y crea el archivo con apertura exclusiva; si el nombre ya existe, prueba con el siguiente.

### 5.1 Campos

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `id` | sí | `CB-NNNN` | Igual al nombre del archivo. |
| `texto` | sí | texto | Lo que escribió el builder. No vacío. Solo se edita en `borrador`; después, lo nuevo va al `hilo`. |
| `autor` | sí | texto | Quién lo escribió. Por defecto, la persona «Responsable» del perfil. |
| `creado`, `actualizado` | sí | fecha | Creación y última escritura. |
| `camino` | sí | `ahora` \| `ronda` | Cómo se entrega (§5.3). |
| `estado` | sí | enumerado | Ver §5.4. |
| `ancla` | sí | objeto | A qué se refiere (§5.2). |
| `contexto` | sí | objeto | Lo que el builder tenía delante al comentar. |
| `contexto.url` | sí | texto o `null` | Ruta con parámetros que estaba cargada. `null` en anclas de conexión y de lienzo. |
| `contexto.rama` | sí | texto | Rama que mostraba la pantalla (`main`, o la del carril). |
| `contexto.commit` | sí | commit | `HEAD` de esa rama al comentar. |
| `contexto.sucio` | sí | booleano | `true` si había cambios sin commitear en ese worktree: el commit no describe del todo lo que se vio y la copia manda. |
| `contexto.carril` | sí | `BL-NNN`, texto o `null` | Carril sobre el que se comentó (§8, su `id`). `null` si fue sobre la base. |
| `contexto.vista` | sí | objeto o `null` | `{ancho, alto, scroll_x, scroll_y}` de la pantalla al comentar. `null` en conexión y lienzo. |
| `contexto.copia` | sí | ruta o `null` | Copia de la pantalla (§7). `null` en conexión y lienzo, o si la copia falló. |
| `contexto.copia_error` | no | texto | Por qué no hay copia, cuando debía haberla. |
| `vigencia` | sí | objeto | Resultado de la última revisión contra la versión actual (§5.5). |
| `tomado` | sí | objeto o `null` | Qué orquestador lo tomó (§5.6). `null` si nadie. |
| `ronda` | sí | `R-NNN` o `null` | Ronda en la que se envió. `null` en el camino `ahora` y mientras es borrador. |
| `item` | sí | `BL-NNN` o `null` | Ítem del backlog asociado: el del retrabajo, el ítem corrido de ajustes del día, o la historia que nació del comentario. |
| `hilo` | sí | lista | Respuestas, de la más antigua a la más nueva. Puede estar vacía. |
| `hilo[].fecha` | sí | fecha | Cuándo. |
| `hilo[].rol` | sí | `builder` \| `orquestador` \| `agente` | Quién habla. |
| `hilo[].por` | sí | texto | Nombre de la persona, identificador del orquestador o del agente. |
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
| `reabierto` | El builder no quedó conforme o lo reformuló. Vuelve a entregarse. | **builder**, desde `resuelto` o `ya-no-aplica`, con texto en el hilo. Vacía `tomado`. |
| `verificado` | El builder comprobó el resultado. Terminal. | **Solo builder**, desde `resuelto`. |

Reglas:

- **Solo el builder marca `verificado`, `reabierto` y `enviado`.** Esas transiciones existen únicamente en la
  interfaz del visor; `cb.py` no tiene comando que las haga y `cb.py chequeo` denuncia cualquier registro del
  `historial` que las atribuya a otro rol.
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
| `commit` | sí | commit | Contra qué commit. |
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

Cada comentario lo toma un solo orquestador. `tomado` queda escrito en el archivo para que una segunda sesión lo vea.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `por` | sí | texto | Identificador del orquestador (el `--por` de `cb.py`). |
| `fecha` | sí | fecha | Cuándo lo tomó. |
| `agente` | sí | texto o `null` | Agente al que se lo entregó. `null` mientras no lo entrega. |

### 5.7 Ejemplo

```json
{
  "version": 1,
  "id": "CB-0007",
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
    "copia": "copias/CB-0007.html"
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

Un borrador por el camino `ronda`, anclado a una conexión:

```json
{
  "version": 1,
  "id": "CB-0009",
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

## 6. Ronda: `rondas/R-NNN.json`

Al pulsar «Enviar ronda», el servidor del visor mueve a `enviado` cada borrador del camino `ronda` que el builder
confirmó, les escribe `ronda`, y **al final** crea este archivo. El archivo es la señal de que la ronda está completa:
quien espera envíos no ve una ronda a medio escribir.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `id` | sí | `R-NNN` | Igual al nombre del archivo. |
| `enviada` | sí | fecha | Cuándo se envió. |
| `comentarios` | sí | lista de `CB-NNNN` | Los comentarios de la ronda, en el orden en que se escribieron. Al menos uno. |

```json
{
  "version": 1,
  "id": "R-003",
  "enviada": "2026-11-11T15:40:00Z",
  "comentarios": ["CB-0009", "CB-0010", "CB-0011"]
}
```

Una ronda sin borradores no se crea. Los borradores cuya pantalla cambió (`vigencia.marca` distinta de `vigente`) se
muestran antes de enviar para confirmarlos, editarlos o descartarlos; los que el builder no confirma siguen en
`borrador`.

## 7. Copia de pantalla: `copias/`

Cada comentario anclado a un elemento, una región o una pantalla guarda una copia de lo que el builder tenía delante.
La copia se abre desde el disco, sin el servidor de desarrollo, sin el visor y sin red.

```
copias/
├── CB-0007.html
└── recursos/
    ├── 3fa91c07b2e4d865.woff2
    └── a04be7715cd9f320.webp
```

**`copias/<CB-NNNN>.html`** — un documento HTML completo:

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
<meta name="cb-copia" content='{"version":1,"comentario":"CB-0007","url":"/reservar/?sala=salon-multiuso","fecha":"2026-11-11T14:03:22Z","commit":"c2a94f1e8b3d7065a9c4e2f1b8d3a7065c9e4f21","vista":{"ancho":390,"alto":844,"scroll_x":0,"scroll_y":760}}'>
```

El contenido del atributo es este JSON:

```json
{
  "version": 1,
  "comentario": "CB-0007",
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

Un **carril** es un worktree en curso que el tablero puede mostrar junto a la base. Este archivo lo escribe solo el
servidor del visor y no se versiona: es estado de esta máquina. Se **deriva**, no se declara: hay un carril por cada
worktree de `git worktree list` distinto del checkout principal. Si un ítem del backlog en `en-curso`, `en-revision` o
`en-validacion` tiene ese worktree o esa rama en su `asignacion`, el carril toma su `BL-NNN`.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `actualizado` | sí | fecha | Última vez que se derivó. |
| `base` | sí | objeto | La rama principal: `{rama, commit, servidor}`, con `servidor` como en la tabla siguiente. |
| `carriles` | sí | lista | Uno por worktree en curso. Puede estar vacía. |

Cada carril:

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `id` | sí | texto | El `BL-NNN` del ítem; si el worktree no tiene ítem, el nombre de la rama. |
| `item` | sí | `BL-NNN` o `null` | Ítem del backlog. |
| `rama` | sí | texto | Rama del worktree. |
| `worktree` | sí | ruta absoluta | Dónde está. Es la única ruta absoluta del contrato, y por eso vive en `.local/`. |
| `commit` | sí | commit | `HEAD` del worktree al derivar. |
| `pantallas` | sí | objeto | `{agrega, cambia}`: listas de `id` de pantalla. |
| `origen_pantallas` | sí | `mapa` \| `rutas` | `mapa`: la rama trae `creative-board/pantallas/`. `rutas`: no lo trae (rama anterior a Creative Board) y se calculó comparando rutas. |
| `servidor` | sí | objeto | Servidor de desarrollo del carril. |
| `servidor.estado` | sí | `apagado` \| `levantando` \| `vivo` \| `en-construccion` \| `error` | `en-construccion`: el carril no puede correr aislado; se muestra sin pantalla viva. |
| `servidor.puerto` | sí | entero o `null` | Puerto del servidor de desarrollo. |
| `servidor.intermediario` | sí | entero o `null` | Puerto del intermediario que sirve ese carril al lienzo. |
| `servidor.pid` | sí | entero o `null` | Proceso del servidor de desarrollo. |
| `servidor.ultimo_uso` | sí | fecha o `null` | Última vez que una pantalla suya estuvo a la vista. |
| `servidor.error` | no | texto | Últimas líneas de la salida, si `estado` es `error`. |

**Qué pantallas muestra un carril:**

- `agrega`: pantallas cuyo archivo existe en `pantallas/` del worktree y no en la base. Con `origen_pantallas:
  rutas`, las rutas que el comando «Listar rutas» entrega en el worktree y no en la base; se muestran en su estado
  normal y en tamaño `escritorio`.
- `cambia`: pantallas cuyo archivo difiere del de la base, o cuyos `archivos` cruzan con
  `git diff --name-only <base>...<rama>` más los cambios sin commitear del worktree.

**Vida del servidor.** Se levanta cuando el builder abre el carril, con el comando «Levantar la app» del perfil
ejecutado en el worktree y `{puerto}` reemplazado por un puerto libre. Se da por vivo cuando responde a una petición
HTTP; si no responde dentro de «Espera de arranque», queda en `error`. Al llegar al «Tope de servidores», se apaga el
de `ultimo_uso` más antiguo que no tenga pantallas a la vista; si todos las tienen, el carril nuevo queda `apagado`
con el aviso de tope alcanzado. El servidor de la base cuenta para el tope y es el último en apagarse.

**Al integrarse la rama**, el worktree desaparece de `git worktree list` y el carril deja de derivarse. Sus pantallas
ya están en `pantallas/` de la base, y los comentarios hechos sobre el carril conservan `contexto.carril` como dato
histórico: se muestran sobre la pantalla de la base.

```json
{
  "version": 1,
  "actualizado": "2026-11-11T14:02:00Z",
  "base": {
    "rama": "main",
    "commit": "9b1f0c4e7a2d5b8c3e6f1a0d4c7b2e5f8a1d3c6b",
    "servidor": {"estado": "vivo", "puerto": 4530, "intermediario": 4510, "pid": 48211, "ultimo_uso": "2026-11-11T14:01:58Z"}
  },
  "carriles": [
    {
      "id": "BL-014",
      "item": "BL-014",
      "rama": "feat/form-reserva",
      "worktree": "/ruta/al/proyecto-form-reserva",
      "commit": "c2a94f1e8b3d7065a9c4e2f1b8d3a7065c9e4f21",
      "pantallas": {"agrega": ["reservar--sala-ocupada"], "cambia": ["reservar"]},
      "origen_pantallas": "mapa",
      "servidor": {"estado": "vivo", "puerto": 4531, "intermediario": 4511, "pid": 48377, "ultimo_uso": "2026-11-11T14:01:40Z"}
    },
    {
      "id": "fix/pie-de-pagina",
      "item": null,
      "rama": "fix/pie-de-pagina",
      "worktree": "/ruta/al/proyecto-pie",
      "commit": "0a6d3f9b2c8e5174d0a6c3f9b2e85174a0d6c3f9",
      "pantallas": {"agrega": [], "cambia": ["inicio"]},
      "origen_pantallas": "rutas",
      "servidor": {"estado": "apagado", "puerto": null, "intermediario": null, "pid": null, "ultimo_uso": null}
    }
  ]
}
```

## 9. Sección «Creative Board» de `backlog/PERFIL.md`

Lo propio del proyecto vive en el perfil de orquestación, en una sección con este título exacto. Es Markdown, en el
estilo del resto del perfil, y `cb.py` la lee línea por línea.

```markdown
## Creative Board

- **Activado:** sí
- **Levantar la app:** `npm run dev -- --port {puerto} --host 127.0.0.1`
- **Carpeta de la app:** `.`
- **Listar rutas:** `python3 herramientas/rutas.py`
- **Espera de arranque:** 60
- **Tope de servidores:** 3
- **Analítica a bloquear:** por defecto, `telemetria.agenda-vecinal.example`
```

| Clave | Oblig. | Valor | Significado |
|---|---|---|---|
| `Activado` | sí | `sí` \| `no` | `no` deja anotado que se ofreció y no se quiso: no se vuelve a preguntar. Puede seguirle un motivo entre paréntesis. |
| `Levantar la app` | si está activado | comando | Levanta el servidor de desarrollo. Debe contener `{puerto}` y escuchar en `127.0.0.1`. Se ejecuta en la carpeta de la app del checkout principal o del worktree del carril. |
| `Carpeta de la app` | no | ruta | Relativa a la raíz del repo. Por defecto `.`. |
| `Listar rutas` | si está activado | comando | Imprime una ruta por línea, empezando con `/`. Las líneas que no empiezan con `/` se ignoran. Una ruta con parámetros se escribe con corchetes (`/salas/[id]/`) y calza con cualquier valor en ese segmento. |
| `Espera de arranque` | no | segundos | Cuánto esperar a que el servidor responda. Por defecto 60. |
| `Tope de servidores` | no | entero ≥ 1 | Servidores de desarrollo simultáneos, contando el de la base. Por defecto 3. |
| `Analítica a bloquear` | no | lista | `por defecto` (la lista de servicios de analítica conocidos que trae el visor), más dominios o patrones propios entre comillas invertidas; o `ninguna` para no bloquear nada. Si falta, vale `por defecto`. |

**Cómo se lee.** La sección va desde la línea `## Creative Board` hasta el siguiente encabezado `## `. Cada dato es
una línea `- **Clave:** valor`. Si el valor trae texto entre comillas invertidas, el dato es ese texto (en
«Analítica a bloquear», todos los tramos entre comillas invertidas más las palabras `por defecto` o `ninguna`); si
no, es el texto de la línea hasta un paréntesis de apertura, sin espacios en los bordes. Las claves desconocidas se
ignoran.

**Tres situaciones:**

| El perfil… | Significa | Qué hace quien lo lee |
|---|---|---|
| no tiene la sección | Nunca se ofreció | El orquestador lo ofrece una vez y escribe la sección con la respuesta. |
| dice `Activado: no` | Se ofreció y no se quiso | Nada. `cb.py` termina con código 4. |
| dice `Activado: sí` | En uso | Se leen los demás datos; si falta uno obligatorio, `cb.py` termina con código 4 y nombra el que falta. |

La rama principal no se repite aquí: se lee de «Repo y verificación» → «Rama principal» del mismo perfil.

Sección de un proyecto que lo descartó:

```markdown
## Creative Board

- **Activado:** no (2026-11-10, el producto no tiene interfaz)
```

## 10. Estado local por persona: `.local/`

Nada de esta carpeta se versiona ni se comparte. Si se borra, el tablero funciona igual: solo se pierde el resumen de
novedades y hay que volver a levantar el visor.

| Archivo | Qué guarda | Quién lo escribe |
|---|---|---|
| `visita.json` | La última visita del builder y la posición del lienzo. | Servidor del visor. |
| `visor.json` | El visor que está corriendo, para reutilizarlo. | `cb.py abrir`. |
| `carriles.json` | Carriles y sus servidores (§8). | Servidor del visor. |
| `orquestadores/<id>.json` | Señal de vida de cada orquestador. | `cb.py`, en cada comando con `--por`. |
| `candado` | Candado de escritura (§1). | Quien escribe. |

**`visita.json`** — con esto el visor arma el resumen de novedades al volver: pantallas nuevas (no figuran en
`vistas`), pantallas que cambiaron (sus `archivos` cambiaron entre `ultima_visita.commit` y el commit actual) y
comentarios que pasaron a `resuelto` o `ya-no-aplica` después de `ultima_visita.fecha`.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `ultima_visita` | sí | objeto o `null` | `{fecha, commit}` de la última vez que el visor estuvo abierto. |
| `vistas` | sí | objeto | Pantalla (`<id>@<tamano>`) → fecha en que el builder la miró por última vez. Una pantalla deja de ser «nueva» cuando entra aquí. |
| `lienzo` | no | objeto | `{x, y, zoom}`: dónde quedó el lienzo. |

```json
{
  "version": 1,
  "ultima_visita": {"fecha": "2026-11-11T15:41:10Z", "commit": "9b1f0c4e7a2d5b8c3e6f1a0d4c7b2e5f8a1d3c6b"},
  "vistas": {
    "inicio@escritorio": "2026-11-11T13:58:02Z",
    "reservar@movil": "2026-11-11T14:03:00Z"
  },
  "lienzo": {"x": -420, "y": 80, "zoom": 0.6}
}
```

**`visor.json`** — hay un solo visor por proyecto. `cb.py abrir` lo lee: si el proceso `pid` vive y `url` responde,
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

**`orquestadores/<id>.json`** — sirve para distinguir, al iniciar sesión, un comentario que otra sesión viva está
trabajando de uno que quedó huérfano.

| Campo | Oblig. | Tipo | Significado |
|---|---|---|---|
| `version` | sí | entero | `1`. |
| `id` | sí | texto | Identificador del orquestador. |
| `latido` | sí | fecha | Último comando de `cb.py` que ejecutó con `--por`. `cb.py esperar` lo renueva cada 60 segundos mientras espera. |

```json
{
  "version": 1,
  "id": "orq-20261111-a3f2",
  "latido": "2026-11-11T14:09:51Z"
}
```
