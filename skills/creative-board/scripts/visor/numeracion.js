/* Creative Board: número corto de cada comentario del tablero (BL-035). Lógica pura, sin DOM, para probarla con node.
   «#1, #2…» por fecha de creación (desempate estable por id). Se deriva al vuelo: no se guarda nada. El id CB-… sigue
   siendo la referencia de agentes y CLI; en la interfaz queda en el tooltip. */
(function (raiz) {
  'use strict';

  // `lista` = comentarios [{id, creado}]. Devuelve {id: n}, n desde 1.
  function numerar(lista) {
    var o = (lista || []).slice().sort(function (a, b) {
      var x = String(a.creado || ''), y = String(b.creado || '');
      return x < y ? -1 : (x > y ? 1 : (a.id < b.id ? -1 : (a.id > b.id ? 1 : 0)));
    }), m = {};
    o.forEach(function (c, i) { m[c.id] = i + 1; });
    return m;
  }

  var api = { numerar: numerar };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else raiz.CBNumeracion = api;
})(typeof window !== 'undefined' ? window : this);
