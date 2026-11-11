---
type: adr
id: ADR-004
status: proposed
scope: framework
decision_owner: Guille Becerra O (Product Builder)
created: 2026-11-10
last_modified: 2026-11-10
supersedes: []
---

# ADR-004 — Creative Board: el tablero del producto, con pantallas vivas y comentarios anclados

> Cuarta decisión estructural del framework. Incorpora `creative-board`, la segunda skill global, que ADR-002 dejó
> como condición para revisitar. Está en `proposed`: la acepta la persona responsable del framework.
> La versión 0.2 reemplaza la decisión 1 de la 0.1 (el tablero en el repo de código), antes de que el ADR se aceptara.

## Contexto

Quien construye con `orquestar-pb` revisa lo entregado abriendo la app y devuelve su feedback escribiendo en el
terminal: «en la pantalla de registro, el botón de abajo…». Ese feedback pierde el contexto visual, obliga al
orquestador a adivinar a qué elemento se refiere y no deja ver el producto como un conjunto de flujos. Lo mismo pasa
antes de construir: el ida y vuelta sobre un prototipo ocurre en el chat y no queda junto a su PRD.

Creative Board es un tablero local donde la persona builder ve las pantallas de su producto, deja comentarios anclados
a lo que ve y esos comentarios llegan a quien corresponde. Para existir obliga a decidir cosas que afectan al
framework y no solo a una skill: dónde vive su estado, de dónde salen las pantallas, quién recibe cada comentario,
cómo conviven varias personas y cómo se distribuye.

La primera versión de este ADR ubicó el tablero en el repo de código, junto a `backlog/`, y así se construyó. Al
probarlo, la persona responsable lo corrigió (2026-11-10) con tres observaciones:

- El ida y vuelta de diseño es parte de la **especificación**, y en P60 la especificación vive en el repo de contexto
  (principio 3 de la constitución, ADR-001).
- Un producto puede tener **varios repos de código**. Un tablero dentro de uno de ellos no ve a los demás.
- El tablero mira la **experiencia de usuario**, no cómo está partido el código.

**Vía declarada: apuesta.** No hay evidencia de usuarios ni nodo en el OST; nace de la necesidad de quien construye
con el framework y la acepta la persona responsable. Antes de escribir código se hizo una prueba técnica sobre un
producto real (un sitio con Astro y Vite): el intermediario local, las anclas de elemento y la copia de pantalla se
sostuvieron, con límites conocidos.

## Decisión

1. **El tablero pertenece al producto y vive donde vive su especificación.** Si el producto tiene repo de contexto,
   el tablero vive ahí, en `p60/creative-board/`. Si no lo tiene (construcción directa), vive en el repo de código,
   junto a `backlog/`: es el modo de respaldo, y es lo que ya estaba construido. Una sola regla, decidida por el mismo
   dato que usa `orquestar-pb`: `contexto:` en el perfil. Está escrita una vez, en el contrato de la skill
   (`skills/creative-board/references/contrato.md` §2.1).
2. **Todo el estado vive en archivos.** Orígenes, mapa, pantallas, comentarios y rondas se versionan; las copias de
   pantalla y el estado de cada máquina no. Nada depende de la memoria de una sesión ni de que el visor esté abierto.
   Nada se borra: una pantalla se retira y un comentario se cierra.
3. **Varios orígenes en un mismo tablero.** El tablero toma pantallas de los prototipos del repo de contexto y de una
   o más apps de uno o más repos de código. El repo de contexto declara qué apps componen el producto y en qué repo
   está cada una; el perfil de cada repo de código declara cómo se levanta su app. Cada pantalla dice de qué origen
   viene, y un flujo puede cruzar orígenes.
4. **Cada comentario se rutea por el origen de su pantalla.** Un comentario sobre un prototipo llega a quien itera el
   prototipo y su PRD en el repo de contexto. Un comentario sobre una pantalla de una app llega al orquestador del
   repo de esa app, que sigue siendo el **único canal hacia sus agentes**: lo toma (una sola sesión por comentario),
   lo entrega y devuelve el estado. En el camino `ahora` el orquestador es un **paso directo**: no prioriza, no
   reescribe y no pide aprobación, porque un comentario enviado vale como palabra de la persona responsable para un
   ajuste. En el camino `ronda` sí ordena, y un cambio de alcance sigue pidiendo aprobación. Solo la persona builder
   marca un comentario como `enviado`, `reabierto` o `verificado`, y solo desde el tablero. Así el tablero sirve en
   dos etapas: diseñar antes de construir y revisar lo que los agentes construyen.
