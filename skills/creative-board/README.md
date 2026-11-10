# creative-board

Skill de Claude Code que levanta un tablero local en el navegador: las pantallas reales de tu producto en un lienzo,
conectadas como flujos, donde dejas comentarios anclados a lo que ves. Los comentarios llegan a los agentes que
construyen a través de `orquestar-pb`, sin escribir el feedback en el terminal.

Es una **apuesta** en `draft`: funciona de punta a punta en pruebas automáticas y falta probarla en un producto real.

## Instalación

Se distribuye con P60 y se instala a pedido, en tus skills globales (no en cada repo). Necesita `orquestar-pb`, que es
el canal hacia los agentes:

```
p60 skills add orquestar-pb
p60 skills add creative-board
```

Después, `p60 self-update` las mantiene al día. Para quitarla: `p60 skills remove creative-board`. Sin el CLI de P60,
copia esta carpeta en `~/.claude/skills/creative-board/`.

Es opcional por proyecto. Al iniciar, `orquestar-pb` la ofrece una sola vez y anota la respuesta en
`backlog/PERFIL.md`. Si dices que sí, el primer uso reconoce cómo se levanta tu app, arma el primer mapa de pantallas y
te lo muestra para que lo corrijas en el mismo tablero. También funciona en un producto que ya tiene ramas abiertas y
agentes trabajando.

**Requisitos:** Claude Code, git con worktrees, Python 3.9 o superior y un navegador. Sin dependencias: no instala
paquetes ni usa un navegador automatizado. Solo local: escucha en `127.0.0.1`. Está escrita en español.

## Qué trae

| Archivo | Para qué |
|---|---|
| `SKILL.md` | Qué hace quien orquesta, quien construye una pantalla y quien recibe un comentario |
| `creative-board.spec.md` | El contrato de la skill dentro de P60 |
| `references/primer-uso.md` | Los cinco pasos para empezar, en un producto nuevo o con trabajo en vuelo |
| `references/contrato.md` | Formato de cada archivo de `creative-board/`: mapa, pantalla, comentario, ronda, perfil |
| `references/interfaz.md` | Comandos de `cb.py`, servidor del visor y mensajes entre el lienzo y las pantallas |
| `scripts/cb.py` | El comando: abrir y cerrar el visor, chequeo del mapa, sincronizar, y el canal del orquestador |
| `scripts/cb_canal.py`, `cb_comentarios.py`, `cb_carriles.py` | Canal del orquestador, comentarios y rondas, carriles por rama |
| `scripts/visor/` | La página del lienzo y el script que se agrega a cada pantalla |
| `scripts/tests/` | Pruebas del canal, los comentarios y los carriles |

El lado del orquestador (esperar envíos, tomarlos, rutearlos) está en `references/creative-board.md` de `orquestar-pb`.

## Ideas centrales

- **Pantallas vivas, no capturas.** El tablero muestra tu app corriendo en local, a través de un intermediario que no
  modifica el producto.
- **Todo en archivos, en el repo de código.** El mapa y los comentarios sobreviven a la sesión y los lee cualquier agente.
- **Un comentario lleva lo que viste.** Guarda el elemento, una copia de la pantalla y el commit: no depende de que su
  ancla siga existiendo.
- **Dos caminos.** `ahora` para un ajuste acotado, que sale al guardarlo; `ronda` para lo grande, que sale junto.
- **El mapa se mantiene al terminar.** Quien crea o cambia una pantalla actualiza su archivo; `cb.py chequeo` avisa
  de lo que falta.
- **Solo tú verificas.** Ningún agente puede marcar un comentario como verificado.
