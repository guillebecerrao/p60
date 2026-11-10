---
proyecto: NOMBRE
contexto:              # context repo P60 (el modo se infiere de cada pedido, ver references/ciclo-completo.md §1): . si p60/ vive aquí, ../producto-context si está separado; vacío si no hay
revisado: AAAA-MM-DD   # última vez que se contrastó con cómo se trabaja de verdad
---

# Perfil de orquestación

> Todo lo propio de este proyecto vive aquí; el método vive en la skill. Si una regla cambia, se edita este archivo
> en el mismo turno: una regla que queda solo en el chat o en la memoria de una sesión se pierde para las demás.

## Personas

- **Responsable:** nombre. Aprueba alcance, valida y autoriza producción.
- **Otras personas o sesiones que tocan el repo:** …
- **Idioma y tono:** …
- **Disponibilidad:** cuándo suele revisar y desde dónde.

## Repo y verificación

- **Rama principal:** main
- **Crear un worktree:** `git worktree add ../<repo>-<slug> -b <tipo>/<slug> origin/main` (sin remoto: `main`)
- **Verificación liviana (corre en cada carril):** …
- **Verificación pesada (un carril a la vez):** …
- **Levantar el entorno local:** …
- **Base de datos local por carril:** …

## Entornos

| Entorno | Refleja | Cómo se despliega | Quién | Cómo verificar qué quedó sirviendo |
|---|---|---|---|---|
| local | la rama | … | orquestador | … |
| validación | … | … | … | … |
| producción | … | … | … | … |

## Entrega

- **Modo:** lotes | continuo (ver `references/entrega.md`)
- **Dónde valida la persona responsable:** local | entorno compartido
- **Quién mergea a la rama principal y con qué condición:** …
- **Lo incompleto se oculta con:** interruptor de … | no aplica

## Producción

- **Quién la lanza:** responsable | orquestador con autorización por deploy
- **Preparación:** respaldo, migraciones, secretos, …
- **Orden de los pasos y qué no puede correr junto:** …
- **Migraciones:** solo expandir / otra regla

## Recursos

- **Carriles máximos:** 3 (súbelo con evidencia, no por ambición)
- **Máquina:** RAM y CPU disponibles, umbrales si difieren de los de `references/criterios.md`.
- **CI:** cuota o presupuesto, dónde verlo, costo aproximado por corrida.
- **Otros límites:** …

## Riesgo

- **Zonas calientes (riesgo ≥ medio):** rutas reales del repo.
- **Riesgo alto (carril exclusivo):** autenticación, pagos, datos personales, infraestructura, …

## Prohibido sin orden explícita

- Desplegar a producción, tocar secretos o datos de producción.
- Enviar comunicaciones reales a personas fuera de una lista permitida.
- Reescribir historia compartida o escribir directo en la rama principal.
- …

## Estrategia

- **Fuente:** ruta al documento de estrategia, objetivos u OKR. Con `contexto:`, el OST del context repo.
- **Calendario que manda:** fechas externas que ordenan prioridades.
- **Commits en el context repo (ciclo completo):** quién commitea lo que el orquestador escribe al cerrar un lote.

## Creative Board

<!-- Opcional. Si no existe, orquestar-pb lo ofrece una vez (references/creative-board.md §1). Formato: creative-board/references/contrato.md §9. -->

- **Activado:** sí | no (AAAA-MM-DD, motivo)
- **Origen:** `app` <!-- con repo de contexto separado: el id de esta app en origenes.json -->
- **Levantar la app:** `comando con {puerto}, escuchando en 127.0.0.1`
- **Carpeta de la app:** `.`
- **Listar rutas:** `comando que imprime una ruta por línea, empezando con /`
- **Puerto:** <!-- opcional: puerto fijo de la base si otra app la llama por uno conocido -->
- **Espera de arranque:** 60
- **Tope de servidores:** 3
- **Analítica a bloquear:** por defecto

<!-- Una app más en el mismo repo: otra sección `## Creative Board: <id>` con las mismas claves menos Activado, Origen y Tope. -->

## Dónde queda cada cosa

- **Punto de retorno:** `backlog/RETORNO.md`
- **Revisiones:** `backlog/revisiones/`
- **Decisiones:** `backlog/decisiones/`
- **Tablero visual:** URL, si existe.

## Reglas decididas

| Fecha | Regla | Por qué |
|---|---|---|
