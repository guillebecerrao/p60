# Plan de implementación: el tablero vive en el repo de contexto y toma pantallas de varios repos

> **Temporal.** Este archivo se borra en el mismo commit que termina la implementación. No es parte de la skill.
> Lo que hay que construir está definido en `contrato.md` (formatos, regla de hogar §2.1) e `interfaz.md` (comandos y
> servidor). Este plan dice **qué cambia en el código**, archivo por archivo, en qué orden y con qué pruebas.

## Contenido

1. Punto de partida
2. Reglas del trabajo
3. Pasos, en orden
4. Pruebas nuevas
5. Criterios del ítem → dónde se cumplen
6. Riesgos y cómo se acotan
7. Tamaño y cómo partirlo

## 1. Punto de partida

Lo que ya existe y este plan da por hecho (compruébalo antes de empezar; si algo no está, detente y avisa):

| Pieza | Estado | Dónde |
|---|---|---|
| Visor, intermediario, chequeo, sincronizar | Construido, un solo repo | `scripts/cb.py` |
| Canal: esperar, tomar, responder, mover, puesta al día | Construido | `scripts/cb_canal.py` |
| Ping entre sesiones | **Construido** con el formato de `contrato.md` §10 (`dejar_ping`, `atender_pings`, `pinguear`, `--ping-espera`) | `scripts/cb_canal.py` |
| Comentarios, rondas y copias | Construido | `scripts/cb_comentarios.py` |
| Comentar una pantalla que solo existe en un carril; el pin de un comentario de carril se ve solo en la tarjeta de ese carril | **Construido** | `scripts/cb_comentarios.py`, `scripts/visor/comentarios.js` |
| Carriles; cálculo de pantallas de una rama por archivos (`mapa`) y por rutas (`rutas`) | Construido | `scripts/cb_carriles.py` → `calcular_pantallas` |
| Pulido visual del lienzo | Construido | `scripts/visor/` |
| Orden manual de pantallas | En construcción en otro ítem. Su lugar definitivo es `.local/posiciones.json` y `POST /api/posiciones` (paso 9) | `scripts/cb.py`, `scripts/visor/lienzo.js` |
| Opciones `--dir`, `--perfil`, `--repo` | Construidas; `--repo` no estaba documentada | `cb.py` → `extraer_opciones_globales`, `resolver_contexto` |

Hoy los cuatro scripts suponen lo mismo en cuatro lugares: «el tablero es `creative-board/` del checkout principal del
repo donde estoy y hay un perfil con una sección». El trabajo consiste en sacar ese supuesto a un solo módulo y hacer
que las piezas pregunten por el **hogar** y por el **origen**.

## 2. Reglas del trabajo

1. **El modo de respaldo no cambia.** Un hogar sin `origenes.json` se comporta como hoy. La forma de garantizarlo:
   las pruebas existentes de `scripts/tests/` siguen en verde **sin editarlas**, salvo las que comprueban el
   identificador correlativo (paso 2). Si una prueba existente hay que cambiarla por otra razón, es una señal de que
   se rompió el respaldo: revisa antes de tocarla.
2. **Un origen implícito en vez de dos caminos de código.** El modo de respaldo se implementa como «un hogar con un
   solo origen, `app`, cuyo repo es el del perfil». Las funciones reciben un origen; no hay `if modo == …` salvo en
   los cuatro puntos que el contrato distingue: dónde viven `pantallas/` (§2.4), `sincronizado` (§3), el tope (§8) y
   la clave `base` de `carriles.json` (§8).
3. **Sin dependencias nuevas.** Python 3.9+ de la biblioteca estándar; JavaScript sin compilación.
4. **Cada paso deja las pruebas en verde** y se commitea solo. Los pasos 1 a 5 no tocan el navegador.
5. **No se cambia ningún formato versionado más allá del contrato.** Todo es aditivo; `version` sigue en 1.
6. **Regla de sincronía:** el último commit sube `version` y `last_sync` de `creative-board.spec.md` y de `SKILL.md`,
   marca los criterios cumplidos, y actualiza `VERSION` y `CHANGELOG.md` del repo.

## 3. Pasos, en orden

### Paso 1 — Módulo nuevo `scripts/cb_hogar.py`: hogar, orígenes e identificadores (M)

