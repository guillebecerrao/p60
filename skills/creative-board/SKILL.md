---
name: creative-board
description: Levanta y mantiene Creative Board, el tablero local donde la persona builder ve las pantallas reales de su producto como flujos y deja comentarios anclados que llegan a los agentes — abrir el visor, mantener el mapa de pantallas al día y responder cada comentario.
version: 0.2
status: draft
scope: global
triggers: ["creative-board", "abre el tablero", "abre creative board", "levanta el visor", "activa creative board", "actualiza el mapa de pantallas", "agrega esta pantalla al mapa", "responde el comentario CB-"]
requires_context: ["repo de código con git y worktrees", "python3 ≥ 3.9", "backlog/PERFIL.md con la sección «Creative Board» (la escribe orquestar-pb al activarlo)", "skill orquestar-pb instalada (es el canal hacia los agentes)"]
last_sync: 2026-11-10
---

# Creative Board

> Te convierte en quien mantiene vivo el tablero del producto: las pantallas reales en un lienzo, conectadas como
> flujos, y los comentarios de la persona builder atendidos sin que tenga que escribirlos en el terminal.

Todo el estado vive en archivos, en `creative-board/` del repo de código, junto a `backlog/`. Abajo, `CB` es
`python3 <carpeta de esta skill>/scripts/cb.py`. Desde un worktree, `CB` lee y escribe los comentarios del checkout
principal sin que le pases rutas; si `backlog/` vive en otro repo que el código, agrega `--perfil <ruta>` y
`--dir <creative-board/ del repo de código>`.

Lee solo la parte del procedimiento que corresponde a tu papel.

| Necesitas | Lee |
|---|---|
| Empezar en un producto sin `creative-board/` (nuevo o con trabajo en vuelo) | `references/primer-uso.md` |
| Rutear comentarios como orquestador: esperar, tomar, caminos `ahora` y `ronda` | `references/creative-board.md` de la skill `orquestar-pb` |
| Formato de cada archivo: mapa, pantalla, comentario, ronda, sección del perfil | `references/contrato.md` |
| Comandos con sus argumentos, salida y códigos; servidor del visor | `references/interfaz.md` |

## When to Use

- **Orquestas** y el perfil dice `Activado: sí`: abrir el visor, hacer el primer uso, pedir el mapa al día en cada
  encargo y correr el chequeo.
- **Construyes o cambias una pantalla** en un producto con `creative-board/`: actualizar el mapa es parte de terminar.
- **Recibiste un comentario** `CB-NNNN` en tu encargo: responderlo sobre lo que hay hoy.

**NO** la uses para:
- Decidir a qué agente va un comentario, agruparlo o convertirlo en ítem → `orquestar-pb`. Esta skill no lanza agentes
  ni escribe en `backlog/`.
- Un producto sin interfaz, o con `Activado: no` en el perfil: no hay nada que hacer y no se vuelve a ofrecer.
- Editar el diseño en el lienzo o generar variantes: el tablero muestra y recoge comentarios; la pantalla la cambia un
  agente en el código.
- Ofrecer Creative Board por tu cuenta: la oferta la hace `orquestar-pb`, una sola vez, y la anota en el perfil.

## Procedure

### Si orquestas

1. **Activación.** Si el perfil no tiene la sección «Creative Board», la oferta única y su registro son de
   `orquestar-pb` (`references/creative-board.md` §1 de esa skill). Con `Activado: sí` y sin
   `creative-board/mapa.json`, haz el primer uso: `references/primer-uso.md`.
2. **Abrir el tablero.** `CB abrir` levanta el visor y abre el navegador; si ya corre, lo reutiliza (hay uno solo por
   proyecto). Entrégale a la persona builder la dirección que imprime. `CB cerrar` lo apaga junto con los servidores
   que levantó. Código 4: el mensaje nombra el dato del perfil o el archivo que falta.
3. **Canal.** Recibir, tomar, rutear y devolver el estado de los comentarios está en `orquestar-pb`
   (`references/creative-board.md`). Funciona con el visor cerrado.
