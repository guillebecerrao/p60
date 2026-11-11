/* Creative Board: página del lienzo. JavaScript sin paso de compilación y sin dependencias.

   Qué hace:
   - Pide `/api/estado` y dibuja las pantallas del mapa como un lienzo que se mueve y se acerca. Cada flujo es
     una banda; cada pantalla, una pareja de tamaños bajo un rótulo; las conexiones van por corredores y nunca
     pasan sobre una pantalla (ver «distribución» y «trazado de las conexiones»). Las posiciones que alguien acomoda se guardan aparte (ver «orden manual»).
   - Cada pantalla (<id>@<tamano>) es un iframe con el tamaño real que dice el mapa, servido por el intermediario
     (interfaz.md §3), que carga al entrar en la vista y no se descarga al salir.
   - Dibuja las conexiones entre pantallas y se actualiza solo con `/api/eventos`.
   - Habla con cada pantalla por postMessage: cb:lista, cb:preparar, cb:preparada (interfaz.md §4).

   Dónde extender (comentarios, carriles):
   - `S` es el estado de la página; `S.tarjetas` guarda una ficha por pantalla con su iframe y su elemento.
   - `alMensaje[...]` es la tabla de mensajes que llegan de las pantallas.
   - `alEstado` es la lista de funciones que se llaman cada vez que llega un estado nuevo del servidor.
   - `alLayout` es la lista de funciones(lay, estado) que agregan bandas bajo las de la base con `CB.agregarBanda`.
   - `CB.herramienta(nombre)` cambia la herramienta del puntero y `CB.alHerramienta` avisa cada cambio (ver «vista»).
   - `CB.registrarHerramienta(def)` suma un botón a la barra de herramientas flotante; `CB.pintarHerramientas()` la repinta.
   - `window.CB` expone lo necesario a otros archivos de `visor/`. */
