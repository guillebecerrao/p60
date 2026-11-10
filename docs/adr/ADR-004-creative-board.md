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

# ADR-004 — Creative Board: tablero local de pantallas vivas y comentarios anclados

> Cuarta decisión estructural del framework. Incorpora `creative-board`, la segunda skill global, que ADR-002 dejó
> como condición para revisitar. Está en `proposed`: la acepta la persona responsable del framework.

## Contexto

Quien construye con `orquestar-pb` revisa lo entregado abriendo la app y devuelve su feedback escribiendo en el
terminal: «en la pantalla de registro, el botón de abajo…». Ese feedback pierde el contexto visual, obliga al
orquestador a adivinar a qué elemento se refiere y no deja ver el producto como un conjunto de flujos.

Creative Board es un tablero local donde la persona builder ve las pantallas reales de su producto, deja comentarios
anclados a lo que ve y esos comentarios llegan a los agentes. Para existir obliga a decidir cuatro cosas que afectan
al framework y no solo a una skill: dónde vive su estado, cómo se muestran las pantallas, quién le habla a los agentes
y cómo se distribuye.

**Vía declarada: apuesta.** No hay evidencia de usuarios ni nodo en el OST; nace de la necesidad de quien construye
con el framework y la acepta la persona responsable. Antes de escribir código se hizo una prueba técnica sobre un
producto real (un sitio con Astro y Vite): el intermediario local, las anclas de elemento y la copia de pantalla se
sostuvieron, con límites conocidos.

## Decisión

1. **Todo el estado vive en archivos, en el repo de código.** La carpeta `creative-board/` va en la raíz del repo de
   código, junto a `backlog/` y fuera de `p60/`, por la misma razón que el backlog (ADR-002, decisión 3): es estado
   operativo de Build, cambia varias veces al día y lo leen los trabajadores. Mapa, pantallas, comentarios y rondas se
   versionan; las copias de pantalla y el estado de la máquina no. Nada depende de la memoria de una sesión ni de que
   el visor esté abierto. Nada se borra: una pantalla se retira y un comentario se cierra.
2. **Pantallas vivas a través de un intermediario local.** El tablero muestra la app real corriendo en local, no
   capturas. Para poder señalar elementos, un intermediario en `127.0.0.1` reenvía la app y agrega un script a cada
   página; la recarga en caliente pasa por él sin bloquearse. **El producto no se modifica para verse en el tablero.**
   El servidor escucha solo en la máquina local, rechaza escrituras de cualquier origen que no sea el propio lienzo,
   bloquea por defecto la analítica del producto y nunca escribe fuera de `creative-board/`.
3. **El orquestador es el único canal hacia los agentes.** Creative Board no lanza agentes ni escribe en `backlog/`:
   cada comentario pasa por `orquestar-pb`, que lo toma (un solo orquestador por comentario), lo entrega y devuelve el
   estado. En el camino `ahora` el orquestador es un **paso directo**: no prioriza, no reescribe y no pide aprobación,
   porque un comentario enviado vale como palabra de la persona responsable para un ajuste. En el camino `ronda` sí
   ordena, y un cambio de alcance sigue pidiendo aprobación. Solo la persona builder marca un comentario como
   `enviado`, `reabierto` o `verificado`, y solo desde el tablero.
4. **Skill global con sus scripts dentro.** `creative-board` es `scope: global` (ADR-002, decisión 6): acompaña a una
   persona, no se copia a las instancias y se instala con `p60 skills add creative-board`. Lleva el visor y sus
   comandos en `scripts/`, en Python 3 de la biblioteca estándar y JavaScript sin paso de compilación. No agrega
   dependencias a P60: sin paquetes y sin navegador automatizado. El CLI no cambia: ya instala cualquier skill global
   con su carpeta completa.
5. **Opcional por proyecto, ofrecida una sola vez.** `orquestar-pb` la ofrece al iniciar si el perfil no dice nada y
   anota la respuesta en `backlog/PERFIL.md`. Sin la sección, o con `Activado: no`, `orquestar-pb` se comporta igual
   que antes. Un producto en marcha la adopta con un protocolo de primer uso que no exige rehacer las ramas abiertas.