4. **Definición de terminado.** Todo encargo que crea o cambia una pantalla incluye esta línea: «Deja
   `creative-board/pantallas/` al día en tu rama (skill `creative-board`, "Si construyes o cambias una pantalla") y
   corre el chequeo sobre tu worktree antes de entregar».
5. **Chequeo, la red de seguridad.** Antes de integrar una rama: `CB chequeo --worktree <ruta del worktree>`. En la
   rama principal, en cada puesta al día y después de integrar: `CB chequeo`. Código 1 = hay hallazgos: una
   `ruta-sin-pantalla` es una pantalla que alguien no declaró; encárgala o agrégala. Con el mapa al día en la principal,
   `CB sincronizar`.
6. **`mapa.json` lo escribes solo tú**, en la rama principal (flujos, tamaños, sincronización), y tú commiteas
   `creative-board/`, igual que `backlog/`. El visor no ejecuta git.

### Si construyes o cambias una pantalla

Trabajas en `creative-board/pantallas/` **de tu worktree**: viaja con tu rama y llega a la principal al integrarse.
Formato completo y ejemplo: `references/contrato.md` §4.

1. **Un archivo por pantalla en un estado:** `pantallas/<id>.json`, con `id` igual al nombre del archivo. Pantalla
   nueva → archivo nuevo. Pantalla que cambió → edita el suyo. Si tu rama no trae la carpeta, sigue
   `references/primer-uso.md` §4 antes de crear nada.
2. **`origen`:** la ruta de la app (`tipo: ruta`, empieza con `/`, sin parámetros) o un prototipo HTML
   (`tipo: prototipo`, ruta relativa a la raíz del repo). El `nombre` de un prototipo empieza con «Prototipo · », para
   que en el lienzo no se confunda con la app.
3. **`archivos`:** declara los archivos de código que dibujan la pantalla (página, componentes y estilos propios;
   admite `*` y `**`). Con ellos se detecta qué pantallas toca un commit o una rama; sin ellos la pantalla no se puede
   evaluar y sus comentarios quedan `por-revisar`. Actualízalos cuando muevas o partas un componente.
4. **Estados.** El estado `normal` va en `<pantalla>.json`; cada caso de borde (vacío, error, enviado) en
   `<pantalla>--<estado>.json`, con el mismo `origen` y sus `estado.pasos`. Pasos admitidos: `url`, `almacenamiento`,
   `clic` y `esperar`. Si llegar al estado pide sesión, datos reales o escribir en un formulario, declara
   `reproducible: false` con `estado.nota`; no inventes pasos.
5. **Conexiones** que **salen** de la pantalla: `desde` (selector y texto del elemento, o `null`), `hacia` (el `id`
   de una pantalla que existe) y `tipo` (`navegacion`, `cambio-estado` o `error`).
6. **`item`:** el `BL-NNN` de tu encargo mientras trabajas la pantalla. `tamanos`: los que la pantalla soporta, de
   los que define `mapa.json`.
7. **Si eliminas una pantalla, no borres su archivo:** llena `retirada` (fecha, commit, motivo y el comentario que lo
   pidió). Conserva sus comentarios.
8. **No toques `mapa.json`.** Si hace falta un flujo o un tamaño nuevo, dilo en tu informe.
9. **Antes de entregar:** `CB chequeo --worktree <raíz de tu worktree>` sin hallazgos, o cada hallazgo explicado en
   tu informe. Commitea los archivos de pantalla junto con el código.

### Si recibes un comentario

1. **Lee el comentario completo:** `CB ver CB-NNNN`. Trae el texto textual, el ancla (selector, texto y HTML del
   elemento; archivo y línea si existen), la pantalla y cómo llegar a su estado, la rama y el commit sobre los que se
   comentó, la ruta absoluta de la copia, la marca de vigencia y el hilo.
2. **Abre la copia** (un HTML que se abre desde el disco): es lo que la persona builder tenía delante. Si
   `contexto.sucio` es `true`, el commit no basta y manda la copia. Si no hay copia, usa el HTML del ancla y el commit.
