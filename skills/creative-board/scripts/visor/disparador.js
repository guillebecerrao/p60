/* Creative Board: de dónde sale cada flecha (BL-029). Lógica pura, sin DOM, para que se pueda probar con node.

   Una transición declara en el mapa qué la dispara: `desde = {selector, texto}` o `null` (contrato.md §4, «Transiciones»).
   La pantalla (pantalla.js, mensaje cb:cajas) mide ese elemento en su propia página; aquí se decide, con esa caja,
   dónde nace la flecha y qué se dice de ella. Una sola fuente de verdad: el selector del mapa, medido en vivo.

   Una `caja` es {x, y, w, h} en píxeles de la ventana de la pantalla, o `null` si el selector no existe o no se ve. */
(function (raiz) {
  'use strict';

  var TEXTO_AUTOMATICA = 'automática';
  var AYUDA_AUTOMATICA = 'Sin elemento que la dispare: el mapa no distingue entre una redirección y un tiempo';
  var AYUDA_NO_ENCONTRADO = 'No se encontró el elemento que la dispara: la pantalla pudo cambiar. Revisa `desde.selector` en el mapa';

  // Dónde nace la flecha. `tarjeta` = {x, y, w, h} en el mundo; `caja` = la medida por la pantalla.
  // Devuelve null si no hay caja o su centro queda fuera de la ventana visible de la tarjeta; si no, el centro del
  // elemento en el mundo y su caja recortada a la tarjeta (para resaltarlo).
  function salida(tarjeta, caja) {
    if (!tarjeta || !caja || !(caja.w > 0) || !(caja.h > 0)) return null;
    var cx = caja.x + caja.w / 2, cy = caja.y + caja.h / 2;
    if (cx < 0 || cy < 0 || cx > tarjeta.w || cy > tarjeta.h) return null;
    var x1 = Math.max(0, caja.x), y1 = Math.max(0, caja.y);
    var x2 = Math.min(tarjeta.w, caja.x + caja.w), y2 = Math.min(tarjeta.h, caja.y + caja.h);
    return { x: tarjeta.x + cx, y: tarjeta.y + cy, anillo: { x: tarjeta.x + x1, y: tarjeta.y + y1, w: x2 - x1, h: y2 - y1 } };
  }

  // Qué se muestra en la etiqueta. `medida` es true cuando la pantalla ya contestó para esa tarjeta.
  //   modo 'elemento' : nace del elemento · 'borde' : sale del borde sin aviso (aún sin medir) ·
  //   'automatica'    : `desde` es null · 'perdida': hay selector pero no se encontró.
  function describir(con, caja, medida, tarjeta) {
    var d = con.desde;
    if (!d) return { modo: 'automatica', texto: TEXTO_AUTOMATICA, ayuda: AYUDA_AUTOMATICA, aviso: false };
    var texto = d.texto || con.id;
    if (!medida) return { modo: 'borde', texto: texto, ayuda: '', aviso: false };
    if (salida(tarjeta, caja)) return { modo: 'elemento', texto: texto, ayuda: '', aviso: false };
    return { modo: 'perdida', texto: texto, ayuda: AYUDA_NO_ENCONTRADO, aviso: true };
  }

  // Camino de la flecha: del elemento sale derecho hacia el borde por donde ya salía la ruta de siempre (pts[0]), a la
  // altura del elemento (o a su misma x si la ruta sale por arriba o por abajo). Si el primer tramo de la ruta corre en
  // esa misma dirección, se desplaza a la altura del elemento para no volver atrás; si no, se desliza por el borde.
  function conSalida(pts, punto, tarjeta) {
    if (!punto || !pts || !pts.length) return pts;
    var p0 = pts[0], cerca = function (a, b) { return Math.abs(a - b) < 1; };
    var lateral = cerca(p0.x, tarjeta.x) || cerca(p0.x, tarjeta.x + tarjeta.w);
    var vertical = cerca(p0.y, tarjeta.y) || cerca(p0.y, tarjeta.y + tarjeta.h);
    var r = [{ x: punto.x, y: punto.y }];
    if (lateral || vertical) {
      var eje = lateral ? 'y' : 'x', otro = lateral ? 'x' : 'y';          // eje que se mantiene = posición del elemento
      var borde = {}; borde[otro] = p0[otro]; borde[eje] = punto[eje];
      r.push(borde);
      var p1 = pts[1];
      if (p1 && pts.length > 2 && cerca(p1[eje], p0[eje])) {              // primer tramo paralelo: se corre a la altura
        var q = {}; q[otro] = p1[otro]; q[eje] = punto[eje];
        r.push(q);
        r = r.concat(pts.slice(2));
      } else r = r.concat(pts);
    } else r = r.concat(pts);
    return r.filter(function (p, i) { return !i || Math.abs(p.x - r[i - 1].x) > 0.5 || Math.abs(p.y - r[i - 1].y) > 0.5; });
  }

  // Los selectores distintos que la pantalla `id` debe medir.
  function selectoresDe(pantalla) {
    var vistos = {}, lista = [];
    ((pantalla && pantalla.conexiones) || []).forEach(function (c) {
      var s = c.desde && c.desde.selector;
      if (typeof s === 'string' && s && !vistos[s]) { vistos[s] = true; lista.push(s); }
    });
    return lista;
  }

  var api = { salida: salida, describir: describir, conSalida: conSalida, selectoresDe: selectoresDe };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else raiz.CBDisparador = api;
})(typeof window !== 'undefined' ? window : this);
