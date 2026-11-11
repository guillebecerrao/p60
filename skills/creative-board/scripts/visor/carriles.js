/* Creative Board: carriles (interfaz.md §5, «Carriles»). JavaScript sin paso de compilación y sin dependencias.

   Qué hace, sobre lo que ya dibuja `lienzo.js` (se apoya en `window.CB`):
   - Debajo del mapa de la base, una banda por carril con las pantallas que esa rama agrega o cambia, agrupadas
     bajo su ítem `BL-NNN`. Cada pantalla que la rama cambia va junto a su versión integrada (la de la base).
   - Cada tarjeta lleva `carril` ({id, item, rol, servidor}); `lienzo.js` la carga desde el intermediario de ESE
     carril, no desde el de la base, así las pantallas no se mezclan.
   - Cabecera de cada banda y panel «Carriles» de la barra: estado del servidor del carril y botones para abrirlo
     (levanta su servidor de desarrollo) o cerrarlo.
   - Avisa al servidor qué carriles tiene a la vista, para que apague los que nadie mira (`POST /api/carriles/vista`).
   - «Aprobar» en la cabecera del carril: pide al orquestador integrar la rama a la principal. El tablero no ejecuta git:
     la solicitud viaja por el canal (`POST /api/aprobaciones`; contrato.md §8.1) y el carril muestra en qué va.
   Los datos llegan en `estado.carriles.carriles[]` (contrato.md §8), con `pantallas_detalle` (extensión: la
   definición de cada pantalla tal como la ve la rama). */
