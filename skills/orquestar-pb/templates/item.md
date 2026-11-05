---
id: BL-NNN
titulo: ""
tipo: historia        # epica | historia | fix | chore
via: null             # evidencia | mantenimiento | urgencia | apuesta (ver references/estados.md §2)
acepta: null          # quién acepta el riesgo; obligatorio salvo en via: evidencia
padre: null
estado: borrador      # ver el ciclo de vida en SKILL.md
creado: AAAA-MM-DD
actualizado: AAAA-MM-DD
valor: {estrategico: null, urgencia: null, habilita: null}
tamano: null          # XS | S | M | L
riesgo: null          # bajo | medio | alto
puntaje: null
toca: []              # rutas o áreas reales del repo, entre comillas si llevan corchetes o paréntesis
depende_de: []
asignacion: {carril: null, agente: null, worktree: null, rama: null}
lote: null
trazabilidad: {objetivo: null, origen: null, evidencia: [], spec: null}   # objetivo: nodo OST u objetivo; spec: Iteration PRD (ciclo completo)
retrabajos: 0
prs: []
release: null
resultado: {senal: null, revisar: null, observado: null, experimento: null}   # experimento: EXP-NN (ciclo completo)
historial: []
---

## Problema / intención

## Resultado esperado

## Criterios de aceptación

- [ ]

## Fuera de alcance

## Preguntas abiertas

## Registro

- AAAA-MM-DD — creado (origen).