Archivo nuevo, sin dependencias de los otros scripts (ellos lo importan). Reúne lo que hoy está repartido entre
`cb.py` (`checkout_principal`, `resolver_contexto`, `leer_perfil`) y `cb_canal.py` (`checkout_principal`, `seccion`,
`datos_seccion`, `leer_perfil`, `Ctx`).

| Función o clase | Qué hace | De dónde sale |
|---|---|---|
| `class ErrorHogar(Exception)` con `codigo` y `mensaje` | Error propio; cada script lo convierte al suyo (`CbError`, `Fallo`, `Rechazo`) | nuevo |
| `checkout_principal(base)` y `raiz_checkout(base)` | Primero de `git worktree list --porcelain`; y `git rev-parse --show-toplevel` | mover desde `cb.py`; el segundo es nuevo |
| `contexto_del_perfil(ruta)` | Lee `contexto:` del frontmatter (`contrato.md` §9): hasta `#`, sin comillas ni espacios. `None` si vacío o ausente | nuevo |
| `secciones_perfil(ruta)` | Devuelve `{id_origen: datos}` con todas las secciones: la principal `## Creative Board` (id = clave `Origen`, por defecto `app`) y cada `## Creative Board: <id>`. `datos` tiene la forma que hoy devuelve `cb.py` → `leer_perfil`, más `origen`, `puerto` y `rama` (de «Repo y verificación»). Las secciones adicionales heredan `activado` de la principal | generalizar `cb.py` → `leer_perfil` (se conserva su lógica línea por línea, incluida «Analítica a bloquear») |
| `resolver_hogar(cwd, dir=None, perfil=None, repo=None)` | Aplica `contrato.md` §2.1 en su orden exacto y devuelve un `Hogar`. Código 4 con la ruta que falta. Caso especial: perfil con `contexto:` y `p60/creative-board/` inexistente pero `creative-board/` presente en el repo de código → código 4 con el mensaje de mudanza | reemplaza `cb.py` → `resolver_contexto` y `cb_canal.py` → `Ctx.__init__` |
| `class Hogar` | `dir`, `local`, `modo` (`contexto` \| `respaldo`: según exista `origenes.json`), `repo_contexto`, `repo_invocante`, `perfil_invocante`, `origenes` (dict ordenado id → `Origen`), `atiende` (lista) | nuevo |
| `class Origen` | `id`, `nombre`, `tipo` (`app` \| `prototipos`), `repo` (checkout principal), `perfil_ruta`, `datos` (su sección), `rama`, `backlog` (carpeta junto al perfil), `estado` (`listo` \| `sin-repo`), `motivo` | nuevo |
| `cargar_origenes(hogar)` | Respaldo: un solo `Origen` `app` con el repo y la sección del perfil invocante. Contexto: lee y valida `origenes.json` (§11), resuelve cada repo (`.local/origenes.json` → `repos[id]`, si no `repo` relativo a la raíz del repo de contexto), su perfil y su sección; agrega el implícito `contexto`. Un origen que no resuelve queda `sin-repo` con motivo; no lanza | nuevo |
| `registrar_repo_local(hogar)` | Si el comando corre desde un repo cuyo perfil declara un origen y ese repo no es el que resuelve `origenes.json`, escribe la ruta real en `.local/origenes.json` (escritura atómica) | nuevo |
| `que_atiende(hogar, opcion_origen)` | La tabla «Qué atiende cada sesión» de `interfaz.md` §1. Devuelve una lista de ids; `None` dentro de la lista nombra los comentarios sin origen; en respaldo devuelve `None` (todo). Código 4 si el perfil declara un origen que `origenes.json` no tiene | nuevo |
| `origen_de_pantalla(p, hogar)` | `origen.de` con los valores por defecto de `contrato.md` §4 | nuevo |
| `origen_de_comentario(c, pantallas, hogar)` | `c["origen"]` si está; si no, el de la pantalla del ancla; `None` para `lienzo` | nuevo |
| `trabajo_de(valor)` | Deduce `<épica>/<feature>` o `validate:<oportunidad>/<idea>` de la ruta de un prototipo; `None` si no calza | nuevo |
| `estado_tablero(hogar)` | `{rama, commit, sucio}` del checkout del hogar, con `sucio` limitado a la carpeta del hogar; `None` en respaldo | nuevo |
| `nuevo_id(prefijo)` | `CB-xxxx-xxxx` / `R-xxxx-xxxx` con `secrets.choice` sobre el alfabeto de §1 | nuevo |
| `ID_CB`, `ID_R`, `ARCHIVO_CB`, `ARCHIVO_R` | Expresiones que aceptan el formato nuevo **y** el anterior (`CB-\d{4,}`, `R-\d{3,}`) | reemplazan las de los tres scripts |