(function () {
  'use strict';

  // El origen del lienzo es siempre 127.0.0.1: es el que las pantallas aceptan para hablarle.
  if (location.hostname === 'localhost') {
    location.replace(location.href.replace('//localhost', '//127.0.0.1'));
    return;
  }

  // ---- constantes del diseño del lienzo (unidades del mundo = píxeles CSS de las pantallas) ------------------
  // Cada flujo es una banda horizontal: a la izquierda su nombre, a la derecha una fila de pantallas. Una pantalla
  // con varios tamaños es una pareja (el más ancho primero) bajo un solo rótulo. Debajo de cada fila hay un
  // corredor: por ahí viajan las conexiones, que salen y entran por el borde inferior de las pantallas y cambian
  // de fila por los huecos entre pantallas o por los márgenes. Así ninguna línea pasa por encima de una pantalla.
  var LS_MAX = 9;             // hasta cuánto crecen rótulos y títulos al alejar (tamaño constante en pantalla)
  var LE_MAX = 8;             // ídem para las etiquetas y el grosor de las conexiones
  var LP_MAX = 4;             // ídem para los pines de comentarios, que no deben tapar la pantalla al alejar
  var HUECO_PAR = 140;        // entre los tamaños de una misma pantalla
  var HUECO_G = 700;          // entre pantallas: también es el hueco por donde cruzan las conexiones
  var PASO_V = 60;            // entre dos conexiones que suben o bajan por el mismo hueco
  var CAP_HUECO = 7;          // cuántas caben en un hueco; las demás van por un margen
  var MARGEN = 130;           // aire a los lados de una fila
  var CAB_H = 540;            // sobre cada fila: rótulo de la pantalla y cabecera de cada tamaño
  var ANCHO_TITULO = 1400;    // columna del nombre del flujo
  var PAD_BANDA = 120;        // aire dentro de la banda, arriba y abajo
  var PAD_CORREDOR = 90;      // aire del corredor, antes de la primera línea y después de la última
  var MEDIA_ETIQUETA = 20 * LE_MAX / 2 + 12;   // media altura que ocupa una línea con etiqueta
  var MEDIA_LINEA = 30;       // media altura que ocupa una línea sin etiqueta
  var SEP_BANDAS = 150;       // entre flujos
  var ANCHO_MAX_BANDA = 14000; // una fila más ancha que esto continúa en otra, dentro de la misma banda
  var RADIO = 46;             // esquinas redondeadas de las conexiones
  var ZOOM_LEJOS = 0.25;      // por debajo de esto, las cabeceras muestran solo lo esencial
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
    herramienta: 'seleccionar',   // modo del puntero: 'seleccionar' (arrastrar una pantalla la mueve), 'mano' (arrastrar mueve
                                  // la vista) o el que registre otra pieza ('comentar', de comentarios.js)
    espacio: false,               // barra espaciadora presionada: mano mientras dure
    vistaFijada: false,           // true cuando ya se restauró o ajustó la vista
    refrescando: false, pendiente: false, temporizador: null, guardaVista: null,
  };
  var alEstado = [];              // otras piezas agregan funciones aquí
  var alMensaje = {};             // mensajes de las pantallas: tipo → función(ficha, mensaje)
  var alCabecera = [];            // funciones(ficha, cabecera) que se llaman cada vez que se pinta una cabecera
  var alLayout = [];              // funciones(lay, estado) que agregan bandas al layout con `CB.agregarBanda` (carriles.js)
  window.CB = { S: S, alEstado: alEstado, alMensaje: alMensaje, alCabecera: alCabecera, alLayout: alLayout, h: h, $: $, refrescar: refrescar,
                agregarBanda: agregarBanda };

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
    fetch('/api/estado', { cache: 'no-store' }).then(function (r) { return r.json(); }).catch(function () {
      return null;                                               // sin servidor: el indicador de conexión ya avisa
    }).then(function (estado) {
      if (estado) aplicarEstado(estado);
    }).catch(function (e) { console.error('Creative Board: no se pudo dibujar el lienzo', e); }).then(function () {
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
      var k = origenDe(p) + ':' + p.origen.tipo + ':' + p.origen.valor;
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

  // Filas de una banda a partir de sus columnas ({p, clave(t), carril}). Cada columna es un grupo: la pantalla en
  // todos sus tamaños, el más ancho primero, alineados arriba. Si la fila se pasa de ancho, sigue en otra.
  function armarFilas(columnas, T) {
    var filas = [], fila = null;
    columnas.forEach(function (col) {
      var ts = col.p.tamanos.filter(function (t) { return T[t]; })
        .sort(function (a, b) { return T[b].ancho - T[a].ancho || T[b].alto - T[a].alto; });
      if (!ts.length) return;
      var g = { p: col.p, col: col, x: 0, w: 0, cards: [] };
      ts.forEach(function (t, i) {
        var clave = col.clave(t), alto = T[t].alto, ficha = S.tarjetas.get(clave);
        if (S.completas.has(clave) && ficha && ficha.alto) alto = Math.max(alto, ficha.alto);
        g.cards.push({ key: clave, t: t, dx: g.w + (i ? HUECO_PAR : 0), w: T[t].ancho, h: alto });
        g.w += (i ? HUECO_PAR : 0) + T[t].ancho;
      });
      if (!fila || (fila.grupos.length && fila.ancho + HUECO_G + g.w > ANCHO_MAX_BANDA)) {
        fila = { grupos: [], ancho: 0, alto: 0, corredor: [], altoCorredor: 0 };
        filas.push(fila);
      }
      g.x = fila.grupos.length ? fila.ancho + HUECO_G : 0;
      fila.ancho = g.x + g.w;
      fila.alto = Math.max.apply(null, [fila.alto].concat(g.cards.map(function (c) { return c.h; })));
      fila.grupos.push(g);
    });
    return filas;
  }

  // Pone una banda debajo de lo que ya hay en `lay`: fija la posición de sus filas, sus tarjetas y sus corredores.
  // `def`: {nombre, n, clase, controles, filas} o {…, columnas} (entonces arma las filas). Devuelve la banda.
  function agregarBanda(lay, def) {
    var filas = def.filas || armarFilas(def.columnas, S.estado.mapa.tamanos);
    if (!filas.length) return null;
    var banda = { nombre: def.nombre, n: def.n, clase: def.clase || '', controles: def.controles || null, y: lay.y, alto: 0, filas: filas };
    var y = lay.y + PAD_BANDA;
    filas.forEach(function (f) {
      f.y = y + CAB_H;
      f.grupos.forEach(function (g) {
        g.cards.forEach(function (c, i) {
          lay.cards.push({ key: c.key, p: g.p, t: c.t, x: lay.x0 + g.x + c.dx, y: f.y, w: c.w, h: c.h, carril: g.col.carril || null,
                           principal: i === 0, anchoGrupo: g.w });
        });
      });
      f.yCorredor = f.y + f.alto;
      y = f.yCorredor + (f.altoCorredor || PAD_CORREDOR);
      lay.anchoFilas = Math.max(lay.anchoFilas, f.ancho + (f.margenDer || 0));
    });
    banda.alto = y + PAD_BANDA - banda.y;
    lay.bandas.push(banda);
    lay.y = banda.y + banda.alto + SEP_BANDAS;
    lay.alto = lay.y - SEP_BANDAS;
    lay.ancho = lay.x0 + lay.anchoFilas + MARGEN;
    return banda;
  }

  function calcularLayout(estado) {
    var T = estado.mapa.tamanos;
    var soloCarril = estado.solo_en_carril || [];
    var flujos = estado.mapa.flujos.map(function (f) { return { id: f.id, nombre: f.nombre, orden: f.orden }; });
    var ids = flujos.map(function (f) { return f.id; });
    flujos.push({ id: null, nombre: 'Sin flujo', orden: [] });
    var defs = [], todas = [];
    flujos.forEach(function (f) {
      var ps = pantallasDelFlujo(estado.pantallas.filter(function (p) { return soloCarril.indexOf(p.id) < 0; }), f, ids);
      if (!ps.length) return;
      var filas = armarFilas(ps.map(function (p) { return { p: p, clave: function (t) { return p.id + '@' + t; } }; }), T);
      defs.push({ nombre: f.nombre, n: ps.length, filas: filas });
      filas.forEach(function (fl) { todas.push(fl); });
    });
    var rutas = planificarRutas(todas, estado);                // decide corredores, huecos y pistas antes de fijar alturas
    var lay = { cards: [], bandas: [], rutas: rutas, y: 0, x0: ANCHO_TITULO + MARGEN + rutas.margenIzq, anchoFilas: 0, ancho: 0, alto: 0 };
    defs.forEach(function (d) { agregarBanda(lay, d); });
    resolverRutas(lay, todas);
    alLayout.forEach(function (f) { f(lay, estado); });       // carriles: sus bandas, debajo de las de la base
    aplicarPosiciones(lay, estado);                            // orden manual de la persona (contrato.md §10)
    return lay;
  }

  // ---- orden manual (contrato.md §10) ---------------------------------------------------------------------------------
  // Las posiciones son del equipo (`posiciones.json` del hogar, versionado; solo las escribe el visor). Una pantalla con entrada se
  // dibuja ahí; una sin entrada la ubica el lienzo: junto a su flujo si ese flujo ya tiene pantallas acomodadas, o en el
  // orden automático, debajo de todo lo acomodado. Una pantalla nueva nunca mueve una acomodada.
  var GAP_NUEVA = 700;        // entre una pantalla nueva y la que la precede en su flujo
  function posClave(c) { return c.p.id + '@' + c.t; }
  function choca(a, b, margen) {
    return a.x < b.x + b.w + margen && b.x < a.x + a.w + margen && a.y < b.y + b.h + margen && b.y < a.y + a.h + margen;
  }

  function aplicarPosiciones(lay, estado) {
    var pos = (estado.posiciones && estado.posiciones.pantallas) || {};
    lay.manual = false; lay.minx = 0; lay.miny = 0;
    lay.cards.forEach(function (c) { c.ax = c.x; c.ay = c.y; c.acomodada = false; c.libre = false; });
    var base = lay.cards.filter(function (c) { return !c.carril; }), baseClaves = {};
    base.forEach(function (c) { baseClaves[posClave(c)] = c; });
    var hayBase = base.some(function (c) { return pos[posClave(c)]; });
    if (!hayBase) return;                                          // nadie acomodó nada (o son claves de otra rama)
    var delta = {};
    base.forEach(function (c) {
      var q = pos[posClave(c)];
      if (q) { delta[posClave(c)] = { dx: q.x - c.ax, dy: q.y - c.ay }; c.x = q.x; c.y = q.y; c.acomodada = true; }
    });
    if (hayBase) {
      lay.manual = true;
      var ids = estado.mapa.flujos.map(function (f) { return f.id; });
      var porFlujo = {}, colocadas = base.filter(function (c) { return c.acomodada; }), sueltos = [];
      base.forEach(function (c) { var f = c.p.flujo && ids.indexOf(c.p.flujo) >= 0 ? c.p.flujo : ''; (porFlujo[f] = porFlujo[f] || []).push(c); });
      Object.keys(porFlujo).forEach(function (f) {
        var cs = porFlujo[f], primera = -1;
        cs.forEach(function (c, i) { if (primera < 0 && c.acomodada) primera = i; });
        if (primera < 0) { sueltos.push(cs); return; }            // flujo sin nada acomodado: orden automático, más abajo
        function poner(c, x, y) {
          while (colocadas.some(function (o) { return o !== c && choca({ x: x, y: y, w: c.w, h: c.h }, o, 120); })) x += c.w + GAP_NUEVA;
          c.x = x; c.y = y; c.libre = true; colocadas.push(c);
        }
        for (var i = primera - 1; i >= 0; i--) poner(cs[i], cs[i + 1].x - cs[i].w - GAP_NUEVA, cs[i + 1].y);        // antes de la primera acomodada
        for (var j = primera + 1; j < cs.length; j++) {
          if (cs[j].acomodada) continue;
          var pr = cs[j - 1];
          poner(cs[j], pr.x + pr.w + (pr.p.id === cs[j].p.id ? HUECO_PAR : GAP_NUEVA), pr.y);                         // a la derecha de la que la precede
        }
      });
      if (sueltos.length) {
        var abajo = Math.max.apply(null, colocadas.map(function (c) { return c.y + c.h; }));
        var arriba = Math.min.apply(null, [].concat.apply([], sueltos).map(function (c) { return c.ay; }));
        var dy = abajo + CAB_H + 200 - arriba;
        sueltos.forEach(function (cs) { cs.forEach(function (c) { c.y = c.ay + dy; c.libre = true; }); });
      }
      lay.bandas = lay.bandas.filter(function (b) { return /carril/.test(b.clase || ''); });   // las bandas de flujo no tienen sentido
    }
    // Carriles: sus tarjetas no se mueven (la banda del carril siempre las envuelve). Las bandas de carril bajan lo justo
    // para quedar bajo todo lo de la base, y sus tarjetas con ellas.
    var bandasCarril = lay.bandas.filter(function (b) { return /carril/.test(b.clase || ''); });
    if (bandasCarril.length) {
      var baseAbajo = Math.max.apply(null, base.map(function (c) { return c.y + c.h; }));
      var empuje = Math.max(0, baseAbajo + SEP_BANDAS - Math.min.apply(null, bandasCarril.map(function (b) { return b.y; })));
      lay.cards.forEach(function (c) { if (c.carril) c.y += empuje; });
      bandasCarril.forEach(function (b) { b.y += empuje; });
    }
    // El rótulo de una tarjeta no puede montarse sobre el de la vecina de la derecha: se acorta hasta donde empieza ella.
    base.forEach(function (c) {
      var lim = Infinity;
      base.forEach(function (o) { if (o !== c && o.x > c.x && Math.abs(o.y - c.y) < 420) lim = Math.min(lim, o.x - c.x - 40); });
      c.anchoRotulo = Math.max(260, Math.min(lim, (c.anchoGrupo || c.w) + HUECO_G - 90));
    });
    var xs = lay.cards.map(function (c) { return c.x; }), ys = lay.cards.map(function (c) { return c.y - CAB_H; });
    lay.minx = Math.min(0, Math.min.apply(null, xs) - MARGEN);
    lay.miny = Math.min(0, Math.min.apply(null, ys) - PAD_BANDA);
    lay.ancho = Math.max(lay.ancho, Math.max.apply(null, lay.cards.map(function (c) { return c.x + c.w; })) + MARGEN);
    lay.alto = Math.max(lay.alto, Math.max.apply(null, lay.cards.map(function (c) { return c.y + c.h; })) + PAD_BANDA);
    trazarLibres(lay);
  }

  // Con las pantallas fuera del orden de filas, las conexiones no pueden ir por los corredores. Cada una prueba, en orden,
  // un trazado en ángulo recto que no cruce ninguna pantalla (ni su rótulo): por el hueco entre dos pantallas puestas
  // lado a lado, o por un carril horizontal bajo todas, entrando por abajo. Si ninguno sirve, va como curva. La
  // etiqueta nunca cae dentro de una pantalla.
  function rectDe(c) { return { x1: c.x - 30, x2: c.x + c.w + 30, y1: c.y - (c.principal ? 420 : 40), y2: c.y + c.h + 30 }; }
  function segToca(p, q, R) {
    var x1 = Math.min(p.x, q.x), x2 = Math.max(p.x, q.x), y1 = Math.min(p.y, q.y), y2 = Math.max(p.y, q.y);
    return x1 < R.x2 && x2 > R.x1 && y1 < R.y2 && y2 > R.y1;
  }
  function trazarLibres(lay) {
    var rects = lay.cards.map(function (c) { return { c: c, r: rectDe(c) }; });
    var abajoDeTodo = Math.max.apply(null, lay.cards.map(function (c) { return c.y + c.h; }));
    var salidas = {}, carrilesUsados = 0;
    function libre(pts, a, b) {
      for (var i = 0; i < pts.length - 1; i++) {
        for (var k = 0; k < rects.length; k++) {
          if (rects[k].c === a || rects[k].c === b) continue;
          if (segToca(pts[i], pts[i + 1], rects[k].r)) return false;
        }
      }
      return true;
    }
    function etiquetaLibre(x, y, we) {                            // caja de la etiqueta, en el peor caso de zoom lejano
      var h2 = MEDIA_ETIQUETA * 1.1;
      return !rects.some(function (o) { return x - we / 2 < o.r.x2 && x + we / 2 > o.r.x1 && y - h2 < o.r.y2 && y + h2 > o.r.y1; });
    }
    function ubicarEtiqueta(r, pts) {
      var we = anchoEtiqueta(textoEtiqueta(r)), cand = [];
      for (var i = 0; i < pts.length - 1; i++) {
        var p = pts[i], q = pts[i + 1], largo = Math.hypot(q.x - p.x, q.y - p.y);
        for (var t = 0; t <= 1.001; t += Math.max(0.04, 120 / (largo || 1))) cand.push({ x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t, m: Math.abs(t - 0.5) - largo / 4000 });
      }
      cand.sort(function (u, v) { return u.m - v.m; });
      for (var k = 0; k < cand.length; k++) if (etiquetaLibre(cand[k].x, cand[k].y, we)) return cand[k];
      return null;
    }
    (lay.rutas || []).forEach(function (r) {
      var ka = r.p.id + '@' + r.A.g.cards[0].t, kb = r.dest.id + '@' + r.B.g.cards[0].t;
      var a = lay.cards.filter(function (c) { return !c.carril && c.key === ka; })[0];
      var b = lay.cards.filter(function (c) { return !c.carril && c.key === kb; })[0];
      r.curva = undefined;
      if (!a || !b) { r.pts = null; return; }
      var cand = [], n = salidas[ka] = (salidas[ka] || 0) + 1, off = Math.min(a.w / 2 - 60, Math.ceil(n / 2) * 70) * (n % 2 ? -1 : 1) * (n === 1 ? 0 : 1);
      if (b.x > a.x + a.w + 120 || b.x + b.w < a.x - 120) {        // lado a lado: por el hueco entre las dos
        var der = b.x > a.x, sx = der ? a.x + a.w : a.x, ex = der ? b.x : b.x + b.w, xm = (sx + ex) / 2, sy = a.y + a.h / 2 + off / 2, ey = b.y + b.h / 2;
        cand.push([{ x: sx, y: sy }, { x: xm, y: sy }, { x: xm, y: ey }, { x: ex, y: ey }]);
      }
      var sxb = a.x + a.w / 2 + off, exb = b.x + b.w / 2 + off / 2;  // por un carril bajo todas, entrando por abajo
      [Math.max(a.y + a.h, b.y + b.h) + 170, abajoDeTodo + 170 + carrilesUsados * 190].forEach(function (L) {
        cand.push([{ x: sxb, y: a.y + a.h }, { x: sxb, y: L }, { x: exb, y: L }, { x: exb, y: b.y + b.h }]);
      });
      var ruta = cand.filter(function (pts) { return libre(pts, a, b); })[0];
      if (ruta && ruta[1].y > abajoDeTodo) carrilesUsados++;
      if (ruta) {
        var lugar = ubicarEtiqueta(r, ruta);
        r.pts = ruta; r.etiqueta = lugar || { x: (ruta[1].x + ruta[2].x) / 2, y: (ruta[1].y + ruta[2].y) / 2 };
        return;
      }
      var sx2, sy2, ex2, ey2, c1, c2, k2 = 260;                     // sin camino simple: curva, con la etiqueta fuera de las pantallas
      if (b.x > a.x + a.w + 100) { sx2 = a.x + a.w; sy2 = a.y + a.h / 2; ex2 = b.x; ey2 = b.y + b.h / 2; c1 = [sx2 + k2, sy2]; c2 = [ex2 - k2, ey2]; }
      else if (b.x + b.w < a.x - 100) { sx2 = a.x; sy2 = a.y + a.h / 2; ex2 = b.x + b.w; ey2 = b.y + b.h / 2; c1 = [sx2 - k2, sy2]; c2 = [ex2 + k2, ey2]; }
      else if (b.y >= a.y) { sx2 = a.x + a.w / 2; sy2 = a.y + a.h; ex2 = b.x + b.w / 2; ey2 = b.y; c1 = [sx2, sy2 + k2]; c2 = [ex2, ey2 - k2]; }
      else { sx2 = a.x + a.w / 2; sy2 = a.y; ex2 = b.x + b.w / 2; ey2 = b.y + b.h; c1 = [sx2, sy2 - k2]; c2 = [ex2, ey2 + k2]; }
      r.curva = 'M' + sx2 + ',' + sy2 + ' C' + c1[0] + ',' + c1[1] + ' ' + c2[0] + ',' + c2[1] + ' ' + ex2 + ',' + ey2;
      r.pts = [{ x: sx2, y: sy2 }, { x: ex2, y: ey2 }];
      var puntos = [];
      for (var t = 0; t <= 1.001; t += 0.04) {
        var u = 1 - t;
        puntos.push({ x: u * u * u * sx2 + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t * t * t * ex2, y: u * u * u * sy2 + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t * t * t * ey2, m: Math.abs(t - 0.5) });
      }
      puntos.sort(function (p1, p2) { return p1.m - p2.m; });
      var we2 = anchoEtiqueta(textoEtiqueta(r));
      r.etiqueta = puntos.filter(function (p) { return etiquetaLibre(p.x, p.y, we2); })[0] || puntos[0];
    });
  }

  // ---- trazado de las conexiones -----------------------------------------------------------------------------------
  // Una conexión va de la pantalla A a la B así: baja de A a su corredor, corre en horizontal, cruza las filas que
  // haga falta por un hueco entre pantallas (o por un margen) y sube a B desde el corredor de B. Cada tramo
  // horizontal ocupa una pista propia del corredor; la etiqueta va en el primero, junto al origen.
  function anchoEtiqueta(texto) { return Math.min(190, 30 + 6.8 * String(texto).length) * LE_MAX; }

  function planificarRutas(filas, estado) {
    var donde = new Map();
    filas.forEach(function (f, r) {
      f.huecos = [{ tipo: 'izq', n: 0 }];
      f.grupos.forEach(function (g, i) {
        g.puertos = [];
        if (!donde.has(g.p.id)) donde.set(g.p.id, { r: r, g: g });
        if (i < f.grupos.length - 1) f.huecos.push({ tipo: 'medio', x: g.x + g.w + HUECO_G / 2, n: 0 });
      });
      f.huecos.push({ tipo: 'der', n: 0 });
    });
    function centro(g) { return g.x + g.cards[0].w / 2; }
    function xHueco(f, hc, i) {
      if (hc.tipo === 'izq') return -(MARGEN + i * PASO_V);
      if (hc.tipo === 'der') return f.ancho + MARGEN + i * PASO_V;
      return hc.x;
    }
    var rutas = [];
    estado.pantallas.forEach(function (p) {
      if (p.retirada) return;                                    // las conexiones hacia retiradas no se dibujan
      p.conexiones.forEach(function (con) {
        var A = donde.get(p.id), B = donde.get(con.hacia);
        if (!A || !B || con.hacia === p.id) return;
        var r = { con: con, p: p, dest: B.g.p, A: A, B: B, cruces: [], corredores: [A.r] };
        var x = centro(A.g), xt = centro(B.g), paso = B.r > A.r ? 1 : -1;
        for (var k = A.r; k !== B.r; k += paso) {               // al bajar se cruza la fila siguiente; al subir, la propia
          var f = filas[paso > 0 ? k + 1 : k], mejor = null, costo = Infinity;
          f.huecos.forEach(function (hc) {
            if (hc.tipo === 'medio' && hc.n >= CAP_HUECO) return;
            var hx = xHueco(f, hc, hc.n), c = Math.abs(x - hx) + Math.abs(hx - xt);
            if (c < costo) { costo = c; mejor = hc; }
          });
          var cruce = { fila: f, hueco: mejor, i: mejor.n++ };
          r.cruces.push(cruce);
          x = xHueco(f, mejor, cruce.i);
          r.corredores.push(k + paso);
        }
        rutas.push(r);
      });
    });
    var margenIzq = 0;
    filas.forEach(function (f) {
      margenIzq = Math.max(margenIzq, f.huecos[0].n * PASO_V);
      f.margenDer = f.huecos[f.huecos.length - 1].n ? MARGEN + f.huecos[f.huecos.length - 1].n * PASO_V : 0;
    });
    rutas.forEach(function (r) {
      r.cruces.forEach(function (c) {
        c.x = c.hueco.tipo === 'medio' ? c.hueco.x + (c.i - (c.hueco.n - 1) / 2) * PASO_V : xHueco(c.fila, c.hueco, c.i);
      });
      // Puertos: en el borde inferior del tamaño principal. Se ordenan para que las líneas de una misma pantalla
      // no se crucen entre sí: primero las que salen hacia la izquierda (la más corta, más a la izquierda).
      var xa = centro(r.A.g), xb = centro(r.B.g);
      r.A.g.puertos.push({ r: r, extremo: 'a', d: (r.cruces.length ? r.cruces[0].x : xb) - xa });
      r.B.g.puertos.push({ r: r, extremo: 'b', d: (r.cruces.length ? r.cruces[r.cruces.length - 1].x : xa) - xb });
    });
    filas.forEach(function (f) {
      f.grupos.forEach(function (g) {
        var ps = g.puertos, n = ps.length, w = g.cards[0].w;
        ps.sort(function (u, v) {
          if ((u.d < 0) !== (v.d < 0)) return u.d < 0 ? -1 : 1;
          return u.d < 0 ? Math.abs(u.d) - Math.abs(v.d) : Math.abs(v.d) - Math.abs(u.d);
        });
        var paso = Math.min(170, w / (n + 1));
        ps.forEach(function (pt, i) { pt.r['x' + pt.extremo.toUpperCase()] = g.x + w / 2 + (i - (n - 1) / 2) * paso; });
      });
    });
    // Tramos horizontales y sus pistas: en cada corredor, primero los cortos; cada uno en la primera pista libre.
    rutas.forEach(function (r) {
      var xs = [r.xA].concat(r.cruces.map(function (c) { return c.x; }), [r.xB]);
      r.tramos = r.corredores.map(function (c, i) {
        var a = Math.min(xs[i], xs[i + 1]), b = Math.max(xs[i], xs[i + 1]), t = { r: r, x1: xs[i], x2: xs[i + 1], a: a - 45, b: b + 45, etiqueta: i === 0 };
        if (t.etiqueta) {                                        // junto al origen; si el tramo es corto, centrada en él
          var we = anchoEtiqueta(textoEtiqueta(r)), largo = b - a, dir = xs[1] >= xs[0] ? 1 : -1;
          r.xEtiqueta = largo > we + 160 ? xs[0] + dir * (80 + we / 2) : (a + b) / 2;
          t.a = Math.min(t.a, r.xEtiqueta - we / 2 - 25); t.b = Math.max(t.b, r.xEtiqueta + we / 2 + 25);
        }
        filas[c].corredor.push(t);
        return t;
      });
    });
    filas.forEach(function (f) {
      var pistas = [];
      f.corredor.sort(function (u, v) { return (u.b - u.a) - (v.b - v.a); }).forEach(function (t) {
        var k = 0;
        while (pistas[k] && pistas[k].some(function (o) { return t.a < o.b && o.a < t.b; })) k++;
        (pistas[k] = pistas[k] || []).push(t);
        t.pista = k;
      });
      var y = PAD_CORREDOR, antes = 0;
      f.yPistas = pistas.map(function (pista) {
        var media = pista.some(function (t) { return t.etiqueta; }) ? MEDIA_ETIQUETA : MEDIA_LINEA;
        y += antes + media; antes = media;
        return y;
      });
      f.altoCorredor = pistas.length ? y + antes + PAD_CORREDOR : PAD_CORREDOR;
    });
    rutas.margenIzq = margenIzq;
    return rutas;
  }

  function textoEtiqueta(r) { return (r.con.desde && r.con.desde.texto) || r.con.id; }

  // Con las filas ya ubicadas, los puntos de cada conexión en coordenadas del mundo.
  function resolverRutas(lay, filas) {
    var x0 = lay.x0;
    lay.rutas.forEach(function (r) {
      var fa = filas[r.A.r], fb = filas[r.B.r];
      var pts = [{ x: x0 + r.xA, y: fa.y + r.A.g.cards[0].h }];
      r.tramos.forEach(function (t, i) {
        var f = filas[r.corredores[i]], y = f.yCorredor + f.yPistas[t.pista];
        pts.push({ x: x0 + t.x1, y: y }, { x: x0 + t.x2, y: y });
        if (i === 0) r.etiqueta = { x: x0 + r.xEtiqueta, y: y };
      });
      pts.push({ x: x0 + r.xB, y: fb.y + r.B.g.cards[0].h });
      r.pts = pts.filter(function (p, i) { return !i || Math.abs(p.x - pts[i - 1].x) > 0.5 || Math.abs(p.y - pts[i - 1].y) > 0.5; });
    });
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

  // ---- orígenes: cada pantalla dice de qué origen viene (contrato.md §4 y §11) -------------------------------------
  function enContexto() { return !!(S.estado && S.estado.hogar && S.estado.hogar.modo === 'contexto'); }
  function origenesDe() { return (S.estado && S.estado.origenes) || []; }
  function infoOrigen(id) { return origenesDe().filter(function (o) { return o.id === id; })[0] || null; }
  // `origen.de`, con los valores por defecto del contrato: `app` en respaldo, `contexto` para un prototipo y, para una
  // ruta, la única app declarada.
  function origenDe(p) {
    if (p.origen && p.origen.de) return p.origen.de;
    if (!enContexto()) return 'app';
    if (p.origen.tipo === 'prototipo') return 'contexto';
    var apps = origenesDe().filter(function (o) { return o.tipo === 'app'; });
    return apps.length === 1 ? apps[0].id : null;
  }
  CB.origenDe = origenDe;
  function basesDe() { var c = S.estado.carriles; return c.bases || { app: c.base }; }
  var SIN_SERVIDOR = { estado: 'sin-repo', puerto: null, intermediario: null };
  // Servidor de la base de un origen: el de su app. Nunca se mezclan dos apps en un puerto.
  function servidorBase(origen) { var b = basesDe()[origen]; return b ? b.servidor : SIN_SERVIDOR; }
  CB.servidorBase = servidorBase;

  // Servidor de una tarjeta: el de su carril, o el de la base de su origen (la «integrada» de un carril lleva el de la base).
  function servidorDe(ficha) { return ficha.carril ? ficha.carril.servidor : servidorBase(origenDe(ficha.p)); }

  function puertoDe(ficha) {
    if (ficha.carril) { var sc = ficha.carril.servidor; return sc.estado === 'vivo' ? sc.intermediario : null; }
    if (ficha.p.origen.tipo === 'prototipo') {
      var io = infoOrigen(origenDe(ficha.p));
      if (io && io.intermediario) return io.intermediario;
      return S.estado.prototipos ? S.estado.prototipos.intermediario : null;
    }
    var s = servidorBase(origenDe(ficha.p));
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
    ficha.rotulo = h('div', { clase: 'rotulo' });
    ficha.marco = h('div', { clase: 'marco' });
    ficha.cubierta = h('div', { clase: 'cubierta' }, h('div'));
    ficha.el = h('div', { clase: 'tarjeta', 'data-clave': c.key }, ficha.marco, ficha.cubierta, ficha.cabecera, ficha.rotulo);
    return ficha;
  }

  var NOMBRE_TAMANO = { movil: 'móvil' };

  // Qué clase de pantalla es, para que no se confunda con una pantalla viva de la app: null si es una viva.
  function claseDePantalla(ficha) {
    var p = ficha.p, s = ficha.carril && ficha.carril.rol !== 'integrada' ? ficha.carril.servidor : null;
    if (!p.estado.reproducible) return { clase: 'no-reproducible', texto: 'No reproducible', ayuda: 'No se puede llegar a este estado con los pasos admitidos: no hay pantalla viva' };
    if (s && s.estado === 'en-construccion') return { clase: 'en-construccion', texto: 'En construcción', ayuda: 'Este carril no puede correr aislado: no hay pantalla viva' };
    var io = infoOrigen(origenDe(p));
    if (enContexto() && io && io.estado !== 'listo') return { clase: 'sin-repo', texto: 'Sin repo', ayuda: (io.nombre || io.id) + ': ' + (io.motivo || 'el repo no está en esta máquina') + '. Corre cualquier comando de cb.py desde ese repo para registrarlo' };
    if (enContexto() && p.origen.tipo === 'prototipo' && (S.estado.sin_archivo || []).indexOf(p.id) >= 0) return { clase: 'sin-archivo', texto: 'Prototipo sin archivo', ayuda: 'No existe ' + p.origen.valor + ' en el repo de su origen' };
    if (enContexto() && (S.estado.sin_ruta || []).indexOf(p.id) >= 0 && !ficha.carril) return { clase: 'sin-ruta', texto: 'Sin ruta', ayuda: 'La ruta ' + p.origen.valor + ' no existe en la base ni en ningún carril de ' + (io ? io.nombre : 'su origen') };
    if (p.origen.tipo === 'prototipo') return { clase: 'prototipo', texto: 'Prototipo', ayuda: 'Archivo HTML de prototipo (' + p.origen.valor + '): todavía no es una pantalla de la app' };
    return null;
  }

  // Rótulo de la pantalla, una vez por pareja (va sobre el tamaño principal): nombre, estado y qué clase de pantalla es.
  function pintarRotulo(ficha) {
    var p = ficha.p, r = ficha.rotulo, clase = claseDePantalla(ficha);
    ['prototipo', 'no-reproducible', 'en-construccion', 'sin-repo', 'sin-ruta', 'sin-archivo'].forEach(function (k) { ficha.el.classList.toggle(k, !!clase && clase.clase === k); });
    r.textContent = '';
    r.hidden = !ficha.principal;
    if (!ficha.principal) return;
    r.appendChild(h('span', { clase: 'nombre', texto: p.nombre, title: p.id }));
    if (clase) r.appendChild(h('span', { clase: 'insignia clase ' + clase.clase, texto: clase.texto, title: clase.ayuda }));
    if (S.layout && S.layout.manual && p.flujo) { var fl = S.estado.mapa.flujos.filter(function (x) { return x.id === p.flujo; })[0]; if (fl) { var inf = h('span', { clase: 'insignia flujo', texto: fl.nombre, title: 'Flujo de la pantalla' }); inf.style.color = inf.style.borderColor = colorDeFlujo(p.flujo); r.appendChild(inf); } }
    if (enContexto()) { var oi = infoOrigen(origenDe(p)); r.appendChild(h('span', { clase: 'insignia origen', texto: oi ? oi.nombre : (origenDe(p) || 'sin origen'), title: 'Origen de la pantalla: ' + (origenDe(p) || '—') })); }
    if (p.estado.nombre !== 'normal') r.appendChild(h('span', { clase: 'insignia estado', texto: p.estado.nombre, title: 'Estado de la pantalla' + (p.estado.nota ? ': ' + p.estado.nota : '') }));
    if (ficha.carril) r.appendChild(h('span', { clase: 'insignia carril ' + ficha.carril.rol, texto: ficha.carril.rol === 'integrada' ? 'integrada' : 'rama ' + ficha.carril.id,
      title: ficha.carril.rol === 'integrada' ? 'Como está hoy en la rama principal' : 'Como la deja este carril' }));
    if (S.estado.novedades && S.estado.novedades.cambiadas.indexOf(p.id) >= 0) {
      r.appendChild(h('span', { clase: 'insignia cambio', texto: 'cambió', title: 'Su código cambió desde tu última visita' }));
    }
    if (p.item) r.appendChild(h('span', { clase: 'insignia item', texto: p.item, title: 'Ítem del backlog' }));
    r.appendChild(h('span', { clase: 'id', texto: p.id }));
  }

  function pintarCabecera(ficha) {
    var p = ficha.p, tam = S.estado.mapa.tamanos[ficha.t];
    var c = ficha.cabecera;
    pintarRotulo(ficha);
    c.textContent = '';
    if (!ficha.carril) c.appendChild(h('span', { clase: 'asa', texto: '⠿', title: 'Arrastra la pantalla para moverla', 'aria-hidden': 'true' }));
    c.appendChild(h('span', { clase: 'tam', texto: NOMBRE_TAMANO[ficha.t] || ficha.t, title: ficha.key }));
    c.appendChild(h('span', { clase: 'medida', texto: tam.ancho + '×' + tam.alto }));
    if (S.nuevas.has(ficha.key)) {
      c.appendChild(h('span', { clase: 'insignia nueva', texto: 'nueva', title: 'Clic para quitar la marca',
        onclick: function () { S.nuevas.delete(ficha.key); pintarCabecera(ficha); ficha.el.classList.remove('nueva'); } }));
    }
    if (ficha.paso) {
      c.appendChild(h('span', { clase: 'insignia paso', texto: 'no se pudo reproducir el estado: paso ' + ficha.paso }));
    }
    if (p.estado.reproducible) {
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
    var vacia = sinNadaQueCargar(ficha);
    if (!p.estado.reproducible) {
      titulo = 'No reproducible'; detalle = p.estado.nota || '';
    } else if (vacia) {
      titulo = vacia.texto; detalle = vacia.ayuda;
    } else if (ficha.estadoCarga === 'lista') {
      cub.hidden = true; return;
    } else if (!ficha.iframe) {
      var s = servidorDe(ficha);
      if (ficha.carril && ficha.carril.rol !== 'integrada' && s.estado === 'apagado') { titulo = 'carril apagado'; detalle = s.aviso || 'ábrelo en la cabecera de su banda'; }
      else if (s.estado === 'en-construccion') { titulo = 'En construcción'; detalle = s.error || 'este carril no puede correr aislado'; }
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

  // Pantallas que no tienen nada que cargar: origen sin repo, ruta que no existe en ningún checkout, prototipo sin archivo.
  function sinNadaQueCargar(ficha) {
    var c = claseDePantalla(ficha);
    return c && (c.clase === 'sin-repo' || c.clase === 'sin-ruta' || c.clase === 'sin-archivo') ? c : null;
  }

  function intentarCargar(ficha) {
    if (ficha.iframe || !ficha.visible || !ficha.p.estado.reproducible || sinNadaQueCargar(ficha)) return pintarCubierta(ficha);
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
    ficha.estadoCarga = 'espera'; ficha.preparado = false; ficha.paso = null; ficha.cajas = null; ficha.selCajas = null;
  }
  function recargar(ficha) { descargar(ficha); intentarCargar(ficha); pintarCabecera(ficha); }

  function alternarCompleta(ficha) {
    if (S.completas.has(ficha.key)) S.completas.delete(ficha.key); else S.completas.add(ficha.key);
    redistribuir();
  }

  function colorDeFlujo(id) {
    var n = 0;
    for (var i = 0; i < id.length; i++) n = (n * 31 + id.charCodeAt(i)) % 360;
    return 'hsl(' + n + ', 70%, 62%)';
  }

  function ubicar(ficha, c) {
    ficha.w = c.w; ficha.h = c.h; ficha.principal = !!c.principal;
    ficha.rotulo.style.setProperty('--ancho-grupo', (c.anchoRotulo || ((c.anchoGrupo || c.w) + HUECO_G - 90)) + 'px');   // puede asomarse al hueco
    var cf = S.layout && S.layout.manual && c.p.flujo ? colorDeFlujo(c.p.flujo) : null;      // con orden manual, el flujo se ve por su color
    ficha.el.classList.toggle('con-flujo', !!cf);
    if (cf) ficha.el.style.setProperty('--flujo', cf); else ficha.el.style.removeProperty('--flujo');
    ficha.el.classList.toggle('angosta', c.w < 700);
    ficha.el.classList.toggle('movible', puedeMoverse(c));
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
      var banda = h('div', { clase: 'banda ' + b.clase });
      banda.style.cssText = 'left:0;top:' + b.y + 'px;width:' + lay.ancho + 'px;height:' + b.alto + 'px';
      var cab = h('div', { clase: 'banda-cabecera' },
        h('div', { clase: 'banda-titulo', texto: b.nombre }),
        h('div', { clase: 'banda-cuenta', texto: b.n + (b.n === 1 ? ' pantalla' : ' pantallas') }),
        b.controles);
      cab.style.setProperty('--ancho-titulo', ANCHO_TITULO + 'px');
      banda.appendChild(cab);
      var regla = h('div', { clase: 'banda-regla' });
      regla.style.left = ANCHO_TITULO + 'px';
      banda.appendChild(regla);
      capa.appendChild(banda);
    });
  }

  // ---- conexiones ---------------------------------------------------------------------------------------------------
  // Línea quebrada con las esquinas redondeadas por los puntos que dejó `resolverRutas`.
  function trazo(pts) {
    var d = 'M' + pts[0].x + ',' + pts[0].y;
    for (var i = 1; i < pts.length - 1; i++) {
      var a = pts[i - 1], p = pts[i], b = pts[i + 1];
      var la = Math.hypot(p.x - a.x, p.y - a.y), lb = Math.hypot(b.x - p.x, b.y - p.y);
      var r = Math.min(RADIO, la / 2, lb / 2);
      if (r < 1) { d += ' L' + p.x + ',' + p.y; continue; }
      d += ' L' + (p.x + (a.x - p.x) * r / la) + ',' + (p.y + (a.y - p.y) * r / la) +
           ' Q' + p.x + ',' + p.y + ' ' + (p.x + (b.x - p.x) * r / lb) + ',' + (p.y + (b.y - p.y) * r / lb);
    }
    var u = pts[pts.length - 1];
    return d + ' L' + u.x + ',' + u.y;
  }

  var NOMBRE_TIPO = { navegacion: 'navegación', 'cambio-estado': 'cambio de estado', error: 'error' };

  // Cada flecha nace del elemento que la dispara (`desde.selector`), medido por la propia pantalla (pantalla.js, cb:cajas),
  // y sale derecho hacia el borde por donde sale su ruta (disparador.js, conSalida). Sin elemento (o sin medir aún) sale del borde.
  function dibujarConexiones(lay) {
    var lineas = $('capa-lineas'), etiquetas = $('capa-etiquetas');
    lineas.textContent = ''; etiquetas.textContent = '';
    (lay.rutas || []).forEach(function (r) {
      if (!r.pts || r.pts.length < 2) return;
      var tipo = r.con.tipo;
      var clave = r.p.id + '@' + r.A.g.cards[0].t, ficha = S.tarjetas.get(clave);
      var tarjeta = lay.cards.filter(function (c) { return !c.carril && c.key === clave; })[0];
      var sel = r.con.desde && r.con.desde.selector;
      var medida = !!(ficha && ficha.cajas && sel && sel in ficha.cajas);
      var caja = medida ? ficha.cajas[sel] : null;
      var info = CBDisparador.describir(r.con, caja, medida, tarjeta);
      var punto = info.modo === 'elemento' ? CBDisparador.salida(tarjeta, caja) : null;
      var d;
      if (!punto) d = r.curva || trazo(r.pts);
      else if (r.curva) d = 'M' + punto.x + ',' + punto.y + ' L' + r.curva.slice(1);
      else d = trazo(CBDisparador.conSalida(r.pts, punto, tarjeta));
      var path = svg('path', { d: d, class: tipo, 'marker-start': 'url(#origen-' + tipo + ')', 'marker-end': 'url(#flecha-' + tipo + ')' });
      var toque = svg('path', { d: d, class: 'toque' });          // zona ancha e invisible para poder apuntar a la flecha
      var titulo = svg('title');
      titulo.textContent = r.p.id + '#' + r.con.id + ' → ' + r.dest.id + ' (' + tipo + ')' + (r.con.nota ? ' · ' + r.con.nota : '') + (info.ayuda ? ' · ' + info.ayuda : '');
      path.appendChild(titulo);
      lineas.appendChild(path);
      lineas.appendChild(toque);
      var et = h('div', { clase: 'etiqueta-conexion ' + tipo + (info.modo === 'automatica' ? ' automatica' : ''), title: titulo.textContent },
        h('i', { clase: 'signo', 'aria-label': NOMBRE_TIPO[tipo] || tipo }), h('span', { texto: info.texto }));
      if (info.aviso) et.appendChild(h('i', { clase: 'aviso-disparador', texto: '!', title: info.ayuda }));
      et.style.left = r.etiqueta.x + 'px'; et.style.top = r.etiqueta.y + 'px';
      var anillo = null;
      if (punto) {                                                // el elemento que la dispara, resaltado al enfocar la flecha
        anillo = h('div', { clase: 'anillo-disparador ' + tipo }, h('span', { texto: info.texto }));
        anillo.style.cssText = 'left:' + punto.anillo.x + 'px;top:' + punto.anillo.y + 'px;width:' + punto.anillo.w + 'px;height:' + punto.anillo.h + 'px';
        etiquetas.appendChild(anillo);
      }
      // Al pasar por la flecha o su etiqueta, su línea se destaca y las demás se apagan: se ve de dónde sale y a dónde llega.
      function enfocar(on) {
        mundo.classList.toggle('enfocando', on); path.classList.toggle('foco', on); et.classList.toggle('foco', on);
        if (anillo) anillo.classList.toggle('foco', on);
      }
      [et, toque, path].forEach(function (n) {
        n.addEventListener('pointerenter', function () { enfocar(true); });
        n.addEventListener('pointerleave', function () { enfocar(false); });
      });
      etiquetas.appendChild(et);
    });
    pedirCajas();
  }

  // Pide a cada pantalla cargada que mida los elementos que disparan sus transiciones (una vez por carga y por juego de selectores).
  function pedirCajas() {
    S.tarjetas.forEach(function (ficha) {
      if (!ficha.iframe || ficha.estadoCarga !== 'lista') return;
      var sels = CBDisparador.selectoresDe(ficha.p), sig = JSON.stringify(sels);
      if (!sels.length || ficha.selCajas === sig) return;
      ficha.selCajas = sig;
      try { ficha.iframe.contentWindow.postMessage({ type: 'cb:cajas', selectores: sels }, ficha.origen); } catch (e) {}
    });
  }

  // ---- vista: mover y acercar ----------------------------------------------------------------------------------------
  function aplicarVista(guardar) {
    var v = S.vista;
    mundo.style.transform = 'translate(' + v.x + 'px,' + v.y + 'px) scale(' + v.z + ')';
    mundo.style.setProperty('--ls', Math.min(1 / v.z, LS_MAX));
    mundo.style.setProperty('--le', Math.min(1 / v.z, LE_MAX));
    mundo.style.setProperty('--lp', Math.min(1 / v.z, LP_MAX));
    mundo.classList.toggle('lejos', v.z < ZOOM_LEJOS);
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
    var mx = lay.minx || 0, my = lay.miny || 0, W = lay.ancho - mx, H = lay.alto - my;
    var z = Math.min((c.w - 48) / W, (c.h - 120) / H, 1);   // abajo quedan la barra de herramientas y la leyenda
    z = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, z));
    S.vista = { z: z, x: (c.w - W * z) / 2 - mx * z, y: Math.max(24, (c.h - 72 - H * z) / 2) - my * z };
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

  // Herramienta del puntero. Con «seleccionar» (la de entrada, tecla V), arrastrar una pantalla la mueve y arrastrar el
  // lienzo vacío mueve la vista. Con «mano» (tecla H, o la barra espaciadora o el botón del medio mientras duren),
  // arrastrar siempre mueve la vista. En modo comentar, también: ahí las pantallas no se mueven.
  //
  // La barra de herramientas flotante (abajo, al centro) muestra los modos y deja elegirlos; cada uno tiene un atajo de
  // una tecla. Otras piezas suman los suyos con `CB.registrarHerramienta`:
  //   { id, nombre, tecla, icono (SVG), orden, clase, ayuda,
  //     accion: función  → no es un modo: el botón la ejecuta (p. ej. «comentar sobre el lienzo»)
  //     activa: función  → para una acción, si su botón se muestra presionado }
  var alHerramienta = [], HERRAMIENTAS = [];
  var barraH = $('herramientas-modos');
  function defH(id) { return HERRAMIENTAS.filter(function (d) { return d.id === id; })[0] || null; }
  function herramientaVigente() { return S.espacio ? 'mano' : S.herramienta; }
  function pintarHerramienta() {
    escenario.classList.toggle('mano', herramientaVigente() === 'mano');
    HERRAMIENTAS.forEach(function (d) {
      var on = d.accion ? !!(d.activa && d.activa()) : herramientaVigente() === d.id;
      d.boton.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  function elegirHerramienta(d) { if (d.accion) d.accion(); else herramienta(d.id); pintarHerramienta(); }
  function registrarHerramienta(d) {
    d.boton = h('button', { clase: 'herr ' + (d.clase || ''), 'data-herramienta': d.id, 'aria-pressed': 'false', 'aria-keyshortcuts': d.tecla.toUpperCase(),
      'aria-label': d.nombre + ' (tecla ' + d.tecla.toUpperCase() + ')', onclick: function () { elegirHerramienta(d); } });
    d.boton.innerHTML = '<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">' + d.icono + '</svg>';   // constante del código
    d.boton.appendChild(h('span', { clase: 'nombre', texto: d.nombre }));
    d.boton.appendChild(h('span', { clase: 'tip', 'aria-hidden': 'true' }, h('b', { texto: d.nombre }), h('kbd', { texto: d.tecla.toUpperCase() }),
      d.ayuda ? h('small', { texto: d.ayuda }) : null));
    HERRAMIENTAS.push(d);
    HERRAMIENTAS.sort(function (a, b) { return a.orden - b.orden; });
    barraH.textContent = '';
    HERRAMIENTAS.forEach(function (x, i) {
      if (i && x.grupo !== HERRAMIENTAS[i - 1].grupo) barraH.appendChild(h('i', { clase: 'sep', 'aria-hidden': 'true' }));
      barraH.appendChild(x.boton);
    });
    var dl = $('atajos-teclas');                                  // la ayuda lista los mismos atajos
    dl.textContent = '';
    HERRAMIENTAS.forEach(function (x) { dl.appendChild(h('dt', {}, h('kbd', { texto: x.tecla.toUpperCase() }))); dl.appendChild(h('dd', { texto: x.nombre })); });
    pintarHerramienta();
  }
  function herramienta(nombre) {
    var d = nombre && defH(nombre);
    if (d && !d.accion && nombre !== S.herramienta) {
      S.herramienta = nombre;
      pintarHerramienta();
      alHerramienta.forEach(function (f) { f(nombre); });
    }
    return S.herramienta;
  }
  window.CB.herramienta = herramienta;
  window.CB.alHerramienta = alHerramienta;
  window.CB.registrarHerramienta = registrarHerramienta;
  window.CB.pintarHerramientas = pintarHerramienta;
  registrarHerramienta({ id: 'seleccionar', nombre: 'Seleccionar', tecla: 'v', orden: 10, grupo: 'puntero', ayuda: 'Arrastra una pantalla para moverla',
    icono: '<path d="M5.2 3.2l9.9 5.9-4.4 1.2-1.9 4.4z" fill="currentColor" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/>' });
  registrarHerramienta({ id: 'mano', nombre: 'Mover la vista', tecla: 'h', orden: 20, grupo: 'puntero', ayuda: 'Arrastra para recorrer el lienzo · también con la barra espaciadora',
    icono: '<path d="M7 10.5V5.3a1.15 1.15 0 0 1 2.3 0V9.4m0-5a1.15 1.15 0 0 1 2.3 0v5m0-3.9a1.15 1.15 0 0 1 2.3 0v4.2m0-2.4a1.15 1.15 0 0 1 2.3 0v4.3c0 3.2-2 5.4-5.2 5.4-2.3 0-3.7-.9-4.9-2.9l-2-3.4a1.2 1.2 0 0 1 2-1.3l1 1.4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>' });

  // Ayuda de gestos y atajos: un cuadro sobre la barra, con el botón «?» o la tecla «?».
  function alternarAtajos(si) { var a = $('atajos'); a.hidden = si === undefined ? !a.hidden : !si; $('btn-atajos').setAttribute('aria-expanded', a.hidden ? 'false' : 'true'); }
  $('btn-atajos').onclick = function () { alternarAtajos(); };
  // Un clic en la barra no se queda con el foco: si no, la barra espaciadora volvería a pulsar ese botón en vez de mover la
  // vista. Con el teclado (Tab) los botones se enfocan igual.
  ['herramientas', 'zoom'].forEach(function (id) { $(id).addEventListener('mousedown', function (e) { e.preventDefault(); }); });

  // Avisos breves sobre el lienzo, y la pista de la primera visita (se va al mover una pantalla o al cerrarla).
  var avisoT = null, PISTA_VISTA = 'cb:pista-mover';
  function avisar(texto) {
    var a = $('aviso');
    a.textContent = texto; a.hidden = false;
    clearTimeout(avisoT);
    avisoT = setTimeout(function () { a.hidden = true; }, 4200);
  }
  function pistaVista() { try { return !!localStorage.getItem(PISTA_VISTA); } catch (_) { return true; } }
  function cerrarPista() {
    $('pista').hidden = true;
    try { localStorage.setItem(PISTA_VISTA, '1'); } catch (_) { /* sin almacenamiento: vuelve a salir */ }
  }
  $('pista-cerrar').onclick = cerrarPista;
  alEstado.push(function () {
    if (!pistaVista() && S.layout && S.layout.cards.some(puedeMoverse)) $('pista').hidden = false;
  });

  var arrastre = null;
  var movimiento = null;         // una pantalla que se está arrastrando
  var intento = null;            // se presionó sobre una pantalla que no se mueve (la de un carril)
  // Se puede mover una pantalla de la base y una que solo existe en un carril; la versión de un carril sigue a la de la base.
  function puedeMoverse(c) {
    return !c.carril;                // las tarjetas de un carril se quedan en su banda
  }
  escenario.addEventListener('pointerdown', function (e) {
    if (e.button !== 0 && e.button !== 1) return;
    if (!$('atajos').hidden && !e.target.closest('#atajos, #btn-atajos')) alternarAtajos(false);
    if (e.target.closest('button, a, input, #panel-errores, #panel-orden, #leyenda, #avisos, #herramientas, #zoom, #atajos')) return;
    if (e.button === 1) e.preventDefault();                                     // sin el desplazamiento automático del botón del medio
    // Mover una pantalla: con la herramienta de selección se arrastra la pantalla entera (su imagen, su cabecera o su
    // rótulo); en el lienzo vacío, o con la mano, el arrastre mueve la vista.
    var conMano = e.button === 1 || S.herramienta !== 'seleccionar' || S.espacio || mundo.classList.contains('comentando');
    var tj = conMano ? null : e.target.closest('.tarjeta'), fm = tj && S.tarjetas.get(tj.getAttribute('data-clave'));
    var cm = fm && S.layout && S.layout.cards.filter(function (k) { return k.key === fm.key; })[0];
    if (cm && puedeMoverse(cm)) {
      movimiento = { ficha: fm, clave: posClave(cm), x0: cm.x, y0: cm.y, px: e.clientX, py: e.clientY, movido: false, id: e.pointerId };
      return;
    }
    if (cm) { intento = { ficha: fm, px: e.clientX, py: e.clientY }; return; }   // la de un carril: no se mueve, y se dice
    arrastre = { x: e.clientX - S.vista.x, y: e.clientY - S.vista.y, px: e.clientX, py: e.clientY, movido: false, id: e.pointerId };
  });
  // El puntero se captura recién cuando el gesto se mueve: capturarlo al presionar se lleva el clic y el doble clic
  // (el navegador los entrega al elemento que captura).
  function capturar(id) { try { escenario.setPointerCapture(id); } catch (_) { /* sin puntero activo */ } }
  var cuadro = null;
  escenario.addEventListener('pointermove', function (e) {
    if ((movimiento || arrastre || intento) && !e.buttons) return soltar();        // se soltó fuera de la ventana
    if (intento) {
      if (Math.hypot(e.clientX - intento.px, e.clientY - intento.py) < 6) return;
      var fi = intento.ficha; intento = null;
      fi.el.classList.add('negada');
      setTimeout(function () { fi.el.classList.remove('negada'); }, 450);
      avisar('Las pantallas de un carril no se mueven: se quedan en la banda de su carril. Las de los flujos sí.');
      return;
    }
    if (movimiento) {
      var dx = (e.clientX - movimiento.px) / S.vista.z, dy = (e.clientY - movimiento.py) / S.vista.z;
      if (!movimiento.movido && Math.hypot(dx, dy) * S.vista.z < 4) return;       // un clic no mueve nada
      if (!movimiento.movido) { capturar(movimiento.id); movimiento.ficha.el.classList.add('moviendo'); }
      movimiento.movido = true;
      var pp = S.estado.posiciones = S.estado.posiciones || { pantallas: {} };
      pp.pantallas[movimiento.clave] = { x: Math.round(movimiento.x0 + dx), y: Math.round(movimiento.y0 + dy) };
      if (!cuadro) cuadro = requestAnimationFrame(function () { cuadro = null; redistribuir(); });
      return;
    }
    if (!arrastre) return;
    if (!arrastre.movido) {
      if (Math.hypot(e.clientX - arrastre.px, e.clientY - arrastre.py) < 3) return;
      arrastre.movido = true; capturar(arrastre.id); escenario.classList.add('arrastrando');
    }
    S.vista.x = e.clientX - arrastre.x; S.vista.y = e.clientY - arrastre.y;
    aplicarVista();
  });
  function soltar() {
    arrastre = null; intento = null; escenario.classList.remove('arrastrando');
    if (!movimiento) return;
    var m = movimiento; movimiento = null;
    m.ficha.el.classList.remove('moviendo');
    if (!m.movido) return;
    cerrarPista();                                  // ya la movió: la pista cumplió
    var q = S.estado.posiciones.pantallas[m.clave], mover = {};
    var cm = S.layout.cards.filter(function (k) { return k.key === m.ficha.key; })[0];
    // Si queda encima de otra pantalla acomodada, va al lugar libre más cercano a donde se soltó: pegada a uno de los lados
    // de las que estorban. Solo cuentan las acomodadas: las libres (su pareja de tamaños, el resto de su flujo) se
    // reubican solas a su lado, y las de un carril van en su banda (contrato.md §10).
    if (cm) {
      var fijas = S.layout.cards.filter(function (o) { return o !== cm && o.acomodada && !o.carril; });
      var ROTULO = 300, AIRE = 100;                 // sobre cada pantalla van su rótulo y su cabecera
      var libre = function (p) {
        return !fijas.some(function (o) {
          return choca({ x: p.x, y: p.y - ROTULO, w: cm.w, h: cm.h + ROTULO }, { x: o.x, y: o.y - ROTULO, w: o.w, h: o.h + ROTULO }, AIRE);
        });
      };
      if (!libre(q)) {
        var cand = [];
        fijas.forEach(function (o) {
          cand.push({ x: o.x + o.w + HUECO_PAR, y: q.y }, { x: o.x - cm.w - HUECO_PAR, y: q.y },
                    { x: q.x, y: o.y + o.h + ROTULO + HUECO_PAR }, { x: q.x, y: o.y - cm.h - ROTULO - HUECO_PAR });
        });
        cand = cand.filter(libre).sort(function (a, b) { return Math.hypot(a.x - q.x, a.y - q.y) - Math.hypot(b.x - q.x, b.y - q.y); });
        var mejor = cand[0] || { x: Math.max.apply(null, fijas.map(function (o) { return o.x + o.w; })) + HUECO_PAR, y: q.y };
        q.x = Math.round(mejor.x); q.y = Math.round(mejor.y);
      }
    }
    mover[m.clave] = q;
    post('/api/posiciones', { mover: mover }).then(function (r) { return r.json(); })
      .then(function (p) { if (p && p.pantallas) { S.estado.posiciones = p; redistribuir(); } })
      .catch(function () { /* el indicador de conexión ya avisa */ });
  }
  escenario.addEventListener('pointerup', soltar);
  escenario.addEventListener('pointercancel', soltar);
  // Moverse como en una herramienta de diseño: dos dedos (o la rueda) desplazan la vista en cualquier dirección; la pinza,
  // que el navegador entrega como rueda con Ctrl, y Ctrl/⌘ + rueda acercan hacia el cursor. Una pantalla viva es otro
  // documento y recibe ella la rueda: si tiene qué desplazar, se desplaza ella y no llega a este manejador; si no (una
  // pantalla de página completa), su script avisa con `cb:pan` y el lienzo se mueve (BL-031).
  function acercarConRueda(deltaY, cx, cy) {
    var d = Math.max(-60, Math.min(60, deltaY));
    acercarEn(Math.exp(-d * 0.01), cx, cy);
  }
  escenario.addEventListener('wheel', function (e) {
    if (e.target.closest('#panel-errores')) return;          // el panel de errores se desplaza solo
    // Una rueda cuyo objetivo es una pantalla viva ya es de la pantalla (Safari puede entregarla aquí al llegar al tope).
    if (e.target.tagName === 'IFRAME' && !e.ctrlKey && !e.metaKey) return;
    e.preventDefault();                                      // ni zoom de página ni «atrás» con el gesto horizontal
    var r = escenario.getBoundingClientRect();
    if (e.ctrlKey || e.metaKey) return acercarConRueda(e.deltaY * (e.deltaMode === 1 ? 16 : 1), e.clientX - r.left, e.clientY - r.top);
    var k = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? r.height : 1, dx = e.deltaX * k, dy = e.deltaY * k;
    if (e.shiftKey && !dx) { dx = dy; dy = 0; }             // rueda de mouse con Mayús: de lado
    S.vista.x -= dx; S.vista.y -= dy;
    aplicarVista();
  }, { passive: false });
  // Fuera del lienzo (barra, paneles) la pinza tampoco debe agrandar la página entera.
  document.addEventListener('wheel', function (e) { if (e.ctrlKey) e.preventDefault(); }, { passive: false });
  // La pinza sobre una pantalla viva ocurre dentro de ella: su script la frena y
  // la avisa con `cb:rueda`, para que se acerque el lienzo y no la página (interfaz.md §4).
  alMensaje['cb:rueda'] = function (ficha, m) {
    var dy = Number(m.dy), x = Number(m.x), y = Number(m.y);
    if (!isFinite(dy) || !isFinite(x) || !isFinite(y) || !ficha.iframe) return;
    var f = ficha.iframe.getBoundingClientRect(), r = escenario.getBoundingClientRect();
    acercarConRueda(dy, f.left + x * S.vista.z - r.left, f.top + y * S.vista.z - r.top);
  };
  // Una pantalla viva sin nada que desplazar (página completa, o la que cabe entera) le pasa la rueda al lienzo.
  alMensaje['cb:pan'] = function (ficha, m) {
    var dx = Number(m.dx), dy = Number(m.dy);
    if (!isFinite(dx) || !isFinite(dy)) return;
    if (m.shift && !dx) { dx = dy; dy = 0; }
    S.vista.x -= dx; S.vista.y -= dy;
    aplicarVista();
  };
  // Scroll sincronizado entre las tarjetas hermanas, solo en «Vista» y con pantalla viva (BL-037). La preferencia es local.
  var CLAVE_PAREJA = 'cb:scroll-pareja';
  var parejaActiva = (function () { try { return localStorage.getItem(CLAVE_PAREJA) !== '0'; } catch (_) { return true; } })();
  var enVista = function (f) { return f && f.iframe && f.estadoCarga === 'lista' && !S.completas.has(f.key); };
  alMensaje['cb:scroll-pareja'] = function (ficha, m) {
    if (!parejaActiva || !enVista(ficha) || !CBScrollPareja.valido(m)) return;
    var otra = CBScrollPareja.hermana(Array.from(S.tarjetas.values()), ficha);
    if (!enVista(otra)) return;
    try { otra.iframe.contentWindow.postMessage({ type: 'cb:scroll-de-pareja', id: m.id, f: m.f, p: m.p }, otra.origen); } catch (e) {}
  };
  var btnPareja = h('button', { id: 'btn-pareja', clase: 'herr', 'aria-pressed': String(parejaActiva),
    title: 'Desplazar una pantalla desplaza también a su hermana de otro tamaño', onclick: function () {
      parejaActiva = !parejaActiva; btnPareja.setAttribute('aria-pressed', String(parejaActiva));
      try { localStorage.setItem(CLAVE_PAREJA, parejaActiva ? '1' : '0'); } catch (_) {}
    } }, h('b', { texto: '⇅', 'aria-hidden': 'true' }), h('span', { clase: 'nombre', texto: 'Scroll en pareja' }));
  $('herramientas-extra').appendChild(btnPareja);
  // Con la barra espaciadora presionada dentro de una pantalla, su script avisa para que el lienzo pase a mano.
  alMensaje['cb:espacio'] = function (ficha, m) {
    if (m.abajo) { if (!S.espacio) { S.espacio = true; pintarHerramienta(); } } else soltarEspacio();
  };
  // Safari no entrega la pinza como rueda sino como gesto: mismo resultado, acercar hacia donde están los dedos.
  var gesto = null;
  escenario.addEventListener('gesturestart', function (e) { e.preventDefault(); gesto = S.vista.z; });
  escenario.addEventListener('gesturechange', function (e) {
    e.preventDefault();
    if (gesto === null || !e.scale) return;
    var r = escenario.getBoundingClientRect();
    acercarEn(gesto * e.scale / S.vista.z, e.clientX - r.left, e.clientY - r.top);
  });
  escenario.addEventListener('gestureend', function (e) { e.preventDefault(); gesto = null; });

  $('btn-mas').onclick = function () { var c = centroEscenario(); acercarEn(1.25, c.x, c.y); };
  $('btn-menos').onclick = function () { var c = centroEscenario(); acercarEn(0.8, c.x, c.y); };
  $('btn-zoom').onclick = function () { var c = centroEscenario(); acercarEn(1 / S.vista.z, c.x, c.y); };
  $('btn-ajustar').onclick = ajustar;
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') return alternarAtajos(false);
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable) return;
    var c = centroEscenario();
    if (e.key === '+' || e.key === '=') acercarEn(1.25, c.x, c.y);
    else if (e.key === '-') acercarEn(0.8, c.x, c.y);
    else if (e.key === '0') ajustar();
    else if (e.key === '?') alternarAtajos();
    else if (e.key.length === 1 && HERRAMIENTAS.some(function (d) { return d.tecla === e.key.toLowerCase(); })) {
      elegirHerramienta(HERRAMIENTAS.filter(function (d) { return d.tecla === e.key.toLowerCase(); })[0]);    // atajos de la barra
    }
    else if (e.key === ' ' && !e.target.closest('button, a')) {              // barra espaciadora: mano mientras dure
      e.preventDefault();
      if (!S.espacio) { S.espacio = true; pintarHerramienta(); }
    }
  });
  function soltarEspacio() { if (S.espacio) { S.espacio = false; pintarHerramienta(); } }
  document.addEventListener('keyup', function (e) { if (e.key === ' ') soltarEspacio(); });
  // El foco pasa de este documento a una pantalla (y de vuelta) sin que la ventana lo pierda: ahí la barra sigue valiendo.
  window.addEventListener('blur', function () { setTimeout(function () { if (!document.hasFocus()) soltarEspacio(); }, 0); });

  // ---- mensajes de las pantallas ----------------------------------------------------------------------------------------
  alMensaje['cb:cajas-listas'] = function (ficha, m) {
    if (!m.cajas || typeof m.cajas !== 'object') return;
    ficha.cajas = m.cajas;
    if (S.layout && !movimiento) dibujarConexiones(S.layout);
  };
  alMensaje['cb:lista'] = function (ficha, m) {
    ficha.estadoCarga = 'lista'; ficha.cajas = null; ficha.selCajas = null;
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
    pedirCajas();
  };
  alMensaje['cb:preparada'] = function (ficha, m) {
    ficha.paso = m.ok ? null : (m.paso_fallido || 1);
    pintarCabecera(ficha);
    ficha.selCajas = null; pedirCajas();                        // el estado ya está aplicado: se vuelve a medir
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
    var chip = $('chip-app');
    var contexto = !!(estado.hogar && estado.hogar.modo === 'contexto');
    Array.prototype.slice.call(document.querySelectorAll('.chip-origen, #chip-rama')).forEach(function (n) { n.remove(); });
    chip.hidden = contexto;
    if (!contexto) {
      var s = (estado.carriles.bases ? estado.carriles.bases.app : estado.carriles.base).servidor;
      var textos = { vivo: 'app: viva · :' + s.puerto, levantando: 'app: levantando…', error: 'app: con error', apagado: 'app: apagada' };
      chip.textContent = textos[s.estado] || 'app: ' + s.estado;
      chip.className = 'chip ' + s.estado;
      chip.title = s.error || 'Servidor de desarrollo de la rama principal';
    } else {                                                  // un chip por origen, y la rama del tablero
      var ref = $('chip-commit');
      var rama = h('span', { clase: 'chip', id: 'chip-rama', texto: 'tablero: ' + ((estado.tablero && estado.tablero.rama) || '?') + (estado.tablero && estado.tablero.sucio ? ' · ' + estado.tablero.sucio + ' sin commitear' : ''),
        title: 'Rama del repo de contexto: lo que se escribe en el tablero queda en ella' });
      ref.parentNode.insertBefore(rama, ref);
      estado.origenes.forEach(function (o) {
        var sv = (estado.carriles.bases || {})[o.id], st = sv ? sv.servidor.estado : (o.estado === 'listo' ? 'vivo' : 'sin-repo');
        var texto = o.tipo === 'app' ? o.nombre + ': ' + ({ vivo: 'viva · :' + (sv && sv.servidor.puerto), levantando: 'levantando…', error: 'con error', apagado: 'apagada', 'sin-repo': 'sin repo' }[st] || st) : o.nombre;
        var c = h('span', { clase: 'chip chip-origen ' + (o.tipo === 'app' ? st : ''), texto: texto, title: (sv && sv.servidor.error) || o.motivo || o.id });
        if (o.tipo === 'app' && (st === 'apagado' || st === 'error')) {
          c.style.cursor = 'pointer'; c.title += ' · clic para abrir';
          c.onclick = function () { post('/api/origenes/' + encodeURIComponent(o.id) + '/abrir', {}).then(refrescar); };
        }
        ref.parentNode.insertBefore(c, ref);
      });
    }
    $('chip-commit').textContent = estado.commit ? estado.commit.slice(0, 7) : '';
    $('chip-commit').title = contexto ? 'Commit del repo de contexto (rama del tablero)' : 'Commit actual de la rama principal';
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
    if (movimiento && S.estado) estado.posiciones = S.estado.posiciones;     // no pisar lo que se está arrastrando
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
      var p = vacio.querySelector('p');
      p.textContent = 'Agrega la primera pantalla como un archivo ';
      var cod = document.createElement('code');
      cod.textContent = ((estado.hogar && estado.hogar.ruta) || 'creative-board') + '/pantallas/<id>.json';
      p.appendChild(cod);
      p.appendChild(document.createTextNode(' (formato en references/contrato.md §4). Aparecerá aquí sin recargar.'));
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

  // ---- volver al orden automático (contrato.md §10, regla 4): de todo el tablero o de un flujo ----------------------------------
  var btnOrden = h('button', { id: 'btn-orden', clase: 'chip', texto: 'Orden', title: 'Orden de las pantallas: arrastra una pantalla para moverla; aquí vuelves al orden automático' });
  var panelOrden = h('aside', { id: 'panel-orden', hidden: '' });
  ['pointerdown', 'wheel', 'dblclick'].forEach(function (ev) { panelOrden.addEventListener(ev, function (e) { e.stopPropagation(); }, { passive: true }); });
  var barra = $('btn-errores').parentNode;
  barra.insertBefore(btnOrden, $('btn-errores'));
  document.body.appendChild(panelOrden);
  btnOrden.onclick = function () { panelOrden.hidden = !panelOrden.hidden; };

  function quitarPosiciones(cuerpo) {
    return post('/api/posiciones', cuerpo).then(function (r) { return r.json(); })
      .then(function (p) { if (p && p.pantallas) { S.estado.posiciones = p; redistribuir(); pintarOrden(); } });
  }
  function pintarOrden() {
    if (!S.estado || !S.estado.mapa) return;
    var pos = (S.estado.posiciones && S.estado.posiciones.pantallas) || {}, porFlujo = {}, total = 0;
    S.estado.pantallas.forEach(function (p) {
      if (p.retirada) return;
      p.tamanos.forEach(function (t) { if (pos[p.id + '@' + t]) { total++; var f = p.flujo || ''; (porFlujo[f] = porFlujo[f] || []).push(p.id + '@' + t); } });
    });
    btnOrden.textContent = 'Orden' + (total ? ' · ' + total + (total === 1 ? ' acomodada' : ' acomodadas') : ' · automático');
    panelOrden.textContent = '';
    panelOrden.appendChild(h('h3', { texto: 'Orden de las pantallas' }));
    panelOrden.appendChild(h('p', { clase: 'nota', texto: 'Arrastra una pantalla para moverla. Una pantalla nueva aparece junto a su flujo sin mover las que acomodaste. El orden es del equipo: queda en posiciones.json del tablero y se commitea con él.' }));
    var todas = h('button', { texto: 'Volver al orden automático: todo el tablero', onclick: function () { quitarPosiciones({ quitar_todo: true }); } });
    if (!total) todas.disabled = true;
    panelOrden.appendChild(todas);
    S.estado.mapa.flujos.concat([{ id: '', nombre: 'Sin flujo' }]).forEach(function (f) {
      var ks = porFlujo[f.id]; if (!ks) return;
      panelOrden.appendChild(h('div', {}, h('button', { texto: 'Solo el flujo «' + f.nombre + '» (' + ks.length + ')', onclick: function () { quitarPosiciones({ quitar: ks }); } })));
    });
  }
  alEstado.push(pintarOrden);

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
