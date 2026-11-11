# Changelog

Versiones del framework P60. Cada versión es un tag `vX.Y.Z` en GitHub; `install.sh` instala el último release y `p60 update` lleva cada producto a la versión del CLI instalado.

## Sin publicar

Cambios integrados que todavía no tienen versión ni tag. No llegan con `install.sh` ni con `p60 self-update`.

## v2.5.0 — 2026-11-10

**Creative Board** (skill nueva, en `draft`): un tablero local donde ves las pantallas reales de tu producto como flujos conectados, comentas sobre lo que ves y esos comentarios llegan a los agentes que construyen con `orquestar-pb`. Es una apuesta: se probó en un producto real chico y falta uno con flujos complejos.

- **Creative Board: comentarios numerados y «No está bien» junto a Verificar** (BL-035, BL-040): la bandeja, los pines, el panel del hilo y la lista de la rama muestran un número corto del tablero («#1», «#2»…) por fecha de creación, derivado al vuelo; el código CB-… queda en el tooltip y sigue siendo la referencia de agentes y CLI. En un comentario «resuelto · te toca», «No está bien» va al lado de «✓ Verificar»: enfoca la caja de respuesta y exige decir qué falta; al enviar reabre el comentario y vuelve al agente.
- **Creative Board: el pin del comentario también se ve en la rama que lo atendió** (BL-034): un comentario de un carril (contrato §8.2) se dibuja además sobre la pantalla equivalente de la tarjeta de la rama, con marca «atendido» y su estado; anclado al elemento si existe ahí, o en la posición guardada con estilo aproximado; el clic abre su hilo. Es el mismo comentario, no se duplica.
- **Creative Board: la burbuja «💬 N» de la cabecera muestra los comentarios de la pantalla**: abre la bandeja filtrada por esa pantalla y tamaño, con «+ Comentar esta pantalla» aparte; sin comentarios sigue comentando, con el tooltip «Comentar pantalla».
- **Creative Board: «Ir a la pantalla» lleva a donde están los cambios** (BL-036): si el comentario es de un carril visible, el panel ofrece «Ver en la rama» (pantalla del carril) y «Ver donde se comentó»; ambos desplazan la pantalla hasta el elemento anclado (o la posición guardada) y hacen pulsar el pin.
- **Creative Board: scroll en pareja** (BL-037): al desplazar una pantalla en «Vista», su hermana de otro tamaño (mismo carril) se desplaza a la parte equivalente, por el elemento con `id` en el borde superior o, sin él, por proporción; en ambos sentidos, sin bucles, no aplica a «Página completa» y se apaga con el botón «Scroll en pareja» de la barra. Requiere reiniciar el servidor (`cb.py`).
- **Creative Board: interruptor de encendido, «Aprobar» aparte y comentarios de la rama** (BL-033, BL-030): la cabecera de un carril muestra el servidor como interruptor (apagado, levantando, vivo, error con «Reintentar»), separa «Aprobar» como decisión con confirmación y cuenta los comentarios de la rama con su lista; un comentario es de un carril por su campo `carril` o por un commit de su hilo que está en la rama y no en la base (contrato §8.2).
- **Creative Board: las pantallas se usan directo, sin «Usar»** (BL-031, retrabajo): una pantalla encendida recibe mouse, teclado y rueda sin activarla; la rueda sobre una pantalla en «Vista» desplaza solo la pantalla (también al final) y sobre una de «Página completa» mueve el lienzo; Espacio + arrastrar mueve el lienzo sobre una pantalla. Quita el botón «Usar»/«Soltar» y el doble clic. Las pantallas se mueven por su cabecera. En el tope o el final de una pantalla la rueda se frena a mano (Safari no respeta `overscroll-behavior`).
- **Creative Board: scroll excluyente y carriles con «Encender»/«Apagar»** (BL-031, BL-032): con el mouse sobre una pantalla en uso solo se mueve la pantalla, también al llegar a su final; y los botones del carril dicen «Encender»/«Apagar» con una ayuda que avisa que la app consume memoria en tu máquina.
- **Creative Board: la flecha nace de su disparador** (BL-029): la flecha de una transición sale del botón o enlace que la dispara (`desde.selector`) y, al pasar el mouse, lo resalta con su texto. Sin `desde` sale del borde con la etiqueta «automática»; si el elemento no se encuentra, del borde con un aviso discreto.
- **Skill nueva `creative-board`** (Build, `scope: global`, en `draft`): un tablero local en el navegador donde ves las pantallas reales de tu producto como flujos conectados y dejas comentarios anclados a lo que ves. Los comentarios llegan a los agentes a través de `orquestar-pb`, por dos caminos: `ahora` para un ajuste acotado y `ronda` para lo grande. Cada comentario guarda el elemento, una copia de la pantalla y el commit. El tablero también muestra las pantallas de cada rama en construcción. El estado vive en archivos del tablero: `p60/creative-board/` del repo de contexto o, sin repo de contexto, `creative-board/` junto a `backlog/`. Sin dependencias: Python 3 de la biblioteca estándar. Es una apuesta: falta probarla en un producto real antes de publicarla.
- **Opcional y con primer uso para productos en marcha:** `orquestar-pb` (2.2) la ofrece una sola vez y anota la respuesta en `backlog/PERFIL.md`; sin esa sección no cambia nada. El primer uso reconoce cómo se levanta la app, arma el primer mapa, lo enlaza con el backlog y pone al día las ramas abiertas sin rehacerlas. El mapa puede partir solo con las pantallas del trabajo en curso.
- **El mapa se mantiene al terminar:** quien crea o cambia una pantalla actualiza su archivo en `creative-board/pantallas/`; `cb.py chequeo` compara el mapa con las rutas reales y avisa de lo que falta.
- **ADR-004** (propuesto): estado en archivos en el hogar del tablero (`p60/creative-board/` con repo de contexto), pantallas vivas a través de un intermediario local, el orquestador como único canal hacia los agentes y skill global con sus scripts dentro.
- `.gitignore` del repo ignora `__pycache__/`.
- **Creative Board al producto, no a un repo** (BL-014): con repo de contexto el tablero vive en `p60/creative-board/` y junta prototipos del contexto y pantallas de una o más apps de uno o más repos (`origenes.json`); cada comentario llega a quien corresponde según el origen de su pantalla (orquestador del repo de esa app, o sesión de contexto); los identificadores de comentarios y rondas son al azar para que dos ramas no choquen; los carriles se derivan de los worktrees de cada repo; `cb.py hogar` dice dónde vive el tablero. Sin repo de contexto sigue funcionando como antes. `orquestar-pb` 2.4: claves `Origen` y `Puerto` en el perfil.
- **Orden manual de pantallas** (BL-010): arrastras una pantalla desde su cabecera y su lugar se recuerda; una pantalla nueva aparece junto a su flujo sin mover las que acomodaste; las conexiones la siguen y puedes volver al orden automático, de todo el tablero o de un flujo. Las posiciones son del equipo: `posiciones.json` en el hogar del tablero, versionado (una entrada por línea para que dos ramas se integren sin choques), y solo lo escribe el visor. Un comentario hecho en una rama deja un indicador «N comentarios en <rama>» en la tarjeta de la base de esa pantalla.
- **Arreglos de la revisión independiente de Creative Board** (BL-018): una app que tarda más que «Espera de arranque» se recupera sola en vez de quedar en error; reintentar una base en error o cerrar mientras arranca ya no deja servidores huérfanos; un comentario ilegible (conflicto de merge, versión mayor) se salta con aviso y no detiene `pendientes` ni `esperar`; `ver` valida `ancla.pantalla` y `contexto.copia`, igual que los enlaces del visor; `cb.py abrir` crea o completa el `.gitignore` del hogar y `chequeo` avisa si falta.
- **Creative Board: moverse con el trackpad** (BL-019): dos dedos desplazan la vista en cualquier dirección y la pinza acerca hacia el cursor, también sobre una pantalla en uso, sin que el navegador agrande la página ni vuelva atrás; en Safari la pinza llega como gesto y hace lo mismo. El doble clic para usar una pantalla vuelve a funcionar con un mouse real.
- **Creative Board: mover una pantalla es evidente** (BL-024): arrastras la pantalla entera, no solo su cabecera; el cursor, un asa, el contorno al pasar y una pista en la primera visita dicen que se puede mover. Las pantallas de un carril no se mueven y lo dicen al intentarlo. Corregido: al soltarla, la pantalla ya no salta al final de la fila, fuera de la vista. Teclas V (seleccionar) y H (mano); la barra espaciadora mueve la vista mientras dura.
- **La persona responde en el hilo y aprueba un carril** (BL-020 y BL-021, de la primera prueba): en el detalle de un comentario hay una caja de respuesta mientras no esté cerrado; la respuesta llega al orquestador por `esperar` (una sola vez, con el hilo) para que se la pase al agente, y en un comentario `resuelto` lo reabre. En la cabecera de cada carril, «Aprobar» pide al orquestador integrar la rama: el tablero no ejecuta git, la solicitud viaja por el canal (`aprobaciones`, `tomar-aprobacion`, `resolver-aprobacion`) y aprobar integra a la rama principal en local, sin desplegar ni hacer push.
- **Producto de ejemplo con guía para Creative Board** (BL-025): `python3 skills/creative-board/scripts/cb_demo.py` arma en una carpeta temporal «Plato Listo», una app de maqueta para pedir comida (blanco y negro, sin imágenes), con su tablero ya armado: tres flujos, casos de borde por URL, comentarios en cada estado, un carril con una pantalla cambiada y una nueva, y la guía «Empieza aquí», ocho láminas dentro del lienzo que explican el flujo de trabajo. No toca ningún repo de la persona.
- **Creative Board: barra de herramientas flotante** (BL-022): abajo y al centro, con los modos Seleccionar (V), Mover la vista (H), Comentar (C) y Comentar el lienzo (L); el modo activo se lee siempre y cada botón muestra su atajo al pasar el cursor. «Enviar ronda» aparece ahí cuando hay borradores. El zoom pasa abajo a la derecha y la barra superior ya no se desborda. Al soltar una pantalla sobre otra, queda en el lugar libre más cercano.

**Para probarla desde un clon:** `tools/p60 skills add orquestar-pb` y `tools/p60 skills add creative-board`. El CLI no cambió: ya instala cualquier skill global con su carpeta completa.

## v2.4.1 — 2026-11-04

- README y `etapas.json` (1.3): segunda línea bajo el tagline, «Descubre, diseña y construye tu producto, y deja que tu estrategia madure con él.» (es/pt/en; clave `subtitulo`). Suma la estrategia emergente, una de las ideas centrales del framework.

## v2.4.0 — 2026-11-04

Handoff completo: lo que llega más completo a Build se construye una sola vez (ADR-003).

- **El experimento se diseña en el Handoff**, no después de Build. `disenar-experimento` corre junto a `redactar-prd`: propósito, método, métrica primaria, guardarraíles, umbral pre-registrado e instrumentación. En Experimentación se verifica la instrumentación en producción, se lanza y se lee con `decision-ship`.
- **El experimento se recomienda siempre y nunca se exige.** Declara su propósito: `rollout` (el resultado decide) o `causalidad` (el lanzamiento ya está decidido y se quiere fundamentar el efecto). Si el lanzamiento está decidido por contrato o urgencia y no hay causalidad que probar, el PRD de feature dice «sin experimento» y el motivo.
- **La instrumentación es parte de la spec:** el Iteration PRD trae la sección «Medición e instrumentación» (eventos, tags, interruptores) como trabajo de Build y en su definición de terminado.
- **Prototipo funcional junto a su PRD** (`features/[feature]/prototipo/`): recomendado, y muy recomendado en ciclo completo cuando la feature tiene interfaz. No es obligatorio.
- Se actualizaron `redactar-prd`, `disenar-experimento`, `decision-ship` y `orquestar-pb`, las plantillas de PRD de feature e Iteration PRD, la Guía (v0.9), el arranque rápido, el README, `etapas.json` (1.2) y los textos «post-build» del context repo. La FAQ de métricas ahora incluye el Handoff.

Los productos existentes reciben skills y plantillas con `p60 update`. Los PRDs que ya escribiste no cambian.

## v2.3.0 — 2026-11-04

Ajustes de Guillermo a la skill de Build, antes de que nadie la instalara.

- **La skill se llama `orquestar-pb`** (en 2.2.0 salió como `orquestar-entrega`). Se instala con `p60 skills add orquestar-pb`. Si un proyecto tiene una skill propia con ese mismo nombre en `.claude/skills/`, se retira y lo propio del proyecto pasa a `backlog/PERFIL.md`.
- **Modos construcción directa (`direct`) y ciclo completo (`full-cycle`)**, en vez de «construcción» y «P60»: usar la skill ya es usar P60; lo que cambia es si se usa el ciclo de vida. Los modos no son excluyentes ni se fijan en el perfil: el orquestador los infiere de cada pedido, los anuncia en una línea y la persona responsable los cambia cuando quiera. En construcción directa, si hay context repo, igual se lee para diseñar e implementar mejor. `modo:` sale de la plantilla del perfil (un `modo:` existente se ignora); `references/p60.md` pasa a `references/ciclo-completo.md`. ADR-002 v1.1.
- `backlog.py mover` ya no acepta cualquier salto de estado. Retroceder y los laterales siguen libres; desde `aprobado` se avanza de a un paso (nada llega a `en-prod` sin `validado`), salvo con `--forzar "motivo"`, que queda en el historial. `aprobado`, `validado`, `pospuesto` y `descartado` registran quién decidió (`--por`, o la persona «Responsable» del perfil). `--rama`, `--worktree`, `--agente` y `--carril` llenan `asignacion`.

**Para usarla:** `p60 self-update` y `p60 skills add orquestar-pb`. Si alcanzaste a instalar `orquestar-entrega`, `self-update` te avisa que ya no existe: quítala con `p60 skills remove orquestar-entrega`.

## v2.2.0 — 2026-11-02

Build con agentes y un cambio de enfoque: construir con evidencia, y declarar cuando no la hay.

- **Constitución 3.0, principio 1:** de «nada se construye sin spec» a «se construye con evidencia, y cualquier otra vía se declara». Mantenimiento, urgencia y apuesta son vías legítimas si se declaran y alguien acepta el riesgo; lo que se construye por ellas vuelve como evidencia. Nuevo lema: *Construye con evidencia. Declara cuando no la tienes. Aprende de todo lo que construyes.* La regla 1 (todo componente del framework con `.spec.md`) no cambia.
- **Skill nueva `orquestar-entrega`** (Build): orquesta la construcción con agentes en paralelo desde un backlog en `backlog/` del repo de código. Dos modos: **construcción** (un ítem con criterios verificables es la spec, de cualquier tamaño) y **P60** (traza al OST, cita el Iteration PRD y deja experimento y ship a sus skills). Cada ítem declara su vía. Nació operando Builderia. Está en español.
- **Skills globales, a pedido:** `p60 skills add|remove <skill>` instala una skill en tus skills de usuario (`~/.claude/skills` o `$CLAUDE_CONFIG_DIR/skills`); `self-update` la mantiene al día sin pisar tus cambios. No se copian a los productos ni las instala `p60 update`.
- **ADR-002:** Build orquestado por agentes, `backlog/` en el repo de código, vías declaradas y skills globales.
- La Guía, el README (es/pt/en) y el resolver del `CLAUDE.md` de los productos nuevos reflejan lo anterior. Los productos existentes reciben la Guía y el índice de skills con `p60 update`; la fila nueva del resolver llega solo a los productos nuevos.
- `p60 init` crea `p60/shape/guia-entrevistas/`, la carpeta donde el skill `brief-entrevista` guarda sus guías.

**Para empezar a usar `orquestar-entrega`:** `p60 self-update`, después `p60 skills add orquestar-entrega` (una sola vez; si ya tenías una copia manual, queda respaldada en `~/.p60/backups/`). Desde ahí, cada `self-update` la refresca.

## v2.1.2 — 2026-10-19

- `p60 update` lista en el plan los metadatos que siempre cambian (`config.yaml`, `manifest.json`).
- `install.sh` (y por lo tanto `p60 self-update`) detecta que está actualizando y sugiere `p60 update` en cada producto. Rige desde la versión siguiente: el `self-update` corre el instalador de la versión que ya tienes.

## v2.1.1 — 2026-10-19

Ajustes del primer test real (la landing de P60 instalada con `install.md`).

- **`p60 lint` dentro de un producto** revisa el producto: archivos gestionados, hook, links rotos en `p60/` y catálogo de evidencia (`EV-NNN` sin ficha o sin fila en el índice). `p60 lint --framework` revisa la fuente del framework.
- **Salida limpia para agentes:** sin códigos de color cuando la salida no es una terminal, y respeta `NO_COLOR`.
- **Guardarraíl anclado a `p60/`:** carpetas del código con nombres como `legacy/` o `activas/` ya no piden confirmación.
- **Constitución 2.4:** la regla 13 (integridad verificable) usa `p60 lint`, que funciona dentro de cada producto.
- **Código en el mismo repo:** el `CLAUDE.md` del producto explica dónde va el código y cómo registrar un spike antes de la Etapa 0.
- README trilingüe (es/pt/en) y `docs/quickstart/etapas.json` como fuente única de las etapas.

## v2.1.0 — 2026-10-19

Primera versión distribuible.

- **Instalación en un comando:** `install.sh` (manual) e `install.md` (`curl … | claude`, agent-driven). Instala en `~/.p60` y `~/.local/bin`, sin sudo.
- **`p60 init` portable:** convierte la carpeta actual (nueva o existente, con o sin git) en context repo. Todo queda en `p60/` (framework vendorizado en `p60/_framework/`); afuera solo `.claude/` y un bloque en `CLAUDE.md`. Sin rutas absolutas ni symlinks: se comparte por git. Plan previo, `--dry-run`, colisiones con confirmación.
- **`p60 update`:** actualiza un producto sin pisar lo que el equipo editó (manifiesto con hashes, conflictos con `.p60-new`, borrado solo con confirmación).
- **`p60 doctor`** de instancia y **`p60 self-update`**.
- **Constitución 2.3:** el contexto vive autocontenido en `p60/`; repo propio por defecto, dentro de un codebase como opción aceptada con advertencia.
- Specs de las herramientas (`p60-cli`, `gate-zonas`, `p60-lint`); el lint valida el tipo `tool`.

## v2.0.0 — 2026-10-19

Publicación inicial del framework (pipeline de skills completo, agentes nativos, sistema de evidencia, guardarraíles como hooks, `p60 init` en ES/EN/PT).
