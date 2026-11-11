# Primer uso de Creative Board en un producto

Lee esta referencia una sola vez por producto, cuando todavía no existe su tablero (`CB hogar` termina con código 4),
y cuando haya que sumar un repo o mudar un tablero al repo de contexto. Sirve igual para un producto nuevo que para
uno que ya se construye con `orquestar-pb` y tiene ramas abiertas y agentes trabajando.

Abajo, `CB` es `python3 <carpeta de esta skill>/scripts/cb.py`. Formatos: `references/contrato.md`. Comandos:
`references/interfaz.md`.

## Contenido

- Antes de empezar: la activación y dónde va el tablero
- 1. Reconocer el proyecto y crear el hogar
- 2. Levantar el primer mapa
- 3. Enlazar con el backlog
- 4. Poner al día el trabajo en vuelo
- 5. Revisar el mapa en el tablero
- Partir de a poco
- Según el punto de partida
- Sumar otro repo al tablero
- Mudar el tablero al repo de contexto
- Si algo falla

## Antes de empezar: la activación y dónde va el tablero

**Activación.** Creative Board es opcional. En un repo de código, la oferta la hace `orquestar-pb` al iniciar, **una
sola vez**, cuando el perfil no tiene la sección «Creative Board» (`references/creative-board.md` §1 de esa skill). La
respuesta queda en el perfil:

| Respuesta | Qué queda en `backlog/PERFIL.md` | Qué sigue |
|---|---|---|
| Sí | La sección con `Activado: sí` y una fila en «Reglas decididas» | Este protocolo |
| No, o el producto no tiene interfaz | `- **Activado:** no (AAAA-MM-DD, motivo)` | Nada. No se vuelve a preguntar |

Si la persona responsable cambia de opinión más adelante, lo pide ella: se edita la sección y se corre este protocolo.
Nadie lo vuelve a ofrecer. En el repo de contexto no hay oferta: el tablero se crea cuando la persona lo pide.

**Dónde va el tablero.** Lo decide la regla de hogar, que está en `references/contrato.md` §2.1 y es la única
definición. Para aplicarla aquí basta mirar `contexto:` en el frontmatter del perfil:

| `contexto:` | Quién conduce este protocolo | Lee además |
|---|---|---|
| vacío: no hay repo de contexto | Quien orquesta el repo de código | Nada: los cinco pasos, como siempre |
| `.`: `p60/` vive en el repo de código | Quien orquesta | Las notas «Con repo de contexto» de cada paso |
| una ruta: el repo de contexto está aparte | Quien trabaja en el repo de contexto crea el hogar (paso 1); quien orquesta cada repo de código hace lo de su repo | Las notas «Con repo de contexto» de cada paso |

## 1. Reconocer el proyecto y crear el hogar

**En cada repo de código,** completa la sección «Creative Board» de su perfil (`references/contrato.md` §9). Lee
primero lo que el perfil ya sabe, en «Repo y verificación»; pregunta solo lo que falte y déjalo escrito en el mismo
turno.

| Dato | De dónde sale | Cómo comprobarlo antes de escribirlo |
|---|---|---|
| **Levantar la app** | «Levantar el entorno local» del perfil, o los scripts del proyecto | Debe llevar `{puerto}` y escuchar en `127.0.0.1`. Córrelo con un puerto libre, confirma que responde y apágalo |
| **Carpeta de la app** | Dónde está la app dentro del repo, si no es la raíz | La ruta existe |
| **Listar rutas** | Un comando que imprime una ruta por línea, empezando con `/` | Córrelo: imprime más de 0 rutas y son las que la app sirve. Una ruta con parámetros va con corchetes (`/salas/[id]/`) |
| **Origen** (solo con repo de contexto) | El identificador con que esta app figura en el tablero: corto, en minúsculas (`web`, `panel`) | Es el mismo que en `origenes.json` y no lo usa otro repo |
| **Puerto** (opcional) | Solo si otra app llama a esta por un puerto fijo | Ese puerto está libre |
| **Tope de servidores**, **Espera de arranque**, **Analítica a bloquear** | Valores por defecto: 3, 60 y `por defecto` | Pregunta solo si la máquina es chica o el producto usa analítica propia |

