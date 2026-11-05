---
title: "[PRODUCTO] — Experimentation pipeline"
type: pipeline
status: active
created: [FECHA]
---

# Experimentation pipeline

> Live status of experiments. Designed in Handoff with `disenar-experimento` (pre-registered threshold, no exceptions; an experiment is recommended, never required), launched after Build and decided with `decision-ship` (human decision). One row per experiment.

| ID | Feature | Method | Launched | Cutoff | Status | Decision |
|----|---------|--------|----------|--------|--------|----------|

*States: designed → running → read → decided. The decision and its criterion live in the experiment doc (`experimentos/EXP-NN-*.md`).*