Se reutiliza tal cual: la lectura de líneas del perfil, `git()` y las escrituras atómicas de `cb.py`.

### Paso 2 — Identificadores al azar (S)

| Archivo | Cambio |
|---|---|
| `cb_comentarios.py` | `Comentarios.crear` y `Comentarios.enviar_ronda`: el bucle `_siguiente` + `"CB-%04d"` pasa a `cb_hogar.nuevo_id` con reintento si `_escribir_exclusivo` devuelve falso. Se borra `_siguiente`. `CB_RE`, `CB_ARCHIVO_RE`, `R_ARCHIVO_RE` → las de `cb_hogar` |
| `cb.py` | `CB_RE`, `RONDA_RE` → las de `cb_hogar` (las usan `validar_comentario`, `validar_ronda`, `validar_pantalla` en `retirada.comentario`) |
| `cb_canal.py` | `ID_CB`, `NOMBRE_CB`, `NOMBRE_R` → las de `cb_hogar`. `envios` ordena las rondas por `enviada`, no por identificador (`sorted(por_ronda)` hoy supone correlativo) |
| `visor/*.js` | Buscar cualquier expresión o comparación que suponga dígitos (`CB-\d`, `parseInt`) o que ordene comentarios por `id`; ordenar por `creado` |
| `tests/` | Las pruebas que esperan `CB-0001` o `R-001` como identificador **creado** pasan a comprobar la expresión. Las que **leen** archivos escritos a mano con el formato anterior se quedan como están: son la prueba de compatibilidad |

### Paso 3 — `cb.py`: contexto, validación y los comandos propios (M)

| Función | Cambio |
|---|---|
| `class Contexto`, `resolver_contexto` | `Contexto` envuelve un `Hogar`: conserva `ctx.dir`, `ctx.local`, `ctx.repo` y `ctx.perfil` (los del repo invocante, para no tocar a quien los usa) y agrega `ctx.hogar`. `resolver_contexto` llama a `cb_hogar.resolver_hogar`, `cargar_origenes` y `registrar_repo_local` |
| `leer_perfil` | Queda como envoltorio: devuelve la sección principal de `cb_hogar.secciones_perfil`. Mismo resultado que hoy |
| `requerir_activado` | Respaldo: igual. Contexto: exige `origenes.json` y `mapa.json`; el perfil solo se exige si el comando corre desde un repo de código (`contrato.md` §9, «Qué significa activado») |
| `requerir_carpeta` | Mensaje distinto si falta `origenes.json` en un hogar bajo `p60/` |
| `validar_mapa` | Acepta `sincronizado_origenes` (objeto id → `{commit, fecha}`); en un hogar en contexto, `sincronizado` debe ser `null` |
| `validar_pantalla` | Nuevo parámetro `origenes` (ids válidos): valida `origen.de` y `trabajo`. Sin el parámetro se comporta como hoy |
| `validar_comentario` | Valida `origen`, `trabajo` y `contexto.tablero_rama` cuando están |
| Nueva `validar_origenes` | `origenes.json` según §11: ids únicos, `contexto` reservado, `tipo`, `repo` |
| `listar_rutas(perfil, carpeta_app)` | Sin cambios; se llama una vez por origen con su sección y su checkout |
| `hacer_chequeo` | Recibe el hogar. Formato: todo el hogar, más `origenes.json`. Rutas: por cada origen atendido, contra su base. `pantalla-sin-ruta` en contexto solo si la ruta no está en la base ni en ningún worktree del origen (reutiliza `cb_carriles.listar_worktrees`). `prototipo-sin-archivo` busca en el repo del origen. Hallazgo nuevo `origen` (aviso). Con `--worktree` en contexto: identifica el origen por el repo del worktree y compara sus rutas con las pantallas del hogar |
| `cmd_chequeo` | Los avisos que no cambian el código pasan a ser `copia-ausente` y `origen`. Opción `--origen` |
| `cmd_sincronizar` | Respaldo: igual. Contexto: opción `--origen`; escribe `sincronizado_origenes[id]`; el commit por defecto es el de la rama principal del repo de ese origen (para `contexto`, `HEAD` del hogar). Código 2 si atiende varios y no se dice cuál |
| Nueva `cmd_hogar` | El comando `hogar` de `interfaz.md` §2. No exige activación |
| `construir_parser`, `extraer_opciones_globales` | Subcomando `hogar`; opción global `--origen` (repetible) |
| `cmd_abrir` | El proceso `_servir` recibe `--dir` con el hogar ya resuelto, como hoy; nada más cambia. `visor_vivo` ya compara por carpeta: un `abrir` desde otro repo reutiliza el mismo visor |