Si el proyecto no tiene cómo listar sus rutas, propón un comando corto que las derive de los archivos de páginas y
muéstralo antes de escribirlo en el perfil. Un comando inventado o sin probar desactiva en silencio el chequeo del mapa.

**Después crea el hogar.** Sin repo de contexto, en la raíz del repo de código y junto a `backlog/`:

```
creative-board/
├── mapa.json      producto, tamaños movil y escritorio, flujos vacíos, "sincronizado": null
├── pantallas/
└── .gitignore     con dos líneas: .local/ y copias/
```

**Con repo de contexto,** en `p60/creative-board/` de ese repo, y con un archivo más:

```
p60/creative-board/
├── origenes.json  una entrada por app: id, nombre, "tipo": "app", repo (ruta relativa a la raíz del repo de contexto)
├── mapa.json      producto, tamaños, flujos vacíos, "sincronizado": null, "sincronizado_origenes": {}
├── pantallas/
└── .gitignore     con dos líneas: .local/ y copias/
```

`origenes.json` sigue el ejemplo de `references/contrato.md` §11: no lleva comandos, solo qué apps hay y dónde está
cada repo. Con `contexto: .` la app se declara con `"repo": "."`. Si trabaja más de una persona en el producto, crea
el hogar en una rama del repo de contexto y que entre por merge (`references/contrato.md` §12).

`mapa.json` sigue el ejemplo de `references/contrato.md` §3. `comentarios/`, `rondas/`, `copias/` y `.local/` se crean
solos con el primer comentario. Si `backlog/` vive en otro repo que el código, los comandos llevan `--perfil`.

Comprueba con `CB hogar`, desde cada repo: debe mostrar el mismo hogar, y cada origen `listo`.

## 2. Levantar el primer mapa

Encárgale a **un** agente por origen recorrer la rama principal de esa app y proponer el mapa. El encargo pide:

- Recorrer las rutas (el comando «Listar rutas») y la navegación de la app: menús, enlaces, botones que llevan a otra
  pantalla.
- Un archivo `pantallas/<id>.json` por pantalla, **solo en su estado `normal`**, con `archivos`, `tamanos` y
  `"item": null`. Los casos de borde se agregan después, cuando alguien trabaje esa pantalla o la persona builder los
  pida. Dónde se escriben: la carpeta que imprime `CB hogar`.
- Las conexiones que encontró, cada una en la pantalla de la que sale.
- Una propuesta de flujos (nombre y orden) en su informe, **no** en `mapa.json`: ese archivo lo escribe quien conduce
  el tablero.
- Lo que no pudo resolver, dicho como pregunta: una ruta que no supo si es pantalla, un estado que pide sesión.

Sin repo de contexto, el agente trabaja como cualquier trabajador: en su worktree y su rama, y su trabajo entra a la
rama principal por el modo de entrega del perfil. Al integrarlo:

1. Escribe los flujos en `mapa.json`.
2. `CB chequeo`: sin hallazgos de `formato` ni `conexion-rota`.
3. `CB sincronizar`: deja anotado el commit contra el que el mapa quedó al día.

**Con repo de contexto:**

- El encargo agrega el origen: cada pantalla lleva `"origen": {"de": "<id de la app>", …}`, y su `id` es único en todo
  el tablero.
- Los archivos de pantalla se escriben en el hogar, no en el worktree del agente. Quien conduce el tablero los revisa
  y los commitea en la rama del tablero.
- Los prototipos que ya existen junto a sus PRD se declaran igual, con `"de": "contexto"` y `"tipo": "prototipo"`.
  Eso lo hace quien trabaja en el repo de contexto.
- `CB sincronizar --origen <id>` por cada origen.
- Los flujos pueden mezclar prototipos y pantallas de varias apps: son del producto.

## 3. Enlazar con el backlog

Para que el ruteo funcione desde el primer comentario, cada pantalla que hoy tiene trabajo dice de qué ítem es. Se
hace por repo de código, con su propio backlog:

