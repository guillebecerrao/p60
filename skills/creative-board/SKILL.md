---
name: creative-board
description: Levanta y mantiene Creative Board, el tablero local del producto donde la persona builder ve prototipos y pantallas reales de sus apps como flujos y deja comentarios anclados que llegan a quien corresponde — abrir el visor, mantener el mapa de pantallas al día y responder cada comentario, desde un repo de código o desde el repo de contexto.
version: 0.4
status: draft
scope: global
triggers: ["creative-board", "abre el tablero", "abre creative board", "levanta el visor", "activa creative board", "actualiza el mapa de pantallas", "agrega esta pantalla al mapa", "agrega este prototipo al tablero", "responde el comentario CB-", "muda el tablero al repo de contexto"]
requires_context: ["git con worktrees", "python3 ≥ 3.9", "un hogar para el tablero: el repo de contexto P60 del producto si existe, o el repo de código (ver references/contrato.md §2.1)", "por cada repo de código: backlog/PERFIL.md con la sección «Creative Board» (la escribe orquestar-pb al activarlo) y la skill orquestar-pb instalada, que es el canal hacia sus agentes"]
last_sync: 2026-11-10
---

# Creative Board

> Te convierte en quien mantiene vivo el tablero del producto: prototipos y pantallas reales en un lienzo, conectados
> como flujos, y los comentarios de la persona builder atendidos sin que tenga que escribirlos en el terminal.

**El tablero es del producto, no de un repo.** Todo su estado vive en archivos, en una carpeta que se llama su
**hogar**: `p60/creative-board/` del repo de contexto si el producto tiene uno; si no, `creative-board/` del repo de
código, junto a `backlog/`. La regla completa está en `references/contrato.md` §2.1 y no se repite aquí. Nunca armes
la ruta a mano: `CB hogar` te dice dónde está, en qué rama, qué orígenes tiene y dónde se escriben las pantallas.

Abajo, `CB` es `python3 <carpeta de esta skill>/scripts/cb.py`. Resuelve el hogar solo, desde un repo de código, desde
uno de sus worktrees o desde el repo de contexto. Si `backlog/` vive en otro repo que el código, agrega
`--perfil <ruta>`.

Lee solo la parte del procedimiento que corresponde a tu papel.

| Necesitas | Lee |
|---|---|
| Empezar en un producto sin tablero, o mudar un tablero al repo de contexto | `references/primer-uso.md` |
| Rutear comentarios como orquestador: esperar, tomar, caminos `ahora` y `ronda` | `references/creative-board.md` de la skill `orquestar-pb` |
| Dónde vive el tablero, formato de cada archivo, orígenes, a quién le llega un comentario, ramas | `references/contrato.md` |
| Comandos con sus argumentos, salida y códigos; servidor del visor | `references/interfaz.md` |
| Mostrarle a alguien cómo se trabaja con el tablero, sin tocar su producto | `python3 <carpeta de esta skill>/scripts/cb_demo.py`: arma un producto de ejemplo con guía en una carpeta temporal y abre su tablero |

## When to Use

- **Orquestas un repo de código** y su perfil dice `Activado: sí`: abrir el visor, hacer el primer uso, pedir el mapa
  al día en cada encargo y correr el chequeo.
- **Trabajas en el repo de contexto** de un producto con tablero: declarar prototipos, conducir el tablero en tu rama
  y atender los comentarios sobre prototipos y sobre el producto.
- **Construyes o cambias una pantalla** en un producto con tablero: actualizar el mapa es parte de terminar.
- **Recibiste un comentario** `CB-ID` en tu encargo: responderlo sobre lo que hay hoy.

**NO** la uses para:
- Decidir a qué agente va un comentario de una app, agruparlo o convertirlo en ítem → `orquestar-pb`. Esta skill no
  lanza agentes ni escribe en `backlog/`.
- Un producto sin interfaz, o con `Activado: no` en el perfil: no hay nada que hacer y no se vuelve a ofrecer.
- Editar el diseño en el lienzo o generar variantes: el tablero muestra y recoge comentarios; la pantalla la cambia un
  agente en el código, y el prototipo, quien lo itera en contexto.
- Ofrecer Creative Board por tu cuenta en un repo de código: la oferta la hace `orquestar-pb`, una sola vez.
- Escribir un PRD, el OST o evidencia: del repo de contexto, esta skill solo escribe `p60/creative-board/`.

## Procedure

### Si orquestas un repo de código