5. **`p60/creative-board/` es una zona libre del repo de contexto que se escribe durante el Build.** Es una excepción
   acotada a ADR-002, decisión 3 («durante la construcción el context repo solo se lee»): Creative Board escribe esa
   carpeta y ninguna otra. No toca PRDs, OST ni evidencia; un PRD congelado no se modifica por un comentario.
6. **Con varias personas, el tablero se trabaja en ramas del repo de contexto.** Los cambios al tablero de cada
   persona viven en su rama y se integran por merge, de modo que cada cambio de pantallas es reversible y nadie pisa
   a nadie (principio 7: la escala de equipo solo cambia el rigor de ramas). Para que los merges no choquen, hay un
   archivo por pantalla y por comentario, y los identificadores de comentarios y rondas son al azar, no correlativos.
7. **Pantallas vivas a través de un intermediario local.** El tablero muestra la app real corriendo en local, no
   capturas. Para poder señalar elementos, un intermediario en `127.0.0.1` reenvía cada app y agrega un script a cada
   página; la recarga en caliente pasa por él sin bloquearse. **El producto no se modifica para verse en el tablero.**
   El servidor escucha solo en la máquina local, rechaza escrituras de cualquier origen que no sea el propio lienzo,
   bloquea por defecto la analítica del producto y nunca escribe fuera de la carpeta del tablero.
8. **Los carriles siguen existiendo:** por cada repo de código, el tablero deriva de sus worktrees las pantallas que
   cada rama agrega o cambia.
9. **Skill global con sus scripts dentro.** `creative-board` es `scope: global` (ADR-002, decisión 6): acompaña a una
   persona, no se copia a las instancias y se instala con `p60 skills add creative-board`. Lleva el visor y sus
   comandos en `scripts/`, en Python 3 de la biblioteca estándar y JavaScript sin paso de compilación. No agrega
   dependencias a P60: sin paquetes y sin navegador automatizado. El CLI no cambia.
10. **Opcional, ofrecida una sola vez por repo de código.** `orquestar-pb` la ofrece al iniciar si el perfil no dice
    nada y anota la respuesta en `backlog/PERFIL.md`. Sin la sección, o con `Activado: no`, `orquestar-pb` se
    comporta igual que antes. Un producto en marcha la adopta con un protocolo de primer uso que no exige rehacer las
    ramas abiertas, y un tablero que nació en el repo de código se muda al de contexto una vez.
11. **El mapa se mantiene como parte de terminar.** Quien crea o cambia una pantalla actualiza su archivo; el
    orquestador lo exige en cada encargo y `cb.py chequeo` compara el mapa con las rutas reales como red de seguridad.

## Alternativas consideradas

| Alternativa | Por qué no |
|-------------|------------|
| **El tablero en el repo de código, junto a `backlog/`** (la decisión 1 de la versión 0.1, y lo construido primero) | Se eligió por analogía con el backlog: estado operativo de Build, que cambia varias veces al día y lo leen los trabajadores. Se descarta como hogar del tablero por tres razones: ata el tablero a un repo cuando el producto puede tener varios; deja fuera los prototipos y el ida y vuelta de diseño, que son especificación; y organiza la vista por cómo está partido el código, no por la experiencia de usuario. La analogía con el backlog no se sostiene: el backlog es de un repo y de su Build; el tablero es del producto. Se conserva como modo de respaldo para el producto sin repo de contexto |
| Un tablero por repo de código, y una vista que los junte | Duplica el mapa y los flujos, y no resuelve dónde viven los prototipos ni los flujos que cruzan apps |
| Declarar las apps solo en el repo de contexto, con sus comandos | El comando para levantar una app cambia con su código y lo comprueba quien orquesta ahí; además cada orquestador tendría que reconocerse comparando rutas de disco, que cambian entre máquinas |
| Declarar las apps solo en el perfil de cada repo | Ningún repo de código sabe qué otros repos tiene el producto |
| Numeración correlativa de comentarios (`CB-0007`) | Dos ramas o dos clones cuentan igual y chocan al mergear |
| Versionar las copias de pantalla en el repo de contexto | Guardan todo lo que había en pantalla, incluidos datos de una sesión local; pesan y nada las borra; dejarlas fuera es reversible y meterlas no |
| Capturas de pantalla en vez de pantallas vivas | Envejecen con cada commit, no muestran estados ni transiciones y exigen un navegador automatizado, que es una dependencia nueva |
| Un script que cada producto incluye en desarrollo, en vez del intermediario | Obliga a modificar el producto y a mantener ese script en cada stack. Queda como plan B si un servidor de desarrollo no funciona a través del intermediario |
| Estado en una base de datos local o en un servicio en la nube | Los agentes no lo leen sin una herramienta más, no viaja con las ramas y no sobrevive a la sesión de la misma forma que un archivo versionado |
| Que el visor le hable directo a los agentes | En Claude Code solo la sesión principal le habla a un subagente; además abriría un segundo canal de decisiones sin registro en el backlog |
| Que todo comentario pase por la cola de aprobación del orquestador | Un color o un texto no necesita priorización; la espera rompe el ritmo de revisión, que es lo que se quiere recuperar |
| Skill de instancia, copiada a cada producto | La opera una persona desde varios repos: mismo criterio que `orquestar-pb` |
| Una aplicación aparte, fuera de P60 | Sumaría una instalación y un ciclo de versiones propios; hoy basta con python3, que P60 ya exige |
| Colaboración en línea, varias personas sobre el mismo tablero al mismo tiempo | Fuera del alcance de la apuesta. Varias personas trabajan por ramas y merge, cada una en su máquina |

