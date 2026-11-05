# orquestar-pb

Skill de Claude Code que convierte una sesión en un lead de producto y técnico: mantiene un backlog en archivos,
reparte el trabajo aprobado a agentes en paralelo, integra, prepara la revisión humana y lleva lo validado a producción.

Nació de operar un producto real: más de 100 ítems llegaron a producción en una semana, con varios agentes en paralelo
y una sola persona aprobando. Casi todas sus reglas vienen de algo que salió mal, y están escritas con su motivo.

## Instalación

Se distribuye con P60 y se instala a pedido, en tus skills globales (no en cada repo):

```
p60 skills add orquestar-pb
```

Después, `p60 self-update` la mantiene al día. Para quitarla: `p60 skills remove orquestar-pb`. Sin el CLI de
P60, copia esta carpeta en `~/.claude/skills/orquestar-pb/`.

Abre Claude Code en tu proyecto y escribe `/orquestar-pb`. La primera vez revisa el repo, hace hasta 5 preguntas y
crea `backlog/` con un `PERFIL.md`. Todo lo propio del proyecto queda en ese archivo; la skill no se edita por proyecto.

**Dos modos, no excluyentes.** En **construcción directa** el backlog manda y un ítem con criterios verificables es
la spec; si hay context repo, lo usa para diseñar mejor. En **ciclo completo** consume el ciclo de vida de P60: traza al
OST, cita el Iteration PRD y deja experimentos y ship/no-ship a sus skills. El modo se infiere de cada pedido y se
anuncia; lo cambias cuando quieras (`references/ciclo-completo.md`).

**Requisitos:** Claude Code, git con worktrees y Python 3.9 o superior, sin dependencias. Está escrita en español.

## Qué trae

| Archivo | Para qué |
|---|---|
| `SKILL.md` | El método: arranque, vuelta de trabajo, entrada, despacho, cierre y retorno |
| `orquestar-pb.spec.md` | El contrato de la skill dentro de P60 |
| `references/estados.md` | Ciclo de vida del ítem, vías y entrada de pedidos |
| `references/comunicacion.md` | Aprobación por lotes, reglas de escritura y qué hacer cuando algo sale mal |
| `references/ciclo-completo.md` | Elegir el modo; ciclo completo: OST, Iteration PRD, guardas y vuelta al context repo |
| `references/criterios.md` | Prioridad, paralelo o cola, capacidad, definiciones de listo y terminado |
| `references/entrega.md` | Lotes o continuo, revisión humana, interruptores, migraciones y producción |
| `references/primer-uso.md` | Cómo se instala en un proyecto |
| `scripts/backlog.py` | Crear y mover ítems, tablero generado, métricas y chequeo de deriva |
| `templates/` | Ítem, perfil, revisión, decisiones y punto de retorno |

## Ideas centrales

- **El método y el proyecto van separados.** Una regla nueva se escribe en el perfil en el mismo turno.
- **El estado se genera.** Si un tablero se mantiene a mano, se desactualiza; el script lo genera y `chequeo` avisa.
- **La atención humana es el recurso más escaso.** Se agrupa lo que se pide: un archivo de decisiones, una revisión por lote.
- **Terminar antes que empezar, y medir el resultado.** A los 7 días se mira si lo entregado sirvió.
- **Cualquier sesión puede morir.** Un punto de retorno permite seguir sin leer el chat.