(function () {
  'use strict';
  var CB = window.CB;
  if (!CB) return;                                  // lienzo.js no cargó o se redirigió
  var h = CB.h, $ = CB.$, S = CB.S;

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
      if (CB.origenDe(p) !== (c.origen || 'app')) return;       // el carril de un origen solo muestra pantallas de ese origen
      columnas.push({ p: p, rol: rol });
    }
    (c.pantallas.agrega || []).forEach(function (id) { poner(detalle[id], 'carril'); });
    (c.pantallas.cambia || []).forEach(function (id) {
      if (base[id]) poner(base[id], 'integrada');
      poner(detalle[id], 'carril');
    });
    return { columnas: columnas, omitidas: omitidas };
  }

  function claveDe(c, col, t) { return (c.origen && c.origen !== 'app' ? c.origen + '/' : '') + c.id + ':' + (col.rol === 'integrada' ? '=' : '') + col.p.id + '@' + t; }

  // Una banda por carril, debajo de las de la base. La distribución (parejas de tamaños, filas, alturas) la hace
  // `CB.agregarBanda`, igual que para los flujos; aquí solo se dice qué columnas lleva y con qué servidor.
  function layoutCarriles(lay, estado) {
    if (!estado.mapa) return;
    carriles(estado).forEach(function (c) {
      var servidorBase = CB.servidorBase(c.origen || 'app');
      var r = pantallasDe(c, estado);
      if (!r.columnas.length) return;                 // sin pantallas que mostrar: solo aparece en el panel
      CB.agregarBanda(lay, {
        nombre: etiqueta(c) + (estado.hogar && estado.hogar.modo === 'contexto' ? ' · ' + ((estado.origenes.filter(function (o) { return o.id === c.origen; })[0] || {}).nombre || c.origen) : ''), clase: 'carril', controles: control(c, r.omitidas, estado),
        n: r.columnas.filter(function (k) { return k.rol === 'carril'; }).length,
        columnas: r.columnas.map(function (col) {
          var integrada = col.rol === 'integrada';
          return { p: col.p, clave: function (t) { return claveDe(c, col, t); },
                   carril: { id: c.id, origen: c.origen || 'app', item: c.item, rol: col.rol, servidor: integrada ? servidorBase : c.servidor } };
        }),
      });
    });
  }
  CB.alLayout.push(layoutCarriles);

  // ---- controles --------------------------------------------------------------------------------------------------
  function abrir(c) { return accion(c, 'abrir'); }
  function cerrar(c) { return accion(c, 'cerrar'); }
  function accion(c, que) {
    return CB.post('/api/carriles/' + encodeURIComponent(c.id) + '/' + que, { origen: c.origen || 'app' })
      .then(function (r) { return r.json(); })
      .catch(function () { /* el indicador de conexión ya avisa */ })
      .then(function () { CB.refrescar(); });
  }

  // Interruptor de encendido: muestra el estado del servidor de la rama (apagado, levantando, vivo, error).
  var AYUDA_SERVIDOR = 'Levanta la app de esta rama en un servidor de desarrollo en tu máquina, en su propio puerto. Consume memoria: del orden de cientos de MB, según la app. Apágalo cuando termines.';
  function botonDe(c) {
    var s = c.servidor.estado, encendido = s === 'vivo' || s === 'levantando';
    var sw = h('button', { clase: 'interruptor' + (encendido ? ' on' : '') + (s === 'levantando' ? ' levantando' : ''), role: 'switch', 'aria-checked': encendido ? 'true' : 'false',
      'aria-label': 'Servidor de la rama ' + c.rama, title: encendido ? 'Apaga el servidor de desarrollo de esta rama y libera la memoria que usaba' : AYUDA_SERVIDOR,
      onclick: function () { encendido ? cerrar(c) : abrir(c); } }, h('span', { clase: 'perilla' }));
    var texto = { apagado: 'Apagado', levantando: 'Levantando…', vivo: 'Vivo', error: 'Error', 'en-construccion': 'En construcción', 'sin-repo': 'Sin repo' }[s] || s;
    var d = h('span', { clase: 'srv ' + s, title: AYUDA_SERVIDOR }, sw, h('span', { clase: 'srv-txt', texto: texto }));
    if (s === 'error') d.appendChild(h('button', { clase: 'reintentar', texto: 'Reintentar', title: 'Vuelve a levantar el servidor de esta rama', onclick: function () { abrir(c); } }));
    return d;
  }

  function chipDe(c) {
    var s = c.servidor;
    return h('span', { clase: 'estado-carril ' + s.estado, texto: TEXTO_ESTADO[s.estado] || s.estado,
      title: s.error || (s.puerto ? 'servidor :' + s.puerto + ' · intermediario :' + s.intermediario : '') });
  }

  // ---- aprobar un carril (contrato.md §8.1) --------------------------------------------------------------------------------
  // La última solicitud de este carril (el servidor ya descarta las retiradas): pedida, tomada, hecha o rechazada.
  function aprobacionDe(estado, c) {
    // Una aprobación ya cerrada (hecha o rechazada) solo cuenta si la rama no avanzó después: con commits nuevos, el
    // carril vuelve a ofrecer «Aprobar» para lo que falta integrar.
    return ((estado && estado.aprobaciones) || []).filter(function (a) {
      if (a.carril !== c.id || (a.origen || 'app') !== (c.origen || 'app')) return false;
      var cerrada = a.estado === 'hecha' || a.estado === 'rechazada';
      return !(cerrada && c.commit && a.commit && a.commit !== c.commit);
    })[0] || null;
  }

  function nombreDePantalla(c, id, estado) {
    var p = (c.pantallas_detalle || []).concat(estado.pantallas || []).filter(function (x) { return x.id === id; })[0];
    return p && p.nombre && p.nombre !== id ? p.nombre + ' (' + id + ')' : id;
  }

  // Comentarios del carril sin cerrar: los mismos que cuenta el servidor al guardar la solicitud.
  function comentariosAbiertos(c, estado) {
    return (estado.comentarios || []).filter(function (x) {
      if ((x.contexto || {}).carril !== c.id || !(x.origen == null || x.origen === (c.origen || 'app'))) return false;
      var u = x.historial[x.historial.length - 1];
      return !(x.estado === 'verificado' || (x.estado === 'ya-no-aplica' && u && u.rol === 'builder'));
    });
  }

  function lista(titulo, ids, c, estado) {
    var d = h('div', { clase: 'ap-linea' }, h('b', { texto: titulo + ' ' + ids.length + (ids.length === 1 ? ' pantalla' : ' pantallas') }));
    if (ids.length) d.appendChild(h('div', { clase: 'ap-det', texto: ids.map(function (i) { return nombreDePantalla(c, i, estado); }).join(' · ') }));
    return d;
  }

  var modal = null;
  function cerrarModal() { if (modal) { modal.remove(); modal = null; } document.removeEventListener('keydown', alTeclear, true); }
  function alTeclear(e) { if (e.key === 'Escape') { e.stopPropagation(); cerrarModal(); } }

  function confirmarAprobar(c) {
    cerrarModal();
    var estado = S.estado, abiertos = comentariosAbiertos(c, estado);
    var error = h('p', { clase: 'ap-error', hidden: '' });
    var ok = h('button', { clase: 'on', texto: 'Aprobar', onclick: function () {
      ok.disabled = true; error.hidden = true;
      CB.post('/api/aprobaciones', { origen: c.origen || 'app', carril: c.id })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (r) {
          if (!r.ok) { error.textContent = r.d.error || 'No se pudo pedir la aprobación'; error.hidden = false; ok.disabled = false; return; }
          cerrarModal(); CB.refrescar();
        })
        .catch(function () { error.textContent = 'No se pudo hablar con el servidor'; error.hidden = false; ok.disabled = false; });
    } });
    var caja = h('div', { clase: 'ap-caja', role: 'dialog', 'aria-label': 'Aprobar carril' },
      h('h3', { texto: 'Aprobar ' + etiqueta(c) }),
      h('p', { clase: 'ap-linea', texto: 'Al aprobar, el orquestador integrará la rama ' + c.rama + ' a la rama principal, en local. No despliega ni hace push: producción es una autorización aparte.' }),
      lista('Agrega', c.pantallas.agrega || [], c, estado),
      lista('Cambia', c.pantallas.cambia || [], c, estado),
      h('div', { clase: 'ap-linea' }, h('b', { texto: 'Comentarios abiertos en esta rama: ' + abiertos.length }),
        h('div', { clase: 'ap-det', texto: abiertos.length ? 'Siguen abiertos y pasan a la base cuando la rama se integra.' : 'Ninguno.' })),
      error,
      h('div', { clase: 'ap-acciones' }, h('button', { texto: 'Cancelar', onclick: cerrarModal }), ok));
    modal = h('div', { id: 'ap-modal', clase: 'ap-fondo', onclick: function (e) { if (e.target === modal) cerrarModal(); } }, caja);
    ['pointerdown', 'wheel', 'dblclick', 'keydown'].forEach(function (ev) { modal.addEventListener(ev, function (e) { e.stopPropagation(); }, { passive: true }); });
    document.body.appendChild(modal);
    document.addEventListener('keydown', alTeclear, true);
    ok.focus();
  }

  function retirar(a) {
    return CB.post('/api/aprobaciones/' + encodeURIComponent(a.id) + '/retirar', {})
      .catch(function () { /* el indicador de conexión ya avisa */ })
      .then(function () { CB.refrescar(); });
  }

  // Qué muestra el carril de su aprobación, y con qué botón.
  function aprobacion(c, a) {
    if (!a || a.estado === 'rechazada') {
      var cont = [h('button', { clase: 'on aprobar', texto: a ? 'Aprobar de nuevo' : 'Aprobar', title: 'Pide al orquestador integrar esta rama a la principal (local; no despliega)', onclick: function () { confirmarAprobar(c); } })];
      if (a) cont.unshift(h('span', { clase: 'nota aviso', texto: 'Aprobación rechazada: ' + ((a.cierre && a.cierre.nota) || 'sin motivo') }));
      return cont;
    }
    if (a.estado === 'pedida') return [h('span', { clase: 'estado-carril aprobado', texto: 'aprobado, esperando al orquestador', title: 'La solicitud ' + a.id + ' espera a que el orquestador la tome' }),
      h('button', { texto: 'Retirar', title: 'Cancela la solicitud mientras nadie la haya tomado', onclick: function () { retirar(a); } })];
    if (a.estado === 'tomada') return [h('span', { clase: 'estado-carril aprobado', texto: 'aprobado, integrando…', title: 'La tomó ' + ((a.tomada || {}).por || 'el orquestador') })];
    return [h('span', { clase: 'estado-carril aprobado', texto: 'integrada: el carril se retira solo', title: 'El orquestador dio la solicitud por hecha' })];
  }

  // ---- comentarios de la rama (contrato.md §8.2) ---------------------------------------------------------------------
  // El servidor entrega `c.comentarios` (ids): los del carril por `contexto.carril` o por commits de la rama en su hilo.
  function comentariosDe(c, estado) {
    var ids = c.comentarios || [], todos = {};
    (estado.comentarios || []).forEach(function (x) { todos[x.id] = x; });
    var lista = ids.map(function (i) { return todos[i]; }).filter(Boolean);
    var abierto = !!(S.abiertosCarril && S.abiertosCarril[c.origen + '/' + c.id]);
    var caja = h('div', { clase: 'carril-coms' });
    var btn = h('button', { clase: 'coms-n', texto: lista.length + (lista.length === 1 ? ' comentario' : ' comentarios'), 'aria-expanded': abierto ? 'true' : 'false',
      title: 'Comentarios que esta rama atendió o en los que se comentó',
      onclick: function () { S.abiertosCarril = S.abiertosCarril || {}; S.abiertosCarril[c.origen + '/' + c.id] = !abierto; CB.refrescar(); } });
    if (!lista.length) btn.disabled = true;
    caja.appendChild(btn);
    if (abierto && lista.length) {
      var ul = h('ul', { clase: 'coms-lista' });
      lista.forEach(function (x) {
        ul.appendChild(h('li', {}, h('button', { clase: 'com-ir', title: 'Ir al comentario y a su pantalla', onclick: function () { if (CB.abrirComentario) CB.abrirComentario(x); } },
          h('span', { clase: 'com-num', title: x.id, texto: CB.numeroDe ? CB.numeroDe(x) : x.id }),
          h('span', { clase: 'com-estado', texto: CB.nombreEstadoComentario ? CB.nombreEstadoComentario(x) : x.estado }),
          h('span', { clase: 'com-texto', texto: (x.texto || '').slice(0, 90) + ((x.texto || '').length > 90 ? '…' : '') }))));
      });
      caja.appendChild(ul);
    }
    return caja;
  }

  // Controles del carril: van en la cabecera de su banda, bajo el nombre (los ubica `lienzo.js`).
  function control(c, omitidas, estado) {
    var d = h('div', { clase: 'carril-ctl' },
      h('span', { clase: 'rama', texto: 'rama ' + c.rama }), botonDe(c), comentariosDe(c, estado));
    var ap = h('div', { clase: 'carril-aprobar' });
    aprobacion(c, aprobacionDe(estado, c)).forEach(function (e) { ap.appendChild(e); });
    d.appendChild(ap);
    if (c.origen_pantallas === 'rutas') d.appendChild(h('span', { clase: 'nota', texto: 'anterior a Creative Board: pantallas por comparación de rutas' }));
    if (omitidas) d.appendChild(h('span', { clase: 'nota', texto: omitidas + ' prototipo' + (omitidas === 1 ? '' : 's') + ' sin mostrar' }));
    if (c.servidor.aviso && c.servidor.estado !== 'vivo') d.appendChild(h('span', { clase: 'nota aviso', texto: c.servidor.aviso }));
    if (c.aviso) d.appendChild(h('span', { clase: 'nota aviso', texto: c.aviso }));
    return d;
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
    var tope = estado.perfil && estado.perfil.tope;        // en un hogar en contexto, el tope del hogar (origenes.json)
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
        botonDe(c));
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
        var o = CB.origenDe(f.p);
        ids[f.carril && f.carril.rol !== 'integrada' ? ((f.carril.origen || 'app') + '/' + f.carril.id) : 'base:' + o] = true;
        if (!f.carril || f.carril.rol === 'integrada') ids.base = true;
      });
    }
    CB.post('/api/carriles/vista', { vistos: Object.keys(ids) }).catch(function () {});
  }
  setInterval(avisarVistos, AVISO_VISTA_MS);
  CB.alEstado.push(function () { setTimeout(avisarVistos, 300); });
  document.addEventListener('visibilitychange', avisarVistos);
})();