### Paso 4 — `cb_canal.py`: cada sesión recibe lo suyo (M)

El ping no se toca. Cuida de no reescribir `dejar_ping`, `atender_pings`, `pinguear` ni `_latido_fresco`.

| Función | Cambio |
|---|---|
| `class Ctx` | Usa `cb_hogar.resolver_hogar` en vez de resolver por su cuenta. Agrega `ctx.hogar` y `ctx.atiende`. Se borran `checkout_principal`, `seccion`, `datos_seccion` y `leer_perfil` locales (o quedan como envoltorios si alguna prueba los llama) |
| `_globales` | Agrega `--origen` y `--repo` |
| `latido(cb, por)` | Nuevo parámetro opcional `atiende`: lo escribe en el archivo de señal de vida. `atender_pings` lo conserva al renovar |
| Nueva `le_toca(c, ctx, pants)` | `True` si `origen_de_comentario` está en `ctx.atiende` (o si `ctx.atiende` es `None`) |
| `envios`, `cmd_esperar`, `cmd_pendientes`, `_grupos_extra` | Filtran con `le_toca`. Una ronda se entrega con los comentarios que le tocan a la sesión; si no le toca ninguno, no aparece. `cmd_pendientes` agrega la línea `otros destinos` |
| `resumen`, `linea`, `json_envios` | Agregan `origen` y `trabajo`; la línea de texto lleva el origen solo en un hogar en contexto, para no cambiar la salida del respaldo |
| `cmd_tomar` | Antes de tomar: si no `le_toca`, código 3 con el destino. Opción `--trabajo`; `--item` y `--trabajo` se excluyen según el destino (código 2) |
| `cmd_ver` | Agrega origen, `repo_origen` y `trabajo`; si `contexto.copia` apunta a un archivo que no existe, lo dice y `copia_absoluta` es `null`. Código 4 con la rama del tablero si el comentario no existe |
| `estado_mapa(ctx, pants, hasta)` | Recibe el origen: filtra `pants` por origen, lee `sincronizado_origenes[id]` en contexto, y corre `git` en el repo del origen. Hoy usa `ctx.repo` y `sincronizado` |
| `vigencia_nueva`, `cmd_puesta_al_dia` | `cambiados_desde` se calcula por origen, en su repo. Bloque 1: filtra con `le_toca` y agrega la rama del tablero y `otros_destinos` (con las sesiones vivas que los atienden, leyendo `atiende` de las señales de vida). Bloque 2: uno por origen atendido; JSON `mapas`, y `mapa` cuando atiende uno solo. Bloque 3: sin cambios de lógica |
| `expandir_commit` | Resuelve el commit en el repo del origen del comentario, no en `ctx.repo` |

### Paso 5 — `cb_comentarios.py`: el comentario nace con su origen (S)

| Función | Cambio |
|---|---|
| `class Comentarios.__init__` | Recibe el hogar (o una función `origen_de(pantalla_id)` que entrega el `Origen`), en vez de un único `repo` y `rama` |
| `Comentarios.crear` | Fija `origen` (con `cb_hogar.origen_de_comentario`), `trabajo` (de la pantalla, o deducido) y `contexto.tablero_rama`. `_contexto_git` corre en el checkout que mostraba la pantalla: el worktree del carril, o el principal del repo **del origen** |
| `Comentarios._contexto_git` | Recibe el repo. El `exclude` de la carpeta del tablero solo aplica cuando el hogar está dentro de ese repo |
| `Comentarios._fuente`/`_campos_elemento` | `fuente.archivo` se valida relativo al repo del origen |
| `Comentarios.autor`, `_responsable` | Con un hogar en contexto y sin perfil: `git config user.name` del repo de contexto; si no hay, `builder` |
| `_servicio(h)` | Construye el servicio con el hogar del visor |