3. **Contrasta con lo que hay hoy** en tu rama: ¿el elemento existe?, ¿sigue como en la copia? La marca de vigencia
   orienta (`cambio`, `ancla-perdida`, `por-revisar`), pero quien confirma eres tú, en el código.
4. **Decide, sin adivinar:**
   - Corresponde → haz el cambio, commitea y cierra:
     `CB responder CB-NNNN "qué hiciste" --rol agente --por <tu nombre> --estado resuelto --commit <hash completo>`.
   - Ya no corresponde (el elemento no existe, ya cambió, el pedido se refiere a otra cosa) → no toques nada:
     `CB responder CB-NNNN "ya no aplica porque…" --rol agente --por <tu nombre> --estado ya-no-aplica`.
     La persona builder lo confirma o lo reabre reformulado.
   - Es ambiguo, o admite dos lecturas → pregunta en el hilo, sin `--estado`, y avisa al orquestador:
     `CB responder CB-NNNN "¿te refieres a A o a B?" --rol agente --por <tu nombre>`.
   - Resulta mayor de lo que parecía (más de una pantalla, un flujo, datos, alcance) → detente y avisa al
     orquestador, que lo devuelve a la ronda.
5. **Si el cambio tocó una pantalla,** actualiza su archivo (sección anterior). Si el comentario pedía eliminarla,
   retírala.
6. **Atiende un comentario a la vez,** en el orden en que te llegan, y solo lo que el comentario pide.

## Pitfalls

- **Adivinar a qué se refiere un comentario.** Un cambio sobre el elemento equivocado cuesta dos vueltas. → Copia y
  ancla primero; si no calza, `ya-no-aplica` o una pregunta en el hilo.
- **Terminar la pantalla sin tocar el mapa.** El tablero queda mintiendo y los comentarios pierden su pantalla. →
  El archivo de pantalla va en el mismo commit; `CB chequeo` lo denuncia.
- **Pantalla sin `archivos`.** Nadie puede saber cuándo cambió. → Decláralos siempre.
- **Editar `mapa.json` desde una rama.** Choca en cada integración. → Solo el orquestador, en la principal.
- **Borrar un archivo de pantalla o de comentario.** Se pierden los comentarios y su historia. → Retirar, nunca borrar.
- **Editar a mano un archivo de `comentarios/` o `rondas/`.** Se salta el candado y el historial. → Siempre con `CB`.
- **Marcar `verificado`, `enviado` o `reabierto`.** Son de la persona builder y solo existen en el visor; ningún
  comando los hace y el chequeo denuncia un historial que diga otra cosa. Un `verificado` es definitivo: lo nuevo va
  en un comentario nuevo.
- **Cerrar con `resuelto` sin commit o sin decir qué hiciste.** El orquestador lo comprueba contra el diff.
- **Modificar el producto para que se vea en el tablero** (quitar cabeceras, agregar scripts). → Lo agrega el
  intermediario local al servir la página.
- **Levantar un segundo visor** en otro puerto. → `CB abrir` reutiliza el que corre.
- **Esperar el mapa completo para empezar.** → Sirve desde la primera pantalla; crece con el trabajo.

## Verification

- [ ] `CB chequeo` termina con código 0 en la rama principal, o cada hallazgo está explicado o encargado.
- [ ] Cada pantalla creada o cambiada tiene su archivo al día en el mismo commit que el código, con `archivos`,
      estados y conexiones.
- [ ] Cada comentario recibido quedó `resuelto` (con commit y qué se hizo), `ya-no-aplica` (con el motivo) o con una
      pregunta en el hilo. Ninguno se resolvió adivinando.
- [ ] Ningún historial atribuye `enviado`, `reabierto` o `verificado` a un agente o a un orquestador.
- [ ] Nada se borró de `pantallas/`, `comentarios/` ni `rondas/`, y `mapa.json` solo cambió en la rama principal.
- [ ] En el primer uso: la sección del perfil está completa, `CB abrir` muestra el mapa y la persona builder lo revisó
      en el tablero.