1. **Activación.** Si el perfil no tiene la sección «Creative Board», la oferta única y su registro son de
   `orquestar-pb` (`references/creative-board.md` §1 de esa skill). Con `Activado: sí` y sin tablero (`CB hogar`
   termina con código 4), haz el primer uso: `references/primer-uso.md`.
2. **Ubícate.** `CB hogar`: confirma el hogar, la rama del tablero y qué orígenes atiendes. Con el hogar en un repo
   de contexto separado atiendes solo las apps de tu repo; con `contexto: .` atiendes también lo que va a contexto
   (sigue además la sección siguiente); sin repo de contexto, todo.
3. **Abrir el tablero.** `CB abrir` levanta el visor y abre el navegador; si ya corre, lo reutiliza: hay uno solo
   por tablero, se abra desde el repo que se abra. Entrégale a la persona builder la dirección que imprime.
   `CB cerrar` lo apaga junto con los servidores que levantó. Código 4: el mensaje nombra lo que falta.
4. **Canal.** Recibir, tomar, rutear y devolver el estado de los comentarios de tus apps está en `orquestar-pb`
   (`references/creative-board.md`). Funciona con el visor cerrado.
5. **Definición de terminado.** Todo encargo que crea o cambia una pantalla incluye esta línea: «Deja al día el
   archivo de tu pantalla en el tablero (skill `creative-board`, "Si construyes o cambias una pantalla") y corre el
   chequeo sobre tu worktree antes de entregar».
6. **Chequeo, la red de seguridad.** Antes de integrar una rama: `CB chequeo --worktree <ruta del worktree>`. En cada
   puesta al día y después de integrar: `CB chequeo`. Código 1 = hay hallazgos: una `ruta-sin-pantalla` es una
   pantalla que alguien no declaró; encárgala o agrégala. Con el mapa de tu origen al día, `CB sincronizar`.
7. **Quién escribe `mapa.json` y quién commitea.** Sin repo de contexto, o con `contexto: .`: tú. Con el hogar en un
   repo de contexto separado: quien conduce el tablero ahí; tú commiteas en ese repo solo si tu perfil lo autoriza, y
   solo `p60/creative-board/` (`references/contrato.md` §2.5). El visor no ejecuta git.

### Si trabajas en el repo de contexto

Eres quien conduce el tablero en tu rama y quien atiende lo que va a contexto. Tu identificador de sesión es
`ctx-<AAAAMMDD>-<4 hex>`; úsalo en todos tus comandos con `--por`.

1. **Tu rama.** `CB hogar` dice en qué rama está el tablero. Si trabaja más de una persona en el producto, tus
   cambios al tablero van en una rama tuya del repo de contexto (`tablero/<persona>-<tema>`) y entran por merge.
   Commitea `p60/creative-board/` antes de cambiar de rama (`references/contrato.md` §12).
2. **Prototipos.** Cada prototipo que quieras ver en el tablero es un archivo de pantalla con
   `"origen": {"de": "contexto", "tipo": "prototipo", "valor": "<ruta desde la raíz del repo de contexto>"}`. Sigue
   la sección «Si construyes o cambias una pantalla». Su `trabajo` es la feature a la que pertenece.
3. **Orígenes y mapa.** Tú escribes `origenes.json` (qué apps tiene el producto y en qué repo: `contrato.md` §11) y
   `mapa.json` (flujos, que pueden mezclar prototipos y pantallas de varias apps).
4. **Recibir.** Al iniciar: `CB puesta-al-dia --por <ctx>`. Después deja corriendo en segundo plano
   `CB esperar --por <ctx>`: termina apenas hay un comentario sobre un prototipo o sobre el producto. Al despertar,
   `CB tomar <ids> --por <ctx> --trabajo <épica>/<feature>` antes de volver a esperar.
5. **Atender.** Sigue «Si recibes un comentario»: itera el prototipo y, si corresponde, su PRD, y cierra con
   `CB responder … --rol orquestador --por <ctx> --estado resuelto --commit <hash del repo de contexto>`.
   - Si el PRD está congelado (`activas/`), no lo toques: di en el hilo qué implica y deja el comentario
     `en-trabajo` hasta que la persona responsable decida.
   - Si el comentario en realidad es sobre la app, dilo en el hilo y devuélvelo a la ronda
     (`CB mover <id> borrador --camino ronda --rol orquestador --por <ctx> --nota "…"`).
6. **No tomas comentarios de una app** (el comando te lo impide, código 3): son del orquestador de su repo.

### Si construyes o cambias una pantalla

Formato completo y ejemplos: `references/contrato.md` §4.