No cambia: copias, acciones del builder, rondas (salvo el identificador), vigencia, candado.

### Paso 6 — `cb.py`: el visor sirve varios orígenes (L)

Hoy `class Visor` tiene **una** base (`self.base`, `self.proc_base`, `self.inter_base`, `self.salida_base`) y **un**
intermediario de prototipos (`self.inter_proto`).

| Función | Cambio |
|---|---|
| Nueva `class Base` | Lo que hoy son los atributos sueltos de la base: estado, proceso, intermediario, salida. Una instancia por origen de tipo app. `_levantar_base`, `_leer_salida`, `_ultimas_lineas`, `_vigilar_base` y `_cambiar_base` pasan a ser sus métodos, casi sin cambios: usan la sección y el repo de **su** origen, y el «Puerto» fijo si lo declara (ocupado → `error`) |
| `Visor.__init__`, `arrancar`, `parar` | `self.bases = {id: Base}`. Al arrancar levanta las bases en el orden de `origenes.json` hasta el tope; un origen `sin-repo` no se levanta. `self.base` se conserva como alias de la base de `app` en respaldo |
| `Visor.intermediario_prototipos` | Pasa a `intermediario_prototipos(origen_id)`: uno por origen, con raíz en el repo de ese origen |
| `class Bloqueador` | Una instancia por origen (la analítica es de cada perfil) |
| `class Intermediario`, `ManejadorIntermediario` | Sin cambios de lógica: cada instancia ya sirve un destino. Reciben el bloqueador de su origen |
| `Visor.commit_actual` | Pasa a `commit_de(origen_id)`; `commit_actual()` queda para el único origen del respaldo |
| `Visor.estado` | Agrega `hogar`, `tablero`, `origenes`, `perfiles`, `destinos` y `posiciones` (`interfaz.md` §3). Valida cada pantalla con los ids de origen. En respaldo, `perfil` y `commit` como hoy |
| `Visor._pantallas_cambiadas`, `leer_visita`, `actualizar_visita` | Por origen: `ultima_visita.commits` |
| `Visor._guardar_carriles` | Escribe `bases` siempre y `base` solo en respaldo |
| `Visor._instantanea`, `_vigilar` | Vigilan también `origenes.json` y la rama del hogar: al cambiar emiten `cambio` con `tipo: origen` o `tipo: tablero` |
| Rutas nuevas | `POST /api/origenes/<id>/abrir` y `/cerrar`; `POST /api/posiciones` (paso 9) |
| Tope | Función única `tope(hogar)`: `tope_servidores` de `origenes.json` (por defecto 2 + apps) en contexto; la del perfil en respaldo |

### Paso 7 — `cb_carriles.py`: carriles por origen (M)

| Función | Cambio |
|---|---|
| `derivar_carriles(repo, dir_backlog, raices)` | Sin cambios. Se llama una vez por origen de tipo app, con su repo y su `backlog`. Cada carril recibe `origen` |
| `calcular_pantallas(…)` | Nuevo parámetro `origen`. En un hogar en contexto fuerza el camino `rutas` (no mirar `pantallas/` del worktree: con `contexto: .` el worktree trae una copia vieja del hogar). En el camino `rutas`, antes de crear una pantalla provisoria con `_sintetica`, busca en las pantallas del hogar una del mismo origen cuya ruta calce (`ruta_coincide`) y usa esa. `cambia` filtra las pantallas por origen |
| `_sintetica` | La pantalla provisoria lleva `origen.de` |
| `class Carriles` | `self.rutas_base` pasa a ser por origen. `refrescar` recorre los orígenes. `_levantar` usa la sección del origen del carril. `_buscar(ident)` recibe también el origen. La clave interna sigue siendo la ruta del worktree, que es única |
| `_base_ocupa`, `_soltar`, tope | Cuentan todas las bases; una base solo cede ante otra base abierta a mano |
| `_ruta_abrir`, `_ruta_cerrar` | Leen `origen` del cuerpo; sin cuerpo, `app` |
| `lista()` | Cada carril lleva `origen` |

