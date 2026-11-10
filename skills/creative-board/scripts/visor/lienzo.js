/* Creative Board: página del lienzo. JavaScript sin paso de compilación y sin dependencias.

   Qué hace:
   - Pide `/api/estado` y dibuja las pantallas del mapa como un lienzo que se mueve y se acerca.
   - Cada pantalla (<id>@<tamano>) es un iframe con el tamaño real que dice el mapa, servido por el intermediario
     (interfaz.md §3), que carga al entrar en la vista y no se descarga al salir.
   - Dibuja las conexiones entre pantallas y se actualiza solo con `/api/eventos`.
   - Habla con cada pantalla por postMessage: cb:lista, cb:preparar, cb:preparada (interfaz.md §4).

   Dónde extender (comentarios, carriles):
   - `S` es el estado de la página; `S.tarjetas` guarda una ficha por pantalla con su iframe y su elemento.
   - `alMensaje[...]` es la tabla de mensajes que llegan de las pantallas.
   - `alEstado` es la lista de funciones que se llaman cada vez que llega un estado nuevo del servidor.
   - `window.CB` expone lo necesario a otros archivos de `visor/`. */
(function () {
  'use strict';

  // El origen del lienzo es siempre 127.0.0.1: es el que las pantallas aceptan para hablarle.
  if (location.hostname === 'localhost') {
    location.replace(location.href.replace('//localhost', '//127.0.0.1'));
    return;
  }

  // ---- constantes del diseño del lienzo (unidades del mundo = píxeles CSS de las pantallas) ------------------
  var HUECO_X = 200;          // entre columnas
  var HUECO_Y = 320;          // entre filas de tamaños; incluye el espacio de las cabeceras
  var TITULO_Y = 560;         // arriba de la primera fila de un flujo: título y cabeceras
  var SEP_BANDAS = 460;       // entre flujos
  var ANCHO_MAX_BANDA = 9000; // una banda más ancha que esto continúa en otra fila
  var ZOOM_MIN = 0.02, ZOOM_MAX = 3;
  var ESPERA_SIN_RESPUESTA = 15000;

  var $ = function (id) { return document.getElementById(id); };
  function h(tag, attrs) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'texto') e.textContent = attrs[k];
      else if (k === 'clase') e.className = attrs[k];
      else if (k.slice(0, 2) === 'on') e.addEventListener(k.slice(2), attrs[k]);
      else e.setAttribute(k, attrs[k]);
    });
    for (var i = 2; i < arguments.length; i++) if (arguments[i]) e.appendChild(arguments[i]);
    return e;
  }
  function svg(tag, attrs) {
    var e = document.createElementNS('http://www.w3.org/2000/svg', tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    return e;
  }

  // ---- estado de la página -----------------------------------------------------------------------------------
  var S = {
    estado: null,                 // última respuesta de /api/estado
    layout: null,                 // { cards, bandas, ancho, alto }
    tarjetas: new Map(),          // clave <id>@<tamano> → ficha
    vista: { x: 40, y: 80, z: 0.2 },
    nuevas: new Set(),            // claves marcadas «nueva»
    clavesPrevias: null,          // claves de la última vez, para detectar las que llegan después
    completas: new Set(),         // claves cuya pantalla se muestra a página completa
    activa: null,                 // ficha que captura el mouse
    vistaFijada: false,           // true cuando ya se restauró o ajustó la vista
    refrescando: false, pendiente: false, temporizador: null, guardaVista: null,
  };
  var alEstado = [];              // otras piezas agregan funciones aquí
  var alMensaje = {};             // mensajes de las pantallas: tipo → función(ficha, mensaje)
  var alCabecera = [];            // funciones(ficha, cabecera) que se llaman cada vez que se pinta una cabecera
  var alLayout = [];              // funciones(lay, estado) que agregan tarjetas y bandas al layout (carriles.js)
  window.CB = { S: S, alEstado: alEstado, alMensaje: alMensaje, alCabecera: alCabecera, alLayout: alLayout, h: h, $: $, refrescar: refrescar };

  var escenario = $('escenario'), mundo = $('mundo');

  // ---- comunicación con el servidor --------------------------------------------------------------------------
  function post(ruta, cuerpo, opciones) {
    return fetch(ruta, Object.assign({ method: 'POST', headers: { 'Content-Type': 'application/json' },
                                       body: JSON.stringify(cuerpo) }, opciones || {}));
  }
  window.CB.post = post;

  function refrescar() {
    if (S.refrescando) { S.pendiente = true; return; }
    S.refrescando = true;
    fetch('/api/estado', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (estado) {
      aplicarEstado(estado);
    }).catch(function () { /* el indicador de conexión ya avisa */ }).then(function () {
      S.refrescando = false;
      if (S.pendiente) { S.pendiente = false; refrescar(); }
    });
  }
  function programarRefresco() {
    clearTimeout(S.temporizador);
    S.temporizador = setTimeout(refrescar, 120);     // varios archivos cambian juntos: un solo refresco
  }

  function conectarEventos() {
    var es = new EventSource('/api/eventos');
    es.addEventListener('hola', function () { conectado(true); refrescar(); });
    es.addEventListener('cambio', programarRefresco);
    es.onerror = function () { conectado(false); };
  }
  function conectado(si) {
    var chip = $('chip-vivo');
    chip.textContent = si ? '● conectado' : '○ sin conexión con el visor';
    chip.className = 'chip ' + (si ? 'vivo' : 'desconectado');
  }

  // ---- distribución: flujos en bandas, estados en columnas, tamaños en filas ---------------------------------
  function pantallasDelFlujo(pantallas, flujo, idsFlujos) {
    var propias = pantallas.filter(function (p) {
      if (p.retirada) return false;
      return flujo.id === null ? !p.flujo || idsFlujos.indexOf(p.flujo) < 0 : p.flujo === flujo.id;
    });
    var orden = flujo.orden || [];
    propias.sort(function (a, b) {
      var ia = orden.indexOf(a.id), ib = orden.indexOf(b.id);
      if (ia >= 0 && ib >= 0) return ia - ib;
      if (ia >= 0) return -1;
      if (ib >= 0) return 1;
      return a.id < b.id ? -1 : 1;
    });
    // Los casos de borde van uno al lado del otro con el mismo origen, el estado «normal» primero.
    var grupos = new Map();
    propias.forEach(function (p) {
      var k = p.origen.tipo + ':' + p.origen.valor;
      if (!grupos.has(k)) grupos.set(k, []);
      grupos.get(k).push(p);
    });
    var salida = [];
    grupos.forEach(function (g) {
      g.sort(function (a, b) { return (a.estado.nombre === 'normal' ? 0 : 1) - (b.estado.nombre === 'normal' ? 0 : 1); });
      g.forEach(function (p) { salida.push(p); });
    });
    return salida;
  }

  function calcularLayout(estado) {
    var T = estado.mapa.tamanos, ordenT = Object.keys(T);
    var flujos = estado.mapa.flujos.map(function (f) { return { id: f.id, nombre: f.nombre, orden: f.orden }; });
    var ids = flujos.map(function (f) { return f.id; });
    flujos.push({ id: null, nombre: 'Sin flujo', orden: [] });
    var cards = [], bandas = [], y = 0, ancho = 0;

    flujos.forEach(function (f) {
      var ps = pantallasDelFlujo(estado.pantallas, f, ids);
      if (!ps.length) return;
      // columnas (una por estado); si la banda se pasa de ancho, sigue en otra fila
      var trozos = [], actual = [], w = 0;
      ps.forEach(function (p) {
        var cw = Math.max.apply(null, p.tamanos.map(function (t) { return T[t].ancho; }));
        if (actual.length && w + HUECO_X + cw > ANCHO_MAX_BANDA) { trozos.push(actual); actual = []; w = 0; }
        w += (actual.length ? HUECO_X : 0) + cw;
        actual.push({ p: p, cw: cw });
      });
      trozos.push(actual);

      var banda = { nombre: f.nombre, n: ps.length, y: y, ancho: 0 };
      var cy = y + TITULO_Y;
      trozos.forEach(function (trozo) {
        var xs = [], x = 0;
        trozo.forEach(function (c) { xs.push(x); x += c.cw + HUECO_X; });
        banda.ancho = Math.max(banda.ancho, x - HUECO_X);
        ordenT.filter(function (t) { return trozo.some(function (c) { return c.p.tamanos.indexOf(t) >= 0; }); })
          .forEach(function (t) {
            var filaAlto = 0;
            trozo.forEach(function (c, i) {
              if (c.p.tamanos.indexOf(t) < 0) return;
              var clave = c.p.id + '@' + t, alto = T[t].alto;
              var ficha = S.tarjetas.get(clave);
              if (S.completas.has(clave) && ficha && ficha.alto) alto = Math.max(alto, ficha.alto);
              cards.push({ key: clave, p: c.p, t: t, x: xs[i], y: cy, w: T[t].ancho, h: alto });
              filaAlto = Math.max(filaAlto, alto);
            });
            cy += filaAlto + HUECO_Y;
          });
      });
      bandas.push(banda);
      ancho = Math.max(ancho, banda.ancho);
      y = cy - HUECO_Y + SEP_BANDAS;
    });
    var lay = { cards: cards, bandas: bandas, ancho: ancho, alto: Math.max(0, y - SEP_BANDAS) };
    alLayout.forEach(function (f) { f(lay, estado); });       // carriles: tarjetas con `carril` y sus bandas
    return lay;
  }

  // ---- tarjetas ------------------------------------------------------------------------------------------------
  var observador = new IntersectionObserver(function (entradas) {
    entradas.forEach(function (en) {
      var ficha = S.tarjetas.get(en.target.getAttribute('data-clave'));
      if (!ficha) return;
      ficha.visible = en.isIntersecting || ficha.visible;      // se carga al entrar en la vista y no se descarga
      intentarCargar(ficha);
    });
  }, { root: escenario, rootMargin: '300px' });

  function servidorBase() { return S.estado.carriles.base.servidor; }

  // Servidor de una tarjeta: el de su carril, o el de la base (la «integrada» de un carril lleva el de la base).
  function servidorDe(ficha) { return ficha.carril ? ficha.carril.servidor : servidorBase(); }

  function puertoDe(ficha) {
    if (ficha.carril) { var sc = ficha.carril.servidor; return sc.estado === 'vivo' ? sc.intermediario : null; }
    if (ficha.p.origen.tipo === 'prototipo') return S.estado.prototipos ? S.estado.prototipos.intermediario : null;
    var s = servidorBase();
    return s.estado === 'vivo' ? s.intermediario : null;
  }

  function urlDe(ficha) {
    var puerto = puertoDe(ficha), o = ficha.p.origen, consulta = '';
    (ficha.p.estado.pasos || []).forEach(function (s) { if (s.accion === 'url') consulta = s.consulta; });
    if (!puerto) return null;
    var ruta = o.tipo === 'ruta' ? o.valor : '/' + o.valor.split('/').map(encodeURIComponent).join('/');
    return 'http://127.0.0.1:' + puerto + ruta + consulta;
  }

  function firma(ficha) {
    return JSON.stringify([ficha.p.origen, ficha.p.estado]);     // sin el puerto: si la app cae, las pantallas ya cargadas se quedan
  }

  function crearFicha(c) {
    var ficha = { key: c.key, p: c.p, t: c.t, carril: c.carril || null, visible: false, iframe: null, origen: null, estadoCarga: 'espera',
                  preparado: false, alto: null, titulo: null, paso: null, sig: null, espera: null };
    ficha.cabecera = h('div', { clase: 'cabecera' });
    ficha.marco = h('div', { clase: 'marco' });
    ficha.cubierta = h('div', { clase: 'cubierta' }, h('div'));
    ficha.el = h('div', { clase: 'tarjeta', 'data-clave': c.key }, ficha.marco, ficha.cubierta, ficha.cabecera);
    ficha.el.addEventListener('dblclick', function (e) {
      if (!e.target.closest('.cabecera')) activar(ficha);
    });
    return ficha;
  }

  function pintarCabecera(ficha) {
    var p = ficha.p, tam = S.estado.mapa.tamanos[ficha.t];
    var c = ficha.cabecera;
    c.textContent = '';
    c.appendChild(h('span', { clase: 'nombre', texto: p.nombre }));
    c.appendChild(h('span', { clase: 'id', texto: ficha.key + ' · ' + tam.ancho + '×' + tam.alto }));
    if (p.estado.nombre !== 'normal') c.appendChild(h('span', { clase: 'insignia', texto: p.estado.nombre }));
    if (ficha.carril) c.appendChild(h('span', { clase: 'insignia carril', texto: ficha.carril.rol === 'integrada' ? 'integrada' : 'carril ' + ficha.carril.id }));
    if (p.item) c.appendChild(h('span', { clase: 'insignia item', texto: p.item }));
    if (S.nuevas.has(ficha.key)) {
      c.appendChild(h('span', { clase: 'insignia nueva', texto: 'nueva', title: 'Clic para quitar la marca',
        onclick: function () { S.nuevas.delete(ficha.key); pintarCabecera(ficha); ficha.el.classList.remove('nueva'); } }));
    }
    if (S.estado.novedades && S.estado.novedades.cambiadas.indexOf(p.id) >= 0) {
      c.appendChild(h('span', { clase: 'insignia cambio', texto: 'cambió', title: 'Su código cambió desde tu última visita' }));
    }
    if (ficha.paso) {
      c.appendChild(h('span', { clase: 'insignia paso', texto: 'no se pudo reproducir el estado: paso ' + ficha.paso }));
    }
    if (p.estado.reproducible) {
      c.appendChild(h('button', { texto: ficha === S.activa ? 'Soltar' : 'Usar', clase: ficha === S.activa ? 'on' : '',
        title: 'La pantalla recibe el mouse y el teclado (doble clic)', onclick: function () { activar(ficha === S.activa ? null : ficha); } }));
      c.appendChild(h('button', { texto: '↻', title: 'Recargar esta pantalla', onclick: function () { recargar(ficha); } }));
      var completa = S.completas.has(ficha.key);
      if (ficha.alto || completa) {
        c.appendChild(h('button', { texto: completa ? 'Vista' : 'Página completa', clase: completa ? 'on' : '',
          title: 'Muestra la página entera en vez de solo la ventana del tamaño', onclick: function () { alternarCompleta(ficha); } }));
      }
    }
    alCabecera.forEach(function (f) { f(ficha, c); });
    ficha.el.classList.toggle('nueva', S.nuevas.has(ficha.key));
  }

  function pintarCubierta(ficha) {
    var cub = ficha.cubierta, cont = cub.firstChild, p = ficha.p;
    var titulo = null, detalle = null, error = false;
    if (!p.estado.reproducible) {
      titulo = 'no reproducible'; detalle = p.estado.nota || '';
    } else if (ficha.estadoCarga === 'lista') {
      cub.hidden = true; return;
    } else if (!ficha.iframe) {
      var s = servidorDe(ficha);
      if (ficha.carril && ficha.carril.rol !== 'integrada' && s.estado === 'apagado') { titulo = 'carril apagado'; detalle = s.aviso || 'ábrelo en la cabecera de su banda'; }
      else if (s.estado === 'en-construccion') { titulo = 'en construcción'; detalle = s.error || 'este carril no puede correr aislado'; }
      else if (p.origen.tipo === 'prototipo' || s.estado === 'vivo') { titulo = 'pendiente'; detalle = 'se carga al entrar en la vista'; }
      else if (s.estado === 'levantando') { titulo = 'levantando la app…'; detalle = 'puerto ' + s.puerto; }
      else if (s.estado === 'error') { titulo = 'la app no responde'; detalle = (s.error || '').slice(-300); error = true; }
      else { titulo = 'la app está apagada'; }
    } else {
      titulo = ficha.sinRespuesta ? 'la pantalla no responde' : 'cargando…';
      detalle = ficha.sinRespuesta ? 'se reintenta sola cuando el servidor vuelva' : '';
    }
    cont.textContent = '';
    cont.appendChild(h('b', { texto: titulo }));
    if (detalle) cont.appendChild(detalle.indexOf('\n') >= 0 ? h('pre', { texto: detalle }) : h('span', { texto: detalle }));
    cub.className = 'cubierta' + (error ? ' error' : '');
    cub.hidden = false;
  }

  function intentarCargar(ficha) {
    if (ficha.iframe || !ficha.visible || !ficha.p.estado.reproducible) return pintarCubierta(ficha);
    var url = urlDe(ficha);
    if (!url) return pintarCubierta(ficha);
    var f = h('iframe', { src: url, name: 'cb:' + ficha.key, title: ficha.p.nombre + ' (' + ficha.key + ')', 'data-clave': ficha.key });
    f.style.width = ficha.w + 'px';
    f.style.height = ficha.h + 'px';
    ficha.iframe = f;
    ficha.origen = new URL(url).origin;
    ficha.estadoCarga = 'cargando';
    ficha.preparado = false;
    ficha.sinRespuesta = false;
    clearTimeout(ficha.espera);
    ficha.espera = setTimeout(function () {
      if (ficha.estadoCarga === 'cargando') { ficha.sinRespuesta = true; pintarCubierta(ficha); }
    }, ESPERA_SIN_RESPUESTA);
    ficha.marco.appendChild(f);
    pintarCubierta(ficha);
  }

  function descargar(ficha) {
    if (ficha.iframe) { ficha.iframe.remove(); ficha.iframe = null; }
    clearTimeout(ficha.espera);
    ficha.estadoCarga = 'espera'; ficha.preparado = false; ficha.paso = null;
  }
  function recargar(ficha) { descargar(ficha); intentarCargar(ficha); pintarCabecera(ficha); }

  function alternarCompleta(ficha) {
    if (S.completas.has(ficha.key)) S.completas.delete(ficha.key); else S.completas.add(ficha.key);
    redistribuir();
  }

  function activar(ficha) {
    if (S.activa) { S.activa.el.classList.remove('activa'); var anterior = S.activa; S.activa = null; pintarCabecera(anterior); }
    if (ficha && ficha.iframe) { S.activa = ficha; ficha.el.classList.add('activa'); pintarCabecera(ficha); }
  }

  function ubicar(ficha, c) {
    ficha.w = c.w; ficha.h = c.h;
    var s = ficha.el.style;
    s.left = c.x + 'px'; s.top = c.y + 'px'; s.width = c.w + 'px'; s.height = c.h + 'px';
    if (ficha.iframe) { ficha.iframe.style.width = c.w + 'px'; ficha.iframe.style.height = c.h + 'px'; }
  }

  function reconciliar(lay, primera) {
    var vistos = new Set();
    lay.cards.forEach(function (c) {
      var ficha = S.tarjetas.get(c.key), nueva = !ficha;
      if (nueva) {
        ficha = crearFicha(c);
        S.tarjetas.set(c.key, ficha);
        $('capa-tarjetas').appendChild(ficha.el);
        observador.observe(ficha.el);
        if (!primera) ficha.el.classList.add('entrando');
      }
      vistos.add(c.key);
      ficha.p = c.p; ficha.t = c.t; ficha.carril = c.carril || null;
      if (ficha.carril && ficha.iframe) {       // un carril que se apagó o cambió de puerto: la pantalla cargada ya no vale
        var sc = ficha.carril.servidor;
        if (sc.estado === 'apagado' || sc.estado === 'en-construccion' || (sc.intermediario && ficha.origen !== 'http://127.0.0.1:' + sc.intermediario)) descargar(ficha);
      }
      ubicar(ficha, c);
      var sig = firma(ficha);
      if (ficha.sig !== null && ficha.sig !== sig && ficha.iframe) descargar(ficha);   // cambió su origen o sus pasos
      ficha.sig = sig;
      pintarCabecera(ficha);
      intentarCargar(ficha);
    });
    S.tarjetas.forEach(function (ficha, clave) {
      if (vistos.has(clave)) return;
      observador.unobserve(ficha.el);
      if (S.activa === ficha) S.activa = null;
      descargar(ficha);
      ficha.el.remove();
      S.tarjetas.delete(clave);
    });
  }

  // ---- bandas (títulos de flujo) ---------------------------------------------------------------------------------
  function dibujarBandas(lay) {
    var capa = $('capa-bandas');
    capa.textContent = '';
    lay.bandas.forEach(function (b) {
      var t = h('div', { clase: 'banda-titulo', texto: b.nombre }, h('small', { texto: b.n + (b.n === 1 ? ' pantalla' : ' pantallas') }));
      t.style.left = '0px'; t.style.top = (b.y + TITULO_Y - 330) + 'px';
      t.style.transform = 'translateY(-100%) scale(var(--ls))';
      capa.appendChild(t);
      var l = h('div', { clase: 'banda-linea' });
      l.style.left = '0px'; l.style.top = (b.y + TITULO_Y - 320) + 'px'; l.style.width = b.ancho + 'px';
      capa.appendChild(l);
    });
  }

  // ---- conexiones ---------------------------------------------------------------------------------------------------
  function lado(a, b) {
    // Por dónde sale una conexión de `a` hacia `b`: de lado si no se solapan en horizontal, si no, por arriba o abajo.
    if (b.x >= a.x + a.w) return 'derecha';
    if (b.x + b.w <= a.x) return 'izquierda';
    return (b.y + b.h / 2) >= (a.y + a.h / 2) ? 'abajo' : 'arriba';
  }
  var OPUESTO = { derecha: 'izquierda', izquierda: 'derecha', abajo: 'arriba', arriba: 'abajo' };

  function dibujarConexiones(lay) {
    var lineas = $('capa-lineas'), etiquetas = $('capa-etiquetas');
    lineas.textContent = ''; etiquetas.textContent = '';
    var rects = new Map(lay.cards.map(function (c) { return [c.key, c]; }));
    var porId = new Map(S.estado.pantallas.map(function (p) { return [p.id, p]; }));
    var lista = [];
    S.estado.pantallas.forEach(function (p) {
      if (p.retirada) return;                                    // las conexiones hacia retiradas no se dibujan
      p.conexiones.forEach(function (con) {
        var dest = porId.get(con.hacia);
        if (!dest || dest.retirada || dest.id === p.id) return;
        p.tamanos.forEach(function (t) {
          var a = rects.get(p.id + '@' + t);
          var b = rects.get(dest.id + '@' + (dest.tamanos.indexOf(t) >= 0 ? t : dest.tamanos[0]));
          if (a && b) lista.push({ a: a, b: b, con: con, p: p, dest: dest, ladoA: lado(a, b), ladoB: OPUESTO[lado(a, b)] });
        });
      });
    });
    // Varias conexiones por el mismo lado de una tarjeta se reparten a lo largo de él.
    var ranuras = new Map();
    function anotar(clave, item, extremo) {
      if (!ranuras.has(clave)) ranuras.set(clave, []);
      ranuras.get(clave).push({ item: item, extremo: extremo });
    }
    lista.forEach(function (it) {
      anotar(it.a.key + '|' + it.ladoA, it, 'a');
      anotar(it.b.key + '|' + it.ladoB, it, 'b');
    });
    ranuras.forEach(function (grupo) {
      grupo.sort(function (u, v) {
        var cu = u.extremo === 'a' ? u.item.b : u.item.a, cv = v.extremo === 'a' ? v.item.b : v.item.a;
        return (cu.x + cu.y) - (cv.x + cv.y);
      });
      grupo.forEach(function (g, i) { g.item['ranura' + g.extremo.toUpperCase()] = (i + 1) / (grupo.length + 1); });
    });

    function punto(c, ladoC, r) {
      if (ladoC === 'derecha') return { x: c.x + c.w, y: c.y + c.h * r };
      if (ladoC === 'izquierda') return { x: c.x, y: c.y + c.h * r };
      if (ladoC === 'abajo') return { x: c.x + c.w * r, y: c.y + c.h };
      return { x: c.x + c.w * r, y: c.y };
    }
    lista.forEach(function (it) {
      var A = punto(it.a, it.ladoA, it.ranuraA), B = punto(it.b, it.ladoB, it.ranuraB);
      var k = Math.max(160, Math.hypot(B.x - A.x, B.y - A.y) * 0.35);
      var dir = { derecha: [1, 0], izquierda: [-1, 0], abajo: [0, 1], arriba: [0, -1] };
      var c1 = { x: A.x + dir[it.ladoA][0] * k, y: A.y + dir[it.ladoA][1] * k };
      var c2 = { x: B.x + dir[it.ladoB][0] * k, y: B.y + dir[it.ladoB][1] * k };
      var tipo = it.con.tipo;
      var path = svg('path', { d: 'M' + A.x + ',' + A.y + ' C' + c1.x + ',' + c1.y + ' ' + c2.x + ',' + c2.y + ' ' + B.x + ',' + B.y,
        class: tipo, 'marker-end': 'url(#flecha-' + tipo + ')' });
      var titulo = svg('title');
      titulo.textContent = it.p.id + '#' + it.con.id + ' → ' + it.dest.id + ' (' + tipo + ')' + (it.con.nota ? ' · ' + it.con.nota : '');
      path.appendChild(titulo);
      lineas.appendChild(path);
      var mx = (A.x + 3 * c1.x + 3 * c2.x + B.x) / 8, my = (A.y + 3 * c1.y + 3 * c2.y + B.y) / 8;
      var et = h('div', { clase: 'etiqueta-conexion ' + tipo, texto: (it.con.desde && it.con.desde.texto) || it.con.id,
        title: titulo.textContent });
      et.style.left = mx + 'px'; et.style.top = my + 'px';
      etiquetas.appendChild(et);
    });
  }

  // ---- vista: mover y acercar ----------------------------------------------------------------------------------------
  function aplicarVista(guardar) {
    var v = S.vista;
    mundo.style.transform = 'translate(' + v.x + 'px,' + v.y + 'px) scale(' + v.z + ')';
    mundo.style.setProperty('--ls', Math.min(1 / v.z, 6));
    mundo.classList.toggle('lejos', v.z < 0.12);
    $('btn-zoom').textContent = Math.round(v.z * 100) + ' %';
    if (guardar !== false && S.vistaFijada) {
      clearTimeout(S.guardaVista);
      S.guardaVista = setTimeout(function () {
        post('/api/visita', { lienzo: { x: v.x, y: v.y, zoom: v.z } }).catch(function () {});
      }, 800);
    }
  }
  function acercarEn(factor, cx, cy) {
    var v = S.vista, z = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, v.z * factor)), k = z / v.z;
    v.x = cx - (cx - v.x) * k; v.y = cy - (cy - v.y) * k; v.z = z;
    aplicarVista();
  }
  function centroEscenario() {
    var r = escenario.getBoundingClientRect();
    return { x: r.width / 2, y: r.height / 2, w: r.width, h: r.height };
  }
  function ajustar() {
    if (!S.layout || !S.layout.cards.length) { S.vista = { x: 40, y: 80, z: 0.5 }; return aplicarVista(); }
    var c = centroEscenario(), lay = S.layout;
    var z = Math.min((c.w - 80) / lay.ancho, (c.h - 140) / lay.alto, 1);
    z = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, z));
    S.vista = { z: z, x: (c.w - lay.ancho * z) / 2, y: Math.max(60, (c.h - lay.alto * z) / 2) };
    aplicarVista();
  }

  // Centra una pantalla (<id>@<tamano>) en el escenario; sin zoom, el que quepa.
  function irA(clave, zoom) {
    var c = S.layout && S.layout.cards.filter(function (k) { return k.key === clave; })[0];
    if (!c) return false;
    var e = centroEscenario();
    var z = zoom || Math.min(1, (e.w - 80) / c.w, (e.h - 120) / c.h);
    S.vista = { z: z, x: e.w / 2 - (c.x + c.w / 2) * z, y: e.h / 2 - (c.y + c.h / 2) * z };
    aplicarVista();
    return true;
  }
  window.CB.irA = irA;

  var arrastre = null;
  escenario.addEventListener('pointerdown', function (e) {
    if (e.button !== 0 && e.button !== 1) return;
    if (S.activa && !e.target.closest('.tarjeta.activa')) activar(null);        // clic fuera: suelta la pantalla
    if (e.target.closest('button, a, input, #panel-errores, #leyenda, .tarjeta.activa .marco')) return;
    arrastre = { x: e.clientX - S.vista.x, y: e.clientY - S.vista.y, id: e.pointerId };
    escenario.setPointerCapture(e.pointerId);
    escenario.classList.add('arrastrando');
  });
  escenario.addEventListener('pointermove', function (e) {
    if (!arrastre) return;
    S.vista.x = e.clientX - arrastre.x; S.vista.y = e.clientY - arrastre.y;
    aplicarVista();
  });
  function soltar() { arrastre = null; escenario.classList.remove('arrastrando'); }
  escenario.addEventListener('pointerup', soltar);
  escenario.addEventListener('pointercancel', soltar);
  escenario.addEventListener('wheel', function (e) {
    if (e.target.closest('#panel-errores')) return;          // el panel de errores se desplaza solo
    e.preventDefault();
    if (e.ctrlKey || e.metaKey) {                           // pellizco del trackpad o Ctrl/⌘ + rueda: acercar
      var r = escenario.getBoundingClientRect(), d = Math.max(-60, Math.min(60, e.deltaY));
      acercarEn(Math.exp(-d * 0.01), e.clientX - r.left, e.clientY - r.top);
    } else {                                                // rueda o dos dedos: mover
      var k = e.deltaMode === 1 ? 16 : 1;
      S.vista.x -= e.deltaX * k; S.vista.y -= e.deltaY * k;
      aplicarVista();
    }
  }, { passive: false });

  $('btn-mas').onclick = function () { var c = centroEscenario(); acercarEn(1.25, c.x, c.y); };
  $('btn-menos').onclick = function () { var c = centroEscenario(); acercarEn(0.8, c.x, c.y); };
  $('btn-zoom').onclick = function () { var c = centroEscenario(); acercarEn(1 / S.vista.z, c.x, c.y); };
  $('btn-ajustar').onclick = ajustar;
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') return activar(null);
    if (S.activa || e.ctrlKey || e.metaKey || e.altKey) return;
    var c = centroEscenario();
    if (e.key === '+' || e.key === '=') acercarEn(1.25, c.x, c.y);
    else if (e.key === '-') acercarEn(0.8, c.x, c.y);
    else if (e.key === '0') ajustar();
  });

  // ---- mensajes de las pantallas ----------------------------------------------------------------------------------------
  alMensaje['cb:lista'] = function (ficha, m) {
    ficha.estadoCarga = 'lista';
    clearTimeout(ficha.espera);
    ficha.alto = typeof m.alto === 'number' ? m.alto : null;
    ficha.titulo = m.titulo || null;
    pintarCubierta(ficha);
    if (!ficha.preparado) {                                     // los pasos se mandan una vez por carga del marco
      ficha.preparado = true;
      var pasos = ficha.p.estado.pasos || [];
      if (pasos.length) ficha.iframe.contentWindow.postMessage({ type: 'cb:preparar', pasos: pasos }, ficha.origen);
    }
    pintarCabecera(ficha);
  };
  alMensaje['cb:preparada'] = function (ficha, m) {
    ficha.paso = m.ok ? null : (m.paso_fallido || 1);
    pintarCabecera(ficha);
  };
  window.addEventListener('message', function (e) {
    var m = e.data;
    if (!m || typeof m.type !== 'string') return;
    var ficha = null;
    S.tarjetas.forEach(function (f) { if (f.iframe && f.iframe.contentWindow === e.source) ficha = f; });
    if (!ficha || e.origin !== ficha.origen) return;           // solo las pantallas que el propio lienzo cargó
    if (alMensaje[m.type]) alMensaje[m.type](ficha, m);
  });

  // ---- estado del servidor --------------------------------------------------------------------------------------------------
  function pintarBarra(estado) {
    var mapa = estado.mapa;
    $('titulo').textContent = (mapa ? mapa.producto : 'Creative Board');
    document.title = (mapa ? mapa.producto + ' · ' : '') + 'Creative Board';
    var s = estado.carriles.base.servidor, chip = $('chip-app');
    var textos = { vivo: 'app: viva · :' + s.puerto, levantando: 'app: levantando…', error: 'app: con error', apagado: 'app: apagada' };
    chip.textContent = textos[s.estado] || 'app: ' + s.estado;
    chip.className = 'chip ' + s.estado;
    chip.title = s.error || 'Servidor de desarrollo de la rama principal';
    $('chip-commit').textContent = estado.commit ? estado.commit.slice(0, 7) : '';
    $('chip-commit').hidden = !estado.commit;
    var b = $('btn-errores'), n = estado.errores.length;
    b.hidden = n === 0;
    b.textContent = '⚠ ' + n + (n === 1 ? ' archivo con error' : ' archivos con errores');
    var panel = $('panel-errores');
    panel.textContent = '';
    if (n) {
      var ul = h('ul');
      estado.errores.forEach(function (er) { ul.appendChild(h('li', {}, h('b', { texto: er.donde }), h('span', { texto: ' · ' + er.detalle }))); });
      panel.appendChild(h('h3', { texto: 'Archivos que no cumplen el contrato' }));
      panel.appendChild(ul);
    } else panel.hidden = true;
  }
  $('btn-errores').onclick = function () { $('panel-errores').hidden = !$('panel-errores').hidden; };

  function marcarNuevas(claves, estado) {
    if (S.clavesPrevias === null) {                           // primera carga: lo que no figura en `vistas`
      var v = estado.visita;
      if (v && v.ultima_visita) claves.forEach(function (k) { if (!(v.vistas && v.vistas[k])) S.nuevas.add(k); });
    } else {                                                  // después: lo que llegó mientras el visor estaba abierto
      claves.forEach(function (k) { if (!S.clavesPrevias.has(k)) S.nuevas.add(k); });
    }
    S.clavesPrevias = new Set(claves);
  }

  function redistribuir() {
    if (!S.estado || !S.estado.mapa) return;
    var lay = S.layout = calcularLayout(S.estado);
    reconciliar(lay, S.clavesPrevias === null);
    dibujarBandas(lay);
    dibujarConexiones(lay);
  }

  function aplicarEstado(estado) {
    var primera = S.estado === null;
    S.estado = estado;
    pintarBarra(estado);
    var vacio = $('vacio');
    if (!estado.mapa) {
      S.layout = { cards: [], bandas: [], ancho: 0, alto: 0 };
      reconciliar(S.layout, false);
      dibujarBandas(S.layout); dibujarConexiones(S.layout);
      vacio.querySelector('h2').textContent = 'No se pudo leer el mapa';
      vacio.querySelector('p').textContent = 'Revisa los archivos con errores, arriba a la derecha.';
      vacio.hidden = false;
    } else {
      var lay = calcularLayout(estado);
      marcarNuevas(lay.cards.filter(function (c) { return !c.carril; }).map(function (c) { return c.key; }), estado);
      S.layout = lay;
      reconciliar(lay, primera);
      dibujarBandas(lay);
      dibujarConexiones(lay);
      vacio.querySelector('h2').textContent = 'El mapa está vacío';
      vacio.querySelector('p').innerHTML = 'Agrega la primera pantalla como un archivo <code>creative-board/pantallas/&lt;id&gt;.json</code> (formato en <code>references/contrato.md</code> §4). Aparecerá aquí sin recargar.';
      vacio.hidden = lay.cards.length > 0;
    }
    if (!S.vistaFijada && estado.mapa) {                       // al abrir: donde quedó la última vez, o todo a la vista
      var l = estado.visita && estado.visita.lienzo;
      if (l && typeof l.zoom === 'number') S.vista = { x: l.x, y: l.y, z: l.zoom }, aplicarVista(false);
      else ajustar();
      S.vistaFijada = true;
    }
    alEstado.forEach(function (f) { f(estado); });
  }

  // ---- cierre de la visita ----------------------------------------------------------------------------------------------------
  addEventListener('pagehide', function () {
    if (!S.estado) return;
    var vistas = [];
    S.tarjetas.forEach(function (f) { if (!f.carril && (f.estadoCarga === 'lista' || !f.p.estado.reproducible)) vistas.push(f.key); });
    var v = S.vista;
    post('/api/visita', { vistas: vistas, lienzo: { x: v.x, y: v.y, zoom: v.z }, cierre: true }, { keepalive: true }).catch(function () {});
  });

  aplicarVista(false);
  conectarEventos();
  refrescar();
})();