1. **Dónde escribes.** `CB hogar` imprime la carpeta `pantallas`. Con el hogar en el repo de contexto es la del
   hogar, aunque tu código esté en un worktree de otro repo. Sin repo de contexto es `creative-board/pantallas/` de
   **tu worktree**, y viaja con tu rama.
2. **Un archivo por pantalla en un estado:** `pantallas/<id>.json`, con `id` igual al nombre del archivo y único en
   todo el tablero (si otra app ya usa ese nombre, antepón el origen: `panel-inicio`). Pantalla nueva → archivo
   nuevo. Pantalla que cambió → edita el suyo.
3. **`origen`:** de qué origen viene (`de`: el identificador de tu app, que `CB hogar` lista; se omite sin repo de
   contexto) y qué es: una ruta de la app (`tipo: ruta`, empieza con `/`, sin parámetros) o un prototipo HTML
   (`tipo: prototipo`, ruta relativa a la raíz del repo de su origen).
4. **`archivos`:** declara los archivos que dibujan la pantalla (página, componentes y estilos propios; admite `*` y
   `**`), relativos a la raíz del repo de su origen. Con ellos se detecta qué pantallas toca un commit o una rama;
   sin ellos la pantalla no se puede evaluar y sus comentarios quedan `por-revisar`.
5. **Estados.** El estado `normal` va en `<pantalla>.json`; cada caso de borde (vacío, error, enviado) en
   `<pantalla>--<estado>.json`, con el mismo `origen` y sus `estado.pasos`. Pasos admitidos: `url`, `almacenamiento`,
   `clic` y `esperar`. Si llegar al estado pide sesión, datos reales o escribir en un formulario, declara
   `reproducible: false` con `estado.nota`; no inventes pasos.
6. **Conexiones** que **salen** de la pantalla: `desde` (selector y texto del elemento, o `null`), `hacia` (el `id`
   de una pantalla que existe, de cualquier origen) y `tipo` (`navegacion`, `cambio-estado` o `error`).
7. **`item`:** el `BL-NNN` de tu encargo mientras trabajas la pantalla. `tamanos`: los que la pantalla soporta, de
   los que define `mapa.json`.
8. **Si eliminas una pantalla, no borres su archivo:** llena `retirada` (fecha, commit, motivo y el comentario que lo
   pidió). Conserva sus comentarios.
9. **No toques `mapa.json`, `origenes.json` ni `.local/`.** Si hace falta un flujo o un tamaño nuevo, dilo en tu
   informe. El orden de las pantallas en el lienzo es de la persona.
10. **Antes de entregar:** `CB chequeo --worktree <raíz de tu worktree>` sin hallazgos, o cada hallazgo explicado en
    tu informe. Sin repo de contexto, commitea los archivos de pantalla junto con el código; con el hogar en el repo
    de contexto, no commitees ahí: di en tu informe qué archivos de pantalla escribiste.

### Si recibes un comentario

1. **Lee el comentario completo:** `CB ver CB-ID`. Trae el texto textual, el ancla (selector, texto y HTML del
   elemento; archivo y línea si existen), la pantalla, su origen y cómo llegar a su estado, la rama y el commit
   sobre los que se comentó, la ruta absoluta de la copia, la marca de vigencia y el hilo.
2. **Abre la copia** (un HTML que se abre desde el disco): es lo que la persona builder tenía delante. Si
   `contexto.sucio` es `true`, el commit no basta y manda la copia. Si no hay copia, o se hizo en otra máquina, usa
   el HTML del ancla y el commit.
3. **Contrasta con lo que hay hoy** en tu rama: ¿el elemento existe?, ¿sigue como en la copia? La marca de vigencia
   orienta (`cambio`, `ancla-perdida`, `por-revisar`), pero quien confirma eres tú, en el código.
4. **Decide, sin adivinar:**
   - Corresponde → haz el cambio, commitea y cierra:
     `CB responder CB-ID "qué hiciste" --rol agente --por <tu nombre> --estado resuelto --commit <hash completo>`.
   - Ya no corresponde (el elemento no existe, ya cambió, el pedido se refiere a otra cosa) → no toques nada:
     `CB responder CB-ID "ya no aplica porque…" --rol agente --por <tu nombre> --estado ya-no-aplica`.
     La persona builder lo confirma o lo reabre reformulado.
   - Es ambiguo, o admite dos lecturas → pregunta en el hilo, sin `--estado`, y avisa a quien te lo entregó:
     `CB responder CB-ID "¿te refieres a A o a B?" --rol agente --por <tu nombre>`.
   - Si preguntaste y la persona contesta, el orquestador te pasa su respuesta con el hilo completo: sigue desde ahí y
     cierra con `responder … --estado resuelto` como siempre.
   - Resulta mayor de lo que parecía (más de una pantalla, un flujo, datos, alcance), o es de otro repo → detente y
     avisa a quien te lo entregó, que lo devuelve a la ronda.