1. Lista los ítems `en-curso`, `en-revision` y `en-validacion` con su `toca`.
2. Cruza el `toca` de cada ítem con los `archivos` de cada pantalla de ese origen.
3. En las pantallas que cruzan, escribe `"item": "BL-NNN"`. Si una pantalla cruza con dos ítems, queda el que la está
   cambiando ahora; si no puedes saberlo, pregunta.
4. Las demás quedan en `null`: sus comentarios irán al agente de ajustes.

Un ítem sin `toca` real no se puede enlazar: corrígelo en el backlog antes de seguir. Los prototipos no tienen ítem:
llevan `trabajo`, la feature a la que pertenecen.

## 4. Poner al día el trabajo en vuelo

Las ramas abiertas antes de adoptar Creative Board no declararon sus pantallas. No hay que rehacerlas.

**Lo que el tablero ya hace solo.** El visor calcula el carril de cada rama comparando sus rutas con las de la base de
su origen: muestra las rutas que la rama agrega, en estado normal y tamaño escritorio. Los comentarios sobre ese carril
llegan igual al agente de la rama.

**Lo que haces tú, una vez, con cada agente vivo.** Envíale la regla nueva, tal cual:

> Desde ahora, terminar una pantalla incluye su archivo en el tablero (skill `creative-board`, «Si construyes o
> cambias una pantalla»; `cb.py hogar` te dice en qué carpeta). Antes de entregar corre el chequeo sobre tu worktree.

Y agrega esa línea a la definición de terminado de todo encargo nuevo. Si la regla queda solo en el chat, la próxima
sesión no la exige: anótala en «Reglas decididas» del perfil.

**Sin repo de contexto, lo que hace el agente cuya rama no trae `creative-board/`:**

1. Trae la rama principal a la suya, como el proyecto acostumbra (merge o rebase). Con eso recibe `creative-board/`.
2. Crea o edita solo los archivos de las pantallas que **su** rama agrega o cambia.
3. Nunca recrea a mano un archivo de pantalla que ya existe en la principal: chocaría al integrar.
4. Si no puede traer la principal todavía (un conflicto que no le corresponde resolver), lo dice en su informe y
   entrega sin archivos de pantalla.

**Con repo de contexto** no hace falta traer nada: el agente escribe sus pantallas en el hogar.

**Ramas sin agente vivo, o que se integran sin archivos de pantalla.** Después de integrarlas, `CB chequeo` lista sus
rutas como `ruta-sin-pantalla`: encarga esas pantallas o agrégalas tú, y vuelve a correr `CB sincronizar`.

## 5. Revisar el mapa en el tablero

1. `CB abrir` y entrégale la dirección a la persona builder.
2. Dile en una línea qué va a ver y qué se espera de ella: la primera ronda es sobre el mapa mismo. «Falta esta
   pantalla», «esta conexión está mal», «estas dos son el mismo flujo».
3. Sus correcciones llegan como comentarios (sobre el lienzo, una pantalla o una conexión) y se atienden con el
   mecanismo normal: `references/creative-board.md` de `orquestar-pb`. Con repo de contexto, las que son sobre el
   lienzo o sobre un flujo le llegan a quien trabaja en el repo de contexto, que es quien escribe `mapa.json`.
4. Con las correcciones integradas: `CB chequeo` y `CB sincronizar`.

El primer uso termina cuando la persona builder revisó el mapa. Deja una línea en «Reglas decididas» del perfil con
la fecha y con qué alcance partió el mapa (completo, o solo el trabajo en curso).

## Partir de a poco

El mapa no necesita estar completo para servir. Si el producto es grande o la persona quiere empezar ya:

- En el paso 2, encarga solo las pantallas del trabajo en curso: las que cruzan con el `toca` de los ítems abiertos.
- Con repo de contexto, parte por un solo origen, o solo por los prototipos; los demás se suman después.
- El resto entra a medida que los agentes tocan cada pantalla, por la definición de terminado.
- `CB chequeo` va a listar las demás rutas como `ruta-sin-pantalla` y terminar con código 1. Es lo esperado mientras
  el mapa crece: dilo así en tu reporte, no lo trates como falla ni lo silencies.

## Según el punto de partida