### Paso 8 — `scripts/visor/`: el lienzo con varios orígenes (M)

| Archivo | Cambio |
|---|---|
| `lienzo.js` | `servidorBase()` pasa a `servidorDe(origen)` leyendo `estado.carriles.bases`; hay tres usos (cerca de las líneas 194, 203 y 574). La elección de intermediario de una ficha usa el origen de la pantalla; los prototipos, el intermediario de su origen (`estado.origenes[…].intermediario`). Cada tarjeta muestra el nombre de su origen. Tarjetas nuevas: «sin ruta», «prototipo sin archivo» y origen `sin-repo` con su motivo. Cabecera: rama del tablero y un chip por origen (hoy hay un solo `chip-app`). Al recibir `cambio` con `tipo: tablero`, recarga y avisa. La agrupación por `p.origen.tipo + ':' + p.origen.valor` (cerca de la línea 123) incluye `origen.de` |
| `carriles.js` | Las bandas de carril se agrupan por origen; `estado.carriles.base.servidor` → `bases[origen]`; `estado.perfil.tope` → el tope del hogar. Las llamadas a abrir y cerrar envían `origen` |
| `comentarios.js` | Bandeja: muestra el destino de cada comentario y, por destino, cuántos esperan y si alguien lo atiende (`estado.destinos`). No ordenar por `id`. El comportamiento de comentarios y pines en carriles ya construido no se toca |
| `pantalla.js`, `pantalla_comentarios.js` | Sin cambios: corren dentro de cada pantalla y no saben de orígenes |

### Paso 9 — Posiciones (S, si el ítem de orden manual ya está integrado; si no, coordinar)

El contrato (`contrato.md` §10) fija el lugar y el formato. Si el ítem de orden manual ya guardó las posiciones en
otro archivo o con otra forma, este paso lo lleva a su lugar; si coincide, solo se comprueba.

- `cb.py`: `Visor.leer_posiciones` y `Visor.guardar_posiciones(cuerpo)` (mezcla por clave, escritura atómica, un
  candado propio en memoria), ruta `POST /api/posiciones`, `posiciones` en `GET /api/estado`, evento `cambio` con
  `tipo: posiciones`.
- `lienzo.js`: el layout aplica las reglas 2 a 6 de §10.
- Comprobar con una búsqueda que ningún comando de `cb.py`, `cb_canal.py` ni `hacer_chequeo` nombra `posiciones`.

### Paso 10 — Lo que rodea al código (S)

| Archivo | Cambio |
|---|---|
| `skills/orquestar-pb/templates/perfil.md` | En la sección «Creative Board»: claves `Origen` y `Puerto`, y una línea sobre `## Creative Board: <id>`. Sube la spec de `orquestar-pb` |
| `templates/context-repo/es/README.md` y `CLAUDE.md` (y `en`, `pt` si existen) | `p60/creative-board/` en el árbol y en «Dónde va cada cosa», como zona libre que escribe Creative Board. Es zona caliente del perfil del proyecto: commit propio, con su spec de template |
| `tools/p60` (solo leer) | Comprobar que `p60 lint` en un producto no objeta una carpeta `p60/creative-board/` con JSON, y que `p60 update` no la toca. Si objeta, es un cambio de `tools/p60` de riesgo alto: detente y avisa |
| `skills/creative-board/README.md` | Agregar `scripts/cb_hogar.py` a «Qué trae» |
| `references/interfaz.md` §5 | Agregar `cb_hogar.py` a la tabla de piezas, si su reparto final difiere del escrito |
| `references/plan-bl-014.md` | Se borra. Quitar su fila de la tabla de referencias de la spec |
| `creative-board.spec.md`, `SKILL.md`, `VERSION`, `CHANGELOG.md` | Regla de sincronía y versión |

### Paso 11 — Verificación en navegador

Sobre un producto con repo de contexto y al menos un repo de código (el perfil del proyecto dice cuál):