## Consecuencias

- Habilita: revisar el producto como flujos, con prototipos y pantallas reales en un mismo lugar, y devolver feedback
  anclado sin pasar por el terminal; que un agente reciba, junto con el comentario, lo que la persona vio; ver las
  pantallas de cada rama mientras se construyen; que un producto con varios repos tenga un solo tablero; que el ida y
  vuelta de diseño quede versionado junto a la especificación.
- Sacrifica: el framework deja de distribuir solo Markdown y un script. Ahora lleva un servidor local y código de
  navegador que hay que mantener y probar, sin CI. El mapa es un artefacto más que puede quedar desactualizado. El
  repo de contexto deja de ser solo lectura durante el Build, en una carpeta. Con el tablero en el repo de contexto,
  el archivo de una pantalla ya no va en el mismo commit que su código.
- Deuda asumida: el tablero en el repo de contexto y los varios orígenes están diseñados y **sin construir**; lo
  construido y probado es el modo de respaldo. El intermediario se probó solo con Astro y Vite y no sirve respuestas
  en streaming; los estados que piden sesión o datos reales se declaran no reproducibles; las copias de pantalla no
  se versionan, así que un comentario que cruza de máquina llega sin la suya; la skill llega en español; un producto
  sin repo de contexto no puede juntar dos repos de código en un tablero; el template del repo de contexto todavía no
  nombra `p60/creative-board/`.
- Seguridad: el intermediario quita, solo en local, las cabeceras que impiden mostrar la app dentro del lienzo. No
  debe exponerse fuera de `127.0.0.1` ni usarse contra un entorno que no sea de desarrollo. Una copia de pantalla
  puede contener datos de la sesión local: por eso no se versiona.
- Revisitar cuando: un servidor de desarrollo de uso común no funcione a través del intermediario; se necesite
  colaboración en línea; el mantenimiento del visor pese más que su uso; los comentarios versionados pesen en el repo
  de contexto; o aparezca una tercera skill global con código, lo que pediría un estándar de pruebas para scripts de
  skills.

## Estado

`proposed` — recoge las decisiones estructurales del PRD Maestro de la épica `creative-board`, de su prueba técnica y
de la corrección de hogar de la persona responsable (2026-11-10). Pasa a `accepted` cuando la persona responsable lo
acepte, después de implementar el tablero en el repo de contexto, de la prueba en un producto real y antes de publicar
la skill.

## Changelog
| Version | Date | Author | Description |
|---------|------|--------|-------------|
| 0.1 | 2026-11-10 | Claude Fable 5.2 (Spec-Driven-Development) | Creación en `proposed`, junto con el `SKILL.md` de `creative-board`. |
| 0.2 | 2026-11-10 | Claude Fable 5.2 (Spec-Driven-Development) | Reescrito con la decisión de hogar de la persona responsable: el tablero pertenece al producto y vive en el repo de contexto cuando existe; varios orígenes; ruteo por origen; ramas del repo de contexto. El tablero en el repo de código queda como alternativa descartada y como modo de respaldo. Sigue en `proposed`. |