| Punto de partida | Qué cambia |
|---|---|
| Producto nuevo, sin pantallas todavía | Pasos 1 y 2 con el mapa vacío: el visor abre y dice cómo agregar la primera pantalla. Los pasos 3 y 4 no aplican. El paso 5 se hace cuando exista la primera pantalla |
| Solo hay repo de contexto y prototipos; el código todavía no existe | Paso 1 solo con el hogar: `origenes.json` con la lista vacía. Paso 2 solo con prototipos. Sirve para diseñar antes de construir. Cuando nazca el repo de código, sigue «Sumar otro repo al tablero» |
| Producto con pantallas y sin trabajo en vuelo | Los cinco pasos; el 3 y el 4 quedan sin nada que enlazar |
| Producto con ramas abiertas y agentes vivos | Los cinco pasos completos. El paso 2 no espera a que las ramas se integren: el mapa describe la rama principal y cada rama se ve en su carril |
| Producto con varios repos de código | Paso 1 en cada repo; un agente por origen en el paso 2; el paso 3 por repo. El hogar y `mapa.json` son uno solo |
| `backlog/` en otro repo que el código | `--perfil` en cada comando; en `origenes.json`, el campo `perfil` de ese origen |

## Sumar otro repo al tablero

1. En ese repo: activa la sección «Creative Board» de su perfil con su `Origen` y `contexto:` apuntando al mismo repo
   de contexto (paso 1).
2. En el repo de contexto: agrega la entrada a `origenes.json`.
3. `CB hogar` desde el repo nuevo: el origen aparece `listo`. Si el repo está en otra carpeta que la declarada, este
   mismo comando lo registra para esta máquina.
4. Pasos 2 a 4 para ese origen.

## Mudar el tablero al repo de contexto

Para un producto que ya tiene `creative-board/` en su repo de código y tiene (o estrena) repo de contexto. Con
`contexto:` declarado, `CB` termina con código 4 hasta que la mudanza se haga: no usa los dos lugares a la vez. Pide
confirmación a la persona responsable antes de empezar: mueve archivos entre repos.

1. Cierra el visor (`CB --dir creative-board cerrar`) y espera a que no queden comentarios `en-trabajo`.
2. Mueve la carpeta completa, con `.local/` y `copias/`, a `p60/creative-board/` del repo de contexto. Dentro de un
   mismo repo, con `git mv` para lo versionado.
3. Crea `origenes.json` con la app, y agrega `Origen` a la sección del perfil.
4. En `mapa.json`: pasa el valor de `sincronizado` a `sincronizado_origenes.<id>` y deja `sincronizado` en `null`.
5. En las rutas de prototipos que ahora viven en el repo de contexto, agrega `"de": "contexto"` al `origen`. Las
   demás pantallas no necesitan cambio mientras haya una sola app.
6. Los comentarios y rondas existentes no se tocan: sus identificadores anteriores siguen valiendo.
7. `CB hogar` y `CB chequeo`. Commitea en cada repo: el borrado en el de código y la carpeta nueva en el de contexto.
8. Avisa a los agentes vivos: desde ahora las pantallas se escriben en la carpeta que dice `CB hogar`.

## Si algo falla

| Situación | Qué haces |
|---|---|
| La app no levanta con el comando del perfil | No sigas: corrige el comando con la persona responsable. Sin app no hay pantallas vivas |
| El proyecto no puede elegir el puerto, o una rama no puede correr aislada (base de datos propia) | Dilo antes de seguir. La base se ve igual (declara su «Puerto»); ese carril se muestra «en construcción», sin pantalla viva |
| Una ruta pide sesión iniciada o datos reales | La pantalla se declara con `reproducible: false` y su nota. No se inventan pasos |
| `CB` termina con código 4 | El mensaje nombra la ruta, el dato del perfil o el archivo que falta. Si dice que el repo de contexto no está en esta máquina, no crees un tablero en el repo de código: consigue el repo de contexto |
| `CB hogar` muestra un origen `sin-repo` | Corre `CB hogar` desde el repo de ese origen: registra dónde está. Si el motivo es el perfil, completa su sección |
| `CB sincronizar` termina con código 3 | Hay errores de formato: `CB chequeo --sin-rutas` los lista |
| La persona builder pide dejarlo a medias | Queda `Activado: sí` con lo que haya. El tablero sirve con el mapa parcial |