1. Mudar o crear el hogar con `references/primer-uso.md`.
2. Un flujo con un prototipo y pantallas de la app; un carril abierto.
3. Un comentario sobre el prototipo y otro sobre la app, con dos `esperar` en curso (uno `ctx-…` en el repo de
   contexto, uno `orq-…` en el repo de código): cada uno despierta solo con el suyo.
4. Dos ramas del repo de contexto con comentarios y pantallas, mergeadas sin conflicto.
5. Capturas de cada punto, como en los ítems anteriores.

## 4. Pruebas nuevas

Todas con `unittest`, repos git temporales creados en `setUp`, como las existentes. Las clases `Base` y `Escenario` de
las pruebas actuales se reutilizan; conviene un ayudante nuevo que arme «un repo de contexto y dos repos de código».

| Archivo | Clase | Comprueba |
|---|---|---|
| `tests/test_hogar.py` (nuevo) | `TestReglaDeHogar` | Las tres topologías de `contrato.md` §2.1 resuelven al hogar correcto desde: la raíz del repo de código, un worktree suyo y el repo de contexto. `--dir` manda. `contexto:` con ruta inexistente → código 4 y **no** se crea ni se usa `creative-board/`. Perfil con `contexto:` y tablero viejo en el repo de código → código 4 con el mensaje de mudanza. Sin perfil y sin `p60/creative-board/` → código 4 |
| | `TestPerfil` | `contexto_del_perfil` con comentario, comillas y vacío. `secciones_perfil`: principal con y sin `Origen`, sección adicional, `Puerto`, `Activado: no` |
| | `TestOrigenes` | `origenes.json` válido e inválido (id repetido, `contexto` declarado). Origen `sin-repo` por repo ausente, por perfil sin sección y por `Activado: no`. `.local/origenes.json` tiene prioridad. Autorregistro al correr desde un repo movido. Lista vacía (solo prototipos) |
| | `TestAtiende` | Las cuatro filas de «Qué atiende cada sesión» y `--origen` (`contexto`, `todos`, repetido). Perfil que declara un origen ausente → código 4 |
| | `TestIdentificadores` | `nuevo_id` cumple la expresión; 10 000 seguidos sin repetir; las expresiones aceptan `CB-0007` y `R-003` |
| `tests/test_canal.py` | `TestRuteo` (nueva) | Comentario de `web` despierta al `esperar` de `web` y no al de `panel` ni al de contexto; el de un prototipo, solo al de contexto; uno de `lienzo`, a contexto. `tomar` de otro destino → código 3. `--trabajo` e `--item` cruzados → código 2. Ronda mixta: cada sesión ve su parte. Con `contexto: .` una sesión ve todo. `pendientes` lista otros destinos |
| | `TestRespaldo` (nueva) | Un hogar sin `origenes.json` con archivos de formato anterior (`CB-0007`, sin `origen`) se espera, se toma y se responde igual que antes; la salida de texto no cambia |
| | `TestPuestaAlDia` (ampliar) | `sincronizado_origenes` por origen; `git` corre en el repo del origen; `otros_destinos` con `atendido_por`. Las pruebas del ping existentes siguen en verde |
| `tests/test_comentarios.py` | `TestCrear` (ampliar) | El comentario nace con `origen`, `trabajo` y `tablero_rama`; `contexto.rama` y `commit` son los del repo del origen; identificador al azar; dos servicios creando a la vez no chocan |
| | `TestRamas` (nueva) | Dos ramas del repo de contexto crean comentarios, pantallas y una ronda cada una; `git merge` termina sin conflicto; `hacer_chequeo` sin hallazgos de `formato`. Un archivo con marcas de conflicto → `formato` |
| `tests/test_carriles.py` | `TestVariosOrigenes` (nueva) | Carriles derivados de los worktrees de dos repos, cada uno con su `origen`; dos carriles con el mismo `BL-NNN` en repos distintos no se confunden. En contexto, `calcular_pantallas` usa la pantalla declarada en el hogar cuando su ruta está solo en el carril, y una provisoria cuando nadie la declaró. Con `contexto: .`, ignora la copia de `pantallas/` del worktree. Tope compartido; una base no se apaga por un carril |
| `tests/test_visor.py` (nuevo, si no existe uno equivalente) | `TestEstado` | `GET /api/estado` con dos orígenes: `origenes`, `bases`, `tablero`, `destinos`. `POST /api/posiciones`: mezcla por clave, `quitar`, `quitar_todo`, y origen ajeno → 403. Ningún comando de `cb.py` cambia la fecha de modificación de `posiciones.json` |
| `tests/` existentes | — | En verde sin editar, salvo las aserciones del identificador creado (paso 2) |

