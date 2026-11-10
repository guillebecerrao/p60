# creative-board

Skill de Claude Code que levanta un tablero local en el navegador: los prototipos y las pantallas reales de tu
producto en un lienzo, conectados como flujos, donde dejas comentarios anclados a lo que ves. Cada comentario llega a
quien corresponde, sin escribir el feedback en el terminal: los de una app, a los agentes que la construyen, a través
de `orquestar-pb`; los de un prototipo, a quien lo itera junto a su PRD.

**El tablero es del producto, no de un repo.** Si tu producto tiene repo de contexto P60, el tablero vive ahí y junta
los prototipos con las pantallas de todas tus apps, estén en uno o en varios repos de código. Si no tiene, vive en el
repo de código. La regla está en `references/contrato.md` §2.1.

Es una **apuesta** en `draft`. El tablero en el repo de contexto, con varios orígenes, el ruteo por origen, los
identificadores al azar y el orden manual de pantallas están construidos y probados en pruebas automáticas y en un
navegador sobre un producto de prueba; el tablero de un solo repo de código sigue como modo de respaldo. Falta probarla
en un producto real.

## Instalación

Se distribuye con P60 y se instala a pedido, en tus skills globales (no en cada repo). Necesita `orquestar-pb`, que es
el canal hacia los agentes:

```
p60 skills add orquestar-pb
p60 skills add creative-board
```

Después, `p60 self-update` las mantiene al día. Para quitarla: `p60 skills remove creative-board`. Sin el CLI de P60,
copia esta carpeta en `~/.claude/skills/creative-board/`.

Es opcional por repo de código. Al iniciar, `orquestar-pb` la ofrece una sola vez y anota la respuesta en
`backlog/PERFIL.md`. Si dices que sí, el primer uso reconoce cómo se levanta tu app, arma el primer mapa de pantallas y
te lo muestra para que lo corrijas en el mismo tablero. También funciona en un producto que ya tiene ramas abiertas y
agentes trabajando.

**Requisitos:** Claude Code, git con worktrees, Python 3.9 o superior y un navegador. Sin dependencias: no instala
paquetes ni usa un navegador automatizado. Solo local: escucha en `127.0.0.1`. Está escrita en español.

## Probarla con el producto de ejemplo

Para ver cómo se trabaja con el tablero antes de usarlo en tu producto:

```
python3 ~/.claude/skills/creative-board/scripts/cb_demo.py
```

Arma en una carpeta temporal «Plato Listo», una app de maqueta para pedir comida, con su tablero: tres flujos, casos
de borde, comentarios en cada estado y un carril con una pantalla cambiada y una nueva. Empieza por la franja «Empieza
aquí»: ocho láminas que explican el flujo de trabajo y qué probar. No toca ningún repo tuyo; al terminar imprime cómo
cerrarlo. En el ejemplo no hay agentes conectados: lo que comentes queda enviado.

## Qué trae

| Archivo | Para qué |
|---|---|
| `SKILL.md` | Qué hace quien orquesta un repo de código, quien trabaja en el repo de contexto, quien construye una pantalla y quien recibe un comentario |
| `creative-board.spec.md` | El contrato de la skill dentro de P60 |
| `references/primer-uso.md` | Los cinco pasos para empezar, en un producto nuevo o con trabajo en vuelo; sumar un repo; mudar el tablero al repo de contexto |
| `references/contrato.md` | Dónde vive el tablero y el formato de cada archivo: orígenes, mapa, pantalla, comentario, ronda, perfil, estado local |
| `references/interfaz.md` | Comandos de `cb.py`, servidor del visor y mensajes entre el lienzo y las pantallas |
| `scripts/cb.py` | El comando: abrir y cerrar el visor, chequeo del mapa, sincronizar, y el canal del orquestador |
| `scripts/cb_hogar.py` | La regla de hogar, los orígenes, qué atiende cada sesión y los identificadores: lo importan todos los demás |
| `scripts/cb_canal.py`, `cb_comentarios.py`, `cb_carriles.py` | Canal del orquestador, comentarios y rondas, carriles por rama y origen |
| `scripts/visor/` | La página del lienzo y el script que se agrega a cada pantalla |
| `scripts/cb_demo.py`, `demo/` | Producto de ejemplo con guía: una app de maqueta para pedir comida, su tablero ya armado y ocho láminas que explican el flujo de trabajo |
| `scripts/tests/` | Pruebas del hogar, el canal, los comentarios, los carriles, el visor y el ejemplo |

El lado del orquestador (esperar envíos, tomarlos, rutearlos) está en `references/creative-board.md` de `orquestar-pb`.

## Ideas centrales

- **Pantallas vivas, no capturas.** El tablero muestra tu app corriendo en local, a través de un intermediario que no
  modifica el producto.
- **Todo en archivos, junto a la especificación.** El mapa y los comentarios sobreviven a la sesión, los lee cualquier
  agente y, en el repo de contexto, cada persona los trabaja en su rama y entran por merge.
- **Varios orígenes, un solo tablero.** Cada pantalla dice de qué app o de qué prototipo viene, y un flujo puede
  cruzarlos. Cada comentario se rutea según el origen de su pantalla.
- **Un comentario lleva lo que viste.** Guarda el elemento, una copia de la pantalla y el commit: no depende de que su
  ancla siga existiendo.
- **Dos caminos.** `ahora` para un ajuste acotado, que sale al guardarlo; `ronda` para lo grande, que sale junto.
- **El mapa se mantiene al terminar.** Quien crea o cambia una pantalla actualiza su archivo; `cb.py chequeo` avisa
  de lo que falta.
- **El equipo ordena el lienzo.** Lo que se acomoda queda en `posiciones.json`, versionado con el tablero, y ningún agente lo toca.
- **Solo tú verificas.** Ningún agente puede marcar un comentario como verificado.
