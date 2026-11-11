/* Creative Board: scroll sincronizado entre las tarjetas hermanas de una pantalla (BL-037). Lógica pura, sin DOM, para
   probarla con node. La sirve el lienzo (/visor/scrollpareja.js) y el intermediario la agrega a pantalla.js.

   Equivalencia por contenido: la pantalla que se desplaza informa el elemento con `id` que cruza su borde superior y qué
   fracción de él ya pasó; la hermana se lleva ese mismo elemento a su borde superior. Sin ancla común, por proporción. */
(function (raiz) {
  'use strict';

  // `cands` = [{id, top, h}] en coordenadas de documento; `y` = desplazamiento actual; `max` = desplazamiento máximo.
  // Elige el elemento más pequeño (el más específico) que contiene el borde superior. Devuelve {id, f, p}:
  // f = fracción del elemento ya recorrida (null sin ancla), p = proporción del desplazamiento total.
  function ancla(cands, y, max) {
    var mejor = null;
    (cands || []).forEach(function (c) {
      if (!c || !c.id || !(c.h > 0) || c.top > y + 1 || c.top + c.h <= y + 1) return;
      if (!mejor || c.h < mejor.h) mejor = c;
    });
    var p = max > 0 ? Math.min(1, Math.max(0, y / max)) : 0;
    return mejor ? { id: mejor.id, f: Math.min(1, Math.max(0, (y - mejor.top) / mejor.h)), p: p } : { id: null, f: null, p: p };
  }

  // Dónde debe quedar la hermana. `hallado` = {top, h} del mismo id en ella, o null si no existe; `max` = su máximo.
  function destino(a, hallado, max) {
    if (!a || !(max >= 0)) return null;
    var y = a.id && hallado && hallado.h > 0 && a.f != null ? hallado.top + a.f * hallado.h : a.p * max;
    return Math.round(Math.min(max, Math.max(0, y)));
  }

  // Un mensaje de scroll es válido si trae lo que se espera (viene de otra ventana: no se confía).
  function valido(m) {
    return !!m && (m.id === null || typeof m.id === 'string') && isFinite(m.p) && (m.id === null || isFinite(m.f));
  }

  // La hermana de una tarjeta: misma pantalla y mismo carril, otro tamaño. `fichas` = [{key, p:{id}, t, carril:{id,rol}|null}].
  function hermana(fichas, ficha) {
    var cid = function (f) { return f.carril ? f.carril.id + '/' + f.carril.rol : ''; };
    var r = (fichas || []).filter(function (f) { return f !== ficha && f.p.id === ficha.p.id && f.t !== ficha.t && cid(f) === cid(ficha); });
    return r[0] || null;
  }

  var api = { ancla: ancla, destino: destino, valido: valido, hermana: hermana };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else raiz.CBScrollPareja = api;
})(typeof window !== 'undefined' ? window : this);