## 5. Criterios del ítem → dónde se cumplen

| Criterio del ítem | Pasos | Prueba |
|---|---|---|
| Regla de hogar: con `contexto:` en el repo de contexto, sin él en el repo de código; escrita en contrato, skill y primer uso | 1, 3, 4 | `TestReglaDeHogar`; los documentos ya la citan |
| Varios orígenes declarados (repo, comando, puerto, rutas); las pantallas dicen su origen; un flujo cruza orígenes | 1, 3, 6, 8 | `TestOrigenes`, `TestEstado`, paso 11.2 |
| Ruteo por origen: prototipo → contexto; app → orquestador de su repo | 4, 5 | `TestRuteo`, `TestCrear`, paso 11.3 |
| Los carriles siguen funcionando, derivados de los worktrees de cada repo de origen | 7, 8 | `TestVariosOrigenes`, pruebas existentes de carriles |
| Ramas en el repo de contexto: cambios por persona, merge, reversibles; identificadores sin choques | 2, 5 | `TestIdentificadores`, `TestRamas`, paso 11.4 |
| Lo ya construido sigue como modo de respaldo; pruebas en verde; ADR-004 actualizado | regla 1, todos | `TestRespaldo` y las pruebas existentes; ADR-004 ya reescrito |
| Verificado en navegador sobre un producto con contexto y código | 11 | capturas |

## 6. Riesgos y cómo se acotan

| Riesgo | Cómo se acota |
|---|---|
| Romper el modo de respaldo al generalizar | Regla 1: las pruebas existentes no se editan. `TestRespaldo` fija la salida de texto |
| El paso 6 es el más grande y toca el proceso del visor | Extraer `class Base` primero, sin cambiar comportamiento y con las pruebas en verde; recién después crear más de una |
| Choque con el trabajo en curso en `visor/` y `cb_comentarios.py` | Partir de la rama de integración ya actualizada. Los pasos 1 a 4 no tocan esos archivos |
| `cb.py hogar` y la resolución corren en cada comando: costo de `git` | `resolver_hogar` hace a lo más dos llamadas a `git`; `cargar_origenes` es perezoso (solo quien necesita orígenes los resuelve) |
| Con `contexto: .`, cada worktree de código trae una copia vieja de `p60/creative-board/` | Nunca se lee: el hogar es siempre el del checkout principal (paso 7, `calcular_pantallas`) |
| Agentes escribiendo `pantallas/` en el repo de contexto a la vez | Un archivo por pantalla y escritura atómica. Nadie escribe `mapa.json` salvo quien conduce el tablero |
| Rutas absolutas o nombres reales en los ejemplos y pruebas | Las pruebas usan carpetas temporales; el producto de ejemplo es el del contrato |

## 7. Tamaño y cómo partirlo

Estimación: **L**. Unas 1 300 a 1 600 líneas de código nuevas o cambiadas y unas 900 a 1 100 de pruebas.

| Entrega | Pasos | Tamaño | Se puede validar sin navegador |
|---|---|---|---|
| A. Hogar, identificadores y canal | 1, 2, 3, 4, 5 | M–L (≈ 800 líneas más pruebas) | Sí: es donde se cumple el ruteo y las ramas |
| B. Visor y carriles con varios orígenes | 6, 7, 8 | L (≈ 700 líneas más pruebas) | En parte: `TestEstado` y `TestVariosOrigenes`; el resto, en navegador |
| C. Posiciones en su lugar, templates, versión y verificación | 9, 10, 11 | S–M | No |

Recomendación: tres trabajadores en serie (A → B → C), no en paralelo: B depende de `cb_hogar.py` y los tres tocan
`cb.py`. A deja el modo de respaldo intacto y ya se puede integrar sola: con A sin B, un hogar en contexto funciona
para el canal y el visor todavía no lo abre (`cb.py abrir` debe decirlo con código 4 hasta que B esté).