5. **Si el cambio tocó una pantalla,** actualiza su archivo (sección anterior). Si el comentario pedía eliminarla,
   retírala.
6. **Atiende un comentario a la vez,** en el orden en que te llegan, y solo lo que el comentario pide.

## Pitfalls

- **Adivinar a qué se refiere un comentario.** Un cambio sobre el elemento equivocado cuesta dos vueltas. → Copia y
  ancla primero; si no calza, `ya-no-aplica` o una pregunta en el hilo.
- **Armar a mano la ruta del tablero, o pasar `--dir` por costumbre.** Termina habiendo dos tableros. → `CB hogar`.
- **Crear `creative-board/` en el repo de código cuando el producto tiene repo de contexto.** → El hogar es uno;
  si `CB` termina con código 4, lee el mensaje, no lo esquives.
- **Terminar la pantalla sin tocar el mapa.** El tablero queda mintiendo y los comentarios pierden su pantalla. →
  El archivo de pantalla es parte de terminar; `CB chequeo` lo denuncia.
- **Pantalla sin `archivos`, o sin `origen.de` en un producto con varias apps.** Nadie puede saber cuándo cambió ni
  de quién es. → Decláralos siempre.
- **Tomar un comentario que no es de tu destino,** o resolver en el código lo que se comentó sobre un prototipo. →
  Cada sesión atiende lo suyo; lo ajeno se devuelve a la ronda.
- **Editar `mapa.json` u `origenes.json` siendo trabajador.** Choca en cada integración. → Solo quien conduce el
  tablero.
- **Cambiar de rama en el repo de contexto con el tablero sin commitear,** o con comentarios en trabajo. Quedan en
  la rama equivocada. → Commitea el hogar antes.
- **Borrar un archivo de pantalla o de comentario.** Se pierden los comentarios y su historia. → Retirar, nunca borrar.
- **Editar a mano un archivo de `comentarios/` o `rondas/`.** Se salta el candado y el historial. → Siempre con `CB`.
- **Tocar `.local/`, en particular `posiciones.json`.** Es el orden que la persona armó. → Solo lo escribe el visor.
- **Marcar `verificado`, `enviado` o `reabierto`.** Son de la persona builder y solo existen en el visor; ningún
  comando los hace y el chequeo denuncia un historial que diga otra cosa. Un `verificado` es definitivo: lo nuevo va
  en un comentario nuevo.
- **Cerrar con `resuelto` sin commit o sin decir qué hiciste.** Quien te lo entregó lo comprueba contra el diff.
- **Modificar el producto para que se vea en el tablero** (quitar cabeceras, agregar scripts). → Lo agrega el
  intermediario local al servir la página.
- **Modificar un PRD congelado por un comentario.** → Se responde en el hilo y decide la persona responsable.
- **Levantar un segundo visor** en otro puerto. → `CB abrir` reutiliza el que corre.
- **Esperar el mapa completo para empezar.** → Sirve desde la primera pantalla, o desde el primer prototipo.

## Verification

- [ ] `CB hogar` muestra un solo hogar, el que corresponde por la regla, y ningún origen que debería estar listo
      aparece `sin-repo`.
- [ ] `CB chequeo` termina con código 0, o cada hallazgo está explicado o encargado.
- [ ] Cada pantalla creada o cambiada tiene su archivo al día, con su origen, `archivos`, estados y conexiones.
- [ ] Cada comentario recibido quedó `resuelto` (con commit y qué se hizo), `ya-no-aplica` (con el motivo) o con una
      pregunta en el hilo. Ninguno se resolvió adivinando ni lo tomó una sesión de otro destino.
- [ ] Ningún historial atribuye `enviado`, `reabierto` o `verificado` a un agente, a un orquestador o a una sesión
      de contexto.
- [ ] Nada se borró de `pantallas/`, `comentarios/` ni `rondas/`; `mapa.json` y `origenes.json` solo los cambió
      quien conduce el tablero; nadie tocó `.local/`.
- [ ] Con el hogar en el repo de contexto: lo commiteado ahí es solo `p60/creative-board/`, en la rama que
      corresponde, y ningún PRD congelado cambió.
- [ ] En el primer uso: la sección del perfil está completa, `CB abrir` muestra el mapa y la persona builder lo revisó
      en el tablero.
