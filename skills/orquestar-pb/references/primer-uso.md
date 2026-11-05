# Primer uso en un proyecto

Corre esto una sola vez, cuando el proyecto no tiene `backlog/PERFIL.md`. El objetivo es dejar el orquestador
funcionando en una conversación de ~15 minutos, sin pedirle a nadie que llene un formulario.

## 1. Descubre antes de preguntar

Lee lo que el repo ya responde y anota de dónde salió cada dato:

- Lenguaje, gestor de paquetes y comandos de test, lint y build (`package.json`, `Makefile`, `pyproject.toml`, …).
- Instrucciones del proyecto (`CLAUDE.md`, `README`, documentación de contribución).
- CI y despliegue (`.github/workflows/`, `.gitlab-ci.yml`, …): qué corre solo, qué es manual, qué comparte estado o
  turno con otra cosa.
- Migraciones y su herramienta, si hay base de datos.
- Interruptores de funcionalidad, si existen.
- Backlog o documento de estrategia previos.
- Quién más trabaja en el repo: `git shortlog -sn --since=30.days HEAD`, `git worktree list`, PRs abiertos.
- **Context repo P60:** `p60/_framework/VERSION` en este repo, o un repo hermano que lo tenga y sea de **este**
  producto (su nombre, su README o el `producto:` de `p60/_framework/config.yaml` lo nombran, por ejemplo
  `../<producto>-context`). Si hay un hermano P60 y no puedes saber si es de este producto, pregúntalo. Si lo hay, propón `contexto:` con su ruta; el modo se
  decide después, pedido a pedido (`references/ciclo-completo.md` §1). Si no lo hay, deja `contexto:` vacío y no hace
  falta mencionar P60.

Un perfil con rutas o comandos inventados desactiva en silencio la detección de choques, así que verifica cada ruta
y cada comando antes de escribirlo: **córrelo** y confirma que los tests se ejecutan de verdad (más de 0).

## 2. Pregunta solo lo que el repo no sabe

Máximo 5 preguntas, cada una con tu propuesta por defecto. Normalmente bastan estas:

1. Quién aprueba alcance y producción, y cuándo suele estar disponible.
2. Dónde quiere validar: en local o en un entorno compartido.
3. Modo de entrega: **lotes** por defecto si el CI tiene cuota o se valida en local; **continuo** si el CI es barato,
   hay entorno de validación automático e interruptores (`references/entrega.md`).
4. Si puedes lanzar producción tú con autorización por deploy, o la lanza esa persona.
5. Qué nunca debe pasar en este proyecto, además de lo que ya trae el perfil.

## 3. Crea la estructura

```
backlog/
  BACKLOG.md        «Para ti» + bloque generado por el script
  PERFIL.md         desde templates/perfil.md
  aprendizajes.md
  items/
  epicas/
  decisiones/
  revisiones/
```

`BACKLOG.md` parte con `# Backlog` y el bloque **Para ti** de `references/comunicacion.md` §2 (ese bloque ya trae su
título); el script agrega el tablero debajo. `aprendizajes.md` parte con `# Aprendizajes` y suma una entrada `## AAAA-MM-DD` por lote.

**Dónde vive `backlog/`:** en la copia principal del repo, la que usa el orquestador. Los worktrees no lo traen si no
está commiteado, así que los encargos citan el perfil y el ítem por **ruta absoluta**. Si se versiona, propón cómo
(un commit propio en la rama principal con autorización, o excluirlo del CI) y anótalo en el perfil.

Después corre `scripts/backlog.py tablero --escribir` y `scripts/backlog.py chequeo`. Si el repo ignora archivos o
filtra rutas en CI, agrega `backlog/**` a las exclusiones para que editar el backlog no gaste CI ni dispare despliegues.

Si ya existía un backlog en otro formato, propone migrarlo por tandas: conviértelo solo si la persona responsable
aprueba el mapeo de estados.

## 4. Confirma y arranca

Muestra el perfil resumido en 10 líneas o menos, señala qué supusiste y pide una sola confirmación. Con eso, sigue
el flujo normal de `SKILL.md`.
