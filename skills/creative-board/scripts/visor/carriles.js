/* Creative Board: carriles (interfaz.md §5, «Carriles»). JavaScript sin paso de compilación y sin dependencias.

   Qué hace, sobre lo que ya dibuja `lienzo.js` (se apoya en `window.CB`):
   - Debajo del mapa de la base, una banda por carril con las pantallas que esa rama agrega o cambia, agrupadas
     bajo su ítem `BL-NNN`. Cada pantalla que la rama cambia va junto a su versión integrada (la de la base).
   - Cada tarjeta lleva `carril` ({id, item, rol, servidor}); `lienzo.js` la carga desde el intermediario de ESE
     carril, no desde el de la base, así las pantallas no se mezclan.
   - Cabecera de cada banda y panel «Carriles» de la barra: estado del servidor del carril y botones para abrirlo
     (levanta su servidor de desarrollo) o cerrarlo.
   - Avisa al servidor qué carriles tiene a la vista, para que apague los que nadie mira (`POST /api/carriles/vista`).
   Los datos llegan en `estado.carriles.carriles[]` (contrato.md §8), con `pantallas_detalle` (extensión: la
   definición de cada pantalla tal como la ve la rama). */
(function () {
  'use strict';
  var CB = window.CB;
  if (!CB) return;                                  // lienzo.js no cargó o se redirigió
  var h = CB.h, $ = CB.$, S = CB.S;

  // Mismas medidas que `lienzo.js` (unidades del mundo = píxeles CSS de las pantallas).
  var HUECO_X = 200, HUECO_Y = 320, TITULO_Y = 560, SEP_BANDAS = 460, ANCHO_MAX_BANDA = 9000;
  var AVISO_VISTA_MS = 5000;

  var TEXTO_ESTADO = { apagado: 'apagado', levantando: 'levantando…', vivo: 'vivo', error: 'con error', 'en-construccion': 'en construcción' };

  function carriles(estado) { return (estado && estado.carriles && estado.carriles.carriles) || []; }

  function etiqueta(c) {
    return c.item ? c.item + (c.titulo ? ' · ' + c.titulo : '') : c.rama;
  }

  // Pantallas de un carril en el orden en que se dibujan: las que agrega, luego las que cambia (cada una con su
  // versión integrada a la izquierda). Los prototipos no se muestran: su origen son archivos de la base.
  function pantallasDe(c, estado) {
    var detalle = {}, columnas = [], omitidas = 0;
    (c.pantallas_detalle || []).forEach(function (p) { detalle[p.id] = p; });
    var base = {};
    estado.pantallas.forEach(function (p) { if (!p.retirada) base[p.id] = p; });
    function poner(p, rol) {
      if (!p || p.retirada) return;
      if (p.origen.tipo === 'prototipo') { omitidas++; return; }
      columnas.push({ p: p, rol: rol });
    }
    (c.pantallas.agrega || []).forEach(function (id) { poner(detalle[id], 'carril'); });
    (c.pantallas.cambia || []).forEach(function (id) {
      if (base[id]) poner(base[id], 'integrada');
      poner(detalle[id], 'carril');
    });
    return { columnas: columnas, omitidas: omitidas };
  }

  function claveDe(c, col, t) { return c.id + ':' + (col.rol === 'integrada' ? '=' : '') + col.p.id + '@' + t; }

  function layoutCarriles(lay, estado) {
    var capa = $('capa-carriles');
    capa.textContent = '';
    if (!estado.mapa) return;
    var T = estado.mapa.tamanos, ordenT = Object.keys(T);
    var servidorBase = estado.carriles.base.servidor;
    var y = lay.cards.length ? lay.alto + SEP_BANDAS : 0;

    carriles(estado).forEach(function (c) {
      var r = pantallasDe(c, estado);
      if (!r.columnas.length) return;                 // sin pantallas que mostrar: solo aparece en el panel

      // columnas; si la banda se pasa de ancho, sigue en otra fila (igual que los flujos de la base)
      var trozos = [], actual = [], w = 0;
      r.columnas.forEach(function (col) {
        var cw = Math.max.apply(null, col.p.tamanos.map(function (t) { return T[t] ? T[t].ancho : 0; }));
        if (actual.length && w + HUECO_X + cw > ANCHO_MAX_BANDA) { trozos.push(actual); actual = []; w = 0; }
        w += (actual.length ? HUECO_X : 0) + cw;
        actual.push({ col: col, cw: cw });
      });
      trozos.push(actual);

      var banda = { nombre: etiqueta(c), n: r.columnas.filter(function (k) { return k.rol === 'carril'; }).length, y: y, ancho: 0 };
      var cy = y + TITULO_Y;
      trozos.forEach(function (trozo) {
        var xs = [], x = 0;
        trozo.forEach(function (k) { xs.push(x); x += k.cw + HUECO_X; });
        banda.ancho = Math.max(banda.ancho, x - HUECO_X);
        ordenT.filter(function (t) { return trozo.some(function (k) { return k.col.p.tamanos.indexOf(t) >= 0 && T[t]; }); })
          .forEach(function (t) {
            var filaAlto = 0;
            trozo.forEach(function (k, i) {
              if (k.col.p.tamanos.indexOf(t) < 0 || !T[t]) return;
              var integrada = k.col.rol === 'integrada';
              var ref = { id: c.id, item: c.item, rol: k.col.rol, servidor: integrada ? servidorBase : c.servidor };
              lay.cards.push({ key: claveDe(c, k.col, t), p: k.col.p, t: t, x: xs[i], y: cy, w: T[t].ancho, h: T[t].alto, carril: ref });
              filaAlto = Math.max(filaAlto, T[t].alto);
            });
            cy += filaAlto + HUECO_Y;
          });
      });
      lay.bandas.push(banda);
      lay.ancho = Math.max(lay.ancho, banda.ancho);
      dibujarControl(capa, c, banda, r.omitidas);
      y = cy - HUECO_Y + SEP_BANDAS;
      lay.alto = y - SEP_BANDAS;
    });
  }
  CB.alLayout.push(layoutCarriles);

  // ---- controles --------------------------------------------------------------------------------------------------
  function abrir(c) { return accion(c, 'abrir'); }
  function cerrar(c) { return accion(c, 'cerrar'); }
  function accion(c, que) {
    return CB.post('/api/carriles/' + encodeURIComponent(c.id) + '/' + que, {})
      .then(function (r) { return r.json(); })
      .catch(function () { /* el indicador de conexión ya avisa */ })
      .then(function () { CB.refrescar(); });
  }

  function botonDe(c) {
    var s = c.servidor.estado;
    if (s === 'vivo' || s === 'levantando') return h('button', { texto: 'Cerrar', title: 'Apaga el servidor de este carril', onclick: function () { cerrar(c); } });
    return h('button', { clase: 'on', texto: s === 'apagado' ? 'Abrir' : 'Reintentar',
      title: 'Levanta el servidor de desarrollo de esta rama en su propio puerto', onclick: function () { abrir(c); } });
  }

  function chipDe(c) {
    var s = c.servidor;
    return h('span', { clase: 'estado-carril ' + s.estado, texto: TEXTO_ESTADO[s.estado] || s.estado,
      title: s.error || (s.puerto ? 'servidor :' + s.puerto + ' · intermediario :' + s.intermediario : '') });
  }

  function dibujarControl(capa, c, banda, omitidas) {
    var d = h('div', { clase: 'carril-ctl' },
      h('span', { clase: 'rama', texto: 'rama ' + c.rama }), chipDe(c), botonDe(c));
    if (c.origen_pantallas === 'rutas') d.appendChild(h('span', { clase: 'nota', texto: 'anterior a Creative Board: pantallas por comparación de rutas' }));
    if (omitidas) d.appendChild(h('span', { clase: 'nota', texto: omitidas + ' prototipo' + (omitidas === 1 ? '' : 's') + ' sin mostrar' }));
    if (c.servidor.aviso && c.servidor.estado !== 'vivo') d.appendChild(h('span', { clase: 'nota aviso', texto: c.servidor.aviso }));
    if (c.aviso) d.appendChild(h('span', { clase: 'nota aviso', texto: c.aviso }));
    d.style.left = '0px';
    d.style.top = (banda.y + TITULO_Y - 330) + 'px';     // sobre el título de la banda, que es lo que va a su altura
    capa.appendChild(d);
  }

  // ---- panel «Carriles» de la barra -----------------------------------------------------------------------------------
  var boton = h('button', { clase: 'chip', id: 'btn-carriles', texto: 'carriles: 0', title: 'Ramas en curso y sus servidores' });
  var panel = h('aside', { id: 'panel-carriles', hidden: '' });
  panel.hidden = true;
  $('barra').insertBefore(boton, $('btn-errores'));
  $('escenario').appendChild(panel);
  ['pointerdown', 'wheel', 'dblclick'].forEach(function (ev) {          // el panel no mueve ni acerca el lienzo
    panel.addEventListener(ev, function (e) { e.stopPropagation(); }, { passive: true });
  });
  boton.onclick = function () { panel.hidden = !panel.hidden; };

  function pintarPanel(estado) {
    var lista = carriles(estado), vivos = lista.filter(function (c) { return c.servidor.estado === 'vivo' || c.servidor.estado === 'levantando'; }).length;
    var tope = estado.perfil && estado.perfil.tope;
    boton.textContent = 'carriles: ' + lista.length + (vivos ? ' · ' + vivos + ' abiertos' : '');
    boton.className = 'chip' + (lista.some(function (c) { return c.servidor.estado === 'vivo'; }) ? ' vivo' : '');
    panel.textContent = '';
    panel.appendChild(h('h3', { texto: 'Carriles' + (tope ? ' · tope de servidores: ' + tope + ' (la base cuenta)' : '') }));
    if (!lista.length) {
      panel.appendChild(h('p', { clase: 'vacio', texto: 'No hay ramas en curso: ningún worktree aparte de la base.' }));
      return;
    }
    var ul = h('ul');
    lista.forEach(function (c) {
      var n = c.pantallas.agrega.length, m = c.pantallas.cambia.length;
      var li = h('li', {}, h('b', { texto: etiqueta(c) }), h('span', { clase: 'det', texto: ' · ' + c.rama + ' · ' + n + ' nuevas, ' + m + ' cambiadas' }),
        chipDe(c), botonDe(c));
      if (c.servidor.aviso && c.servidor.estado !== 'vivo') li.appendChild(h('div', { clase: 'nota aviso', texto: c.servidor.aviso }));
      if (c.servidor.error && c.servidor.estado !== 'vivo') li.appendChild(h('pre', { texto: c.servidor.error.slice(-400) }));
      if (c.item && !n && !m) li.appendChild(h('div', { clase: 'nota', texto: 'Sin pantallas nuevas ni cambiadas por ahora.' }));
      ul.appendChild(li);
    });
    panel.appendChild(ul);
  }
  CB.alEstado.push(pintarPanel);

  // ---- qué carriles se ven ---------------------------------------------------------------------------------------------
  // El servidor apaga los carriles que nadie mira y elige a quién apagar con esto (contrato.md §8).
  function avisarVistos() {
    if (!S.estado) return;
    var ids = {};
    if (!document.hidden) {
      var e = $('escenario').getBoundingClientRect();
      S.tarjetas.forEach(function (f) {
        var r = f.el.getBoundingClientRect();
        if (r.right < e.left || r.left > e.right || r.bottom < e.top || r.top > e.bottom) return;
        ids[f.carril && f.carril.rol !== 'integrada' ? f.carril.id : 'base'] = true;
      });
    }
    CB.post('/api/carriles/vista', { vistos: Object.keys(ids) }).catch(function () {});
  }
  setInterval(avisarVistos, AVISO_VISTA_MS);
  CB.alEstado.push(function () { setTimeout(avisarVistos, 300); });
  document.addEventListener('visibilitychange', avisarVistos);
})();
