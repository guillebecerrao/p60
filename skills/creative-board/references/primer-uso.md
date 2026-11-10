# Primer uso de Creative Board en un producto

Lee esta referencia una sola vez por producto: cuando el perfil dice `Activado: sí` y todavía no existe
`creative-board/mapa.json`. La conduce quien orquesta. Sirve igual para un producto nuevo que para uno que ya se
construye con `orquestar-pb` y tiene ramas abiertas y agentes trabajando.

Abajo, `CB` es `python3 <carpeta de esta skill>/scripts/cb.py`. Formatos: `references/contrato.md`. Comandos:
`references/interfaz.md`.

## Contenido

- Antes de empezar: la activación
- 1. Reconocer el proyecto
- 2. Levantar el primer mapa
- 3. Enlazar con el backlog
- 4. Poner al día el trabajo en vuelo
- 5. Revisar el mapa en el tablero
- Partir de a poco
- Según el punto de partida
- Si algo falla

## Antes de empezar: la activación

Creative Board es opcional. La oferta la hace `orquestar-pb` al iniciar, **una sola vez**, cuando el perfil no tiene la
sección «Creative Board» (`references/creative-board.md` §1 de esa skill). La respuesta queda en el perfil:

| Respuesta | Qué queda en `backlog/PERFIL.md` | Qué sigue |
|---|---|---|
| Sí | La sección con `Activado: sí` y una fila en «Reglas decididas» | Este protocolo |
| No, o el producto no tiene interfaz | `- **Activado:** no (AAAA-MM-DD, motivo)` | Nada. No se vuelve a preguntar |

Si la persona responsable cambia de opinión más adelante, lo pide ella: se edita la sección y se corre este protocolo.
Nadie lo vuelve a ofrecer.

## 1. Reconocer el proyecto

Completa la sección «Creative Board» del perfil (`references/contrato.md` §9). Lee primero lo que el perfil ya sabe,
en «Repo y verificación»; pregunta solo lo que falte y déjalo escrito en el mismo turno.

| Dato | De dónde sale | Cómo comprobarlo antes de escribirlo |
|---|---|---|
| **Levantar la app** | «Levantar el entorno local» del perfil, o los scripts del proyecto | Debe llevar `{puerto}` y escuchar en `127.0.0.1`. Córrelo con un puerto libre, confirma que responde y apágalo |
| **Carpeta de la app** | Dónde está la app dentro del repo, si no es la raíz | La ruta existe |
| **Listar rutas** | Un comando que imprime una ruta por línea, empezando con `/` | Córrelo: imprime más de 0 rutas y son las que la app sirve. Una ruta con parámetros va con corchetes (`/salas/[id]/`) |
| **Tope de servidores**, **Espera de arranque**, **Analítica a bloquear** | Valores por defecto: 3, 60 y `por defecto` | Pregunta solo si la máquina es chica o el producto usa analítica propia |

Si el proyecto no tiene cómo listar sus rutas, propón un comando corto que las derive de los archivos de páginas y
muéstralo antes de escribirlo en el perfil. Un comando inventado o sin probar desactiva en silencio el chequeo del mapa.

Después crea la carpeta, en la raíz del repo de código y junto a `backlog/`:

```
creative-board/
├── mapa.json      producto, tamaños movil y escritorio, flujos vacíos, "sincronizado": null
├── pantallas/
└── .gitignore     con dos líneas: .local/ y copias/
```

`mapa.json` sigue el ejemplo de `references/contrato.md` §3. `comentarios/`, `rondas/`, `copias/` y `.local/` se crean
solos con el primer comentario. Si `backlog/` vive en otro repo que el código, `creative-board/` va en el repo de
código y todos los comandos llevan `--perfil` y `--dir`.

## 2. Levantar el primer mapa

Encárgale a **un** agente recorrer la rama principal y proponer el mapa. El encargo pide:

- Recorrer las rutas (el comando «Listar rutas») y la navegación de la app: menús, enlaces, botones que llevan a otra
  pantalla.
- Un archivo `pantallas/<id>.json` por pantalla, **solo en su estado `normal`**, con `archivos`, `tamanos` y
  `"item": null`. Los casos de borde se agregan después, cuando alguien trabaje esa pantalla o la persona builder los
  pida.
- Las conexiones que encontró, cada una en la pantalla de la que sale.
- Una propuesta de flujos (nombre y orden) en su informe, **no** en `mapa.json`: ese archivo lo escribes tú.
- Lo que no pudo resolver, dicho como pregunta: una ruta que no supo si es pantalla, un estado que pide sesión.

El agente trabaja como cualquier trabajador: en su worktree y su rama. Su trabajo entra a la rama principal por el
modo de entrega del perfil, igual que cualquier otro cambio. Al integrarlo:

1. Escribe los flujos en `mapa.json`.
2. `CB chequeo`: sin hallazgos de `formato` ni `conexion-rota`.
3. `CB sincronizar`: deja anotado el commit contra el que el mapa quedó al día.

## 3. Enlazar con el backlog

Para que el ruteo funcione desde el primer comentario, cada pantalla que hoy tiene trabajo dice de qué ítem es:

1. Lista los ítems `en-curso`, `en-revision` y `en-validacion` con su `toca`.
2. Cruza el `toca` de cada ítem con los `archivos` de cada pantalla.
3. En las pantallas que cruzan, escribe `"item": "BL-NNN"`. Si una pantalla cruza con dos ítems, queda el que la está
   cambiando ahora; si no puedes saberlo, pregunta.
4. Las demás quedan en `null`: sus comentarios irán al agente de ajustes.

Un ítem sin `toca` real no se puede enlazar: corrígelo en el backlog antes de seguir.

## 4. Poner al día el trabajo en vuelo

Las ramas abiertas antes de adoptar Creative Board no traen `creative-board/`. No hay que rehacerlas.

**Lo que el tablero ya hace solo.** Para una rama sin `creative-board/pantallas/`, el visor calcula su carril
comparando las rutas de la rama con las de la base: muestra las rutas que la rama agrega, en estado normal y tamaño
escritorio. Los comentarios sobre ese carril llegan igual al agente de la rama.

**Lo que haces tú, una vez, con cada agente vivo.** Envíale la regla nueva, tal cual:

> Desde ahora, terminar una pantalla incluye su archivo en `creative-board/pantallas/` de tu rama (skill
> `creative-board`, «Si construyes o cambias una pantalla»). Antes de entregar corre el chequeo sobre tu worktree. Si
> tu rama no trae `creative-board/`, sigue `references/primer-uso.md` §4 de esa skill.

Y agrega esa línea a la definición de terminado de todo encargo nuevo. Si la regla queda solo en el chat, la próxima
sesión no la exige: anótala en «Reglas decididas» del perfil.

**Lo que hace el agente cuya rama no trae la carpeta:**

1. Trae la rama principal a la suya, como el proyecto acostumbra (merge o rebase). Con eso recibe `creative-board/`.
2. Crea o edita solo los archivos de las pantallas que **su** rama agrega o cambia.
3. Nunca recrea a mano un archivo de pantalla que ya existe en la principal: chocaría al integrar.
4. Si no puede traer la principal todavía (un conflicto que no le corresponde resolver), lo dice en su informe y
   entrega sin archivos de pantalla.

**Ramas sin agente vivo, o que se integran sin archivos de pantalla.** Después de integrarlas, `CB chequeo` en la
principal lista sus rutas como `ruta-sin-pantalla`: encarga esas pantallas o agrégalas tú, y vuelve a correr
`CB sincronizar`.

## 5. Revisar el mapa en el tablero

1. `CB abrir` y entrégale la dirección a la persona builder.
2. Dile en una línea qué va a ver y qué se espera de ella: la primera ronda es sobre el mapa mismo. «Falta esta
   pantalla», «esta conexión está mal», «estas dos son el mismo flujo».
3. Sus correcciones llegan como comentarios (sobre el lienzo, una pantalla o una conexión) y se atienden con el
   mecanismo normal: `references/creative-board.md` de `orquestar-pb`.
4. Con las correcciones integradas: `CB chequeo` y `CB sincronizar`.

El primer uso termina cuando la persona builder revisó el mapa. Deja una línea en «Reglas decididas» del perfil con
la fecha y con qué alcance partió el mapa (completo, o solo el trabajo en curso).

## Partir de a poco

El mapa no necesita estar completo para servir. Si el producto es grande o la persona quiere empezar ya:

- En el paso 2, encarga solo las pantallas del trabajo en curso: las que cruzan con el `toca` de los ítems abiertos.
- El resto entra a medida que los agentes tocan cada pantalla, por la definición de terminado.
- `CB chequeo` va a listar las demás rutas como `ruta-sin-pantalla` y terminar con código 1. Es lo esperado mientras
  el mapa crece: dilo así en tu reporte, no lo trates como falla ni lo silencies.

## Según el punto de partida

| Punto de partida | Qué cambia |
|---|---|
| Producto nuevo, sin pantallas todavía | Pasos 1 y 2 con el mapa vacío: el visor abre y dice cómo agregar la primera pantalla. Los pasos 3 y 4 no aplican. El paso 5 se hace cuando exista la primera pantalla |
| Producto con pantallas y sin trabajo en vuelo | Los cinco pasos; el 3 y el 4 quedan sin nada que enlazar |
| Producto con ramas abiertas y agentes vivos | Los cinco pasos completos. El paso 2 no espera a que las ramas se integren: el mapa describe la rama principal y cada rama se ve en su carril |
| `backlog/` en otro repo que el código | `creative-board/` va en el repo de código; `--perfil` y `--dir` en cada comando |

## Si algo falla

| Situación | Qué haces |
|---|---|
| La app no levanta con el comando del perfil | No sigas: corrige el comando con la persona responsable. Sin app no hay pantallas vivas |
| El proyecto no puede elegir el puerto, o una rama no puede correr aislada (base de datos propia) | Dilo antes de seguir. La base se ve igual; ese carril se muestra «en construcción», sin pantalla viva |
| Una ruta pide sesión iniciada o datos reales | La pantalla se declara con `reproducible: false` y su nota. No se inventan pasos |
| `CB` termina con código 4 | El mensaje nombra el dato del perfil o el archivo que falta |
| `CB sincronizar` termina con código 3 | Hay errores de formato: `CB chequeo --sin-rutas` los lista |
| La persona builder pide dejarlo a medias | Queda `Activado: sí` con lo que haya. El tablero sirve con el mapa parcial |