6. **El mapa se mantiene como parte de terminar.** Quien crea o cambia una pantalla actualiza su archivo en la misma
   rama; el orquestador lo exige en cada encargo y `cb.py chequeo` compara el mapa con las rutas reales como red de
   seguridad.

## Alternativas consideradas

| Alternativa | Por qué no |
|-------------|------------|
| Capturas de pantalla en vez de pantallas vivas | Envejecen con cada commit, no muestran estados ni transiciones y exigen un navegador automatizado, que es una dependencia nueva |
| Un script que cada producto incluye en desarrollo, en vez del intermediario | Obliga a modificar el producto y a mantener ese script en cada stack. Queda como plan B si un servidor de desarrollo no funciona a través del intermediario |
| Estado en una base de datos local o en un servicio en la nube | Los agentes no lo leen sin una herramienta más, no viaja con las ramas y no sobrevive a la sesión de la misma forma que un archivo versionado |
| Estado dentro de `p60/` | Mezcla estado operativo de alta frecuencia con contexto; en repos separados queda lejos de los trabajadores (misma razón que el backlog en ADR-002) |
| Que el visor le hable directo a los agentes | En Claude Code solo la sesión principal le habla a un subagente; además abriría un segundo canal de decisiones sin registro en el backlog |
| Que todo comentario pase por la cola de aprobación del orquestador | Un color o un texto no necesita priorización; la espera rompe el ritmo de revisión, que es lo que se quiere recuperar |
| Skill de instancia, copiada a cada producto | Se usa en el repo de código y la opera quien orquesta: mismo criterio que `orquestar-pb` |
| Una aplicación aparte, fuera de P60 | Sumaría una instalación y un ciclo de versiones propios; hoy basta con python3, que P60 ya exige |
| Colaboración en línea entre varias personas | Fuera del alcance de la apuesta: es local, de una persona o tríada. La numeración correlativa de comentarios supone un solo visor por proyecto |

## Consecuencias

- Habilita: revisar el producto como flujos y devolver feedback anclado sin pasar por el terminal; que un agente
  reciba, junto con el comentario, lo que la persona vio; ver las pantallas de cada rama mientras se construyen.
- Sacrifica: el framework deja de distribuir solo Markdown y un script. Ahora lleva un servidor local y código de
  navegador que hay que mantener y probar, sin CI. El mapa es un artefacto más que puede quedar desactualizado.
- Deuda asumida: el intermediario se probó solo con Astro y Vite y no sirve respuestas en streaming; los estados que
  piden sesión o datos reales se declaran no reproducibles; las copias de pantalla no se versionan, así que quien
  clona el repo ve los comentarios sin ellas; la skill llega en español; no resiste a dos personas comentando en
  clones distintos a la vez.
- Seguridad: el intermediario quita, solo en local, las cabeceras que impiden mostrar la app dentro del lienzo. No
  debe exponerse fuera de `127.0.0.1` ni usarse contra un entorno que no sea de desarrollo.
- Revisitar cuando: un servidor de desarrollo de uso común no funcione a través del intermediario; se necesite
  colaboración entre varias personas; el mantenimiento del visor pese más que su uso; o aparezca una tercera skill
  global con código, lo que pediría un estándar de pruebas para scripts de skills.

## Estado

`proposed` — recoge las decisiones estructurales del PRD Maestro de la épica `creative-board` y de su prueba técnica
(2026-11-10). Pasa a `accepted` cuando la persona responsable lo acepte, después de la prueba en un producto real y
antes de publicar la skill.

## Changelog
| Version | Date | Author | Description |
|---------|------|--------|-------------|
| 0.1 | 2026-11-10 | Claude Fable 5.2 (Spec-Driven-Development) | Creación en `proposed`, junto con el `SKILL.md` de `creative-board`. |
