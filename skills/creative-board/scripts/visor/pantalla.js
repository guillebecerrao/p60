/* Creative Board: script que el intermediario agrega a cada página HTML de la app (interfaz.md §3 y §4).

   No necesita compilarse ni usa dependencias. El intermediario lo sirve en /__cb/pantalla.js con su
   configuración delante:  window.__CB_CONFIG = { lienzo_origen, bloquear }.

   Hace dos cosas:
   1. Impide que la pantalla envíe datos a los destinos de analítica (reglas de `bloquear`).
   2. Habla con el lienzo por postMessage. Solo acepta mensajes de su origen y solo le responde a él.
        pantalla → lienzo   cb:lista { url, titulo, alto }      la página terminó de cargar
                            cb:preparada { ok, paso_fallido }    terminó de aplicar los pasos del estado
        lienzo → pantalla   cb:preparar { pasos }                aplica los pasos (contrato.md §4)
        pantalla → lienzo   cb:rueda { dy, x, y }                pinza sobre la pantalla: el lienzo acerca su vista
        pantalla → lienzo   cb:pan { dx, dy, shift }             rueda sobre una pantalla sin nada que desplazar: el lienzo se mueve
        pantalla → lienzo   cb:espacio { abajo }                 barra espaciadora (presionada o soltada) dentro de la pantalla: el lienzo pasa a mano
        lienzo → pantalla   cb:cajas { selectores }              pide medir los elementos que disparan transiciones (BL-029)
        pantalla → lienzo   cb:cajas-listas { cajas }            selector → {x,y,w,h} en la ventana de la pantalla, o null

   Los mensajes de comentarios (cb:modo, cb:elegido, cb:ubicar, cb:copiar) los agrega la pieza de comentarios
   en `escuchar` y con el objeto `window.__cb`. */
(function () {
  'use strict';
  if (window.__cb) return;
  var cfg = window.__CB_CONFIG || {};
  var cb = (window.__cb = { version: 1, bloqueadas: [], mensajes: {} });
  var padre = window.parent !== window ? window.parent : null;
  var origenLienzo = cfg.lienzo_origen;
  var RUTA_BLOQUEADO = '/__cb/bloqueado';

  function enviar(msg) { if (padre && origenLienzo) padre.postMessage(msg, origenLienzo); }

  // ------------------------------------------------------------------------------------------------
  // 1. Analítica bloqueada por defecto
  //
  // Corre antes que cualquier otro script de la página (el intermediario lo pone al inicio del <head>).
  // Los destinos bloqueados se redirigen a /__cb/bloqueado, que responde vacío: la pantalla no se rompe
  // y la petición nunca sale de esta máquina. Cubre fetch, XMLHttpRequest, sendBeacon y los atributos
  // src/href creados desde JavaScript; las etiquetas que ya venían en el HTML las reescribe el intermediario.
  // ------------------------------------------------------------------------------------------------
  var reglas = (cfg.bloquear || []).map(function (r) {
    return [r[0] ? new RegExp(r[0]) : null, r[1] ? new RegExp(r[1]) : null];
  });

  function bloqueada(url) {
    if (!reglas.length || url == null) return false;
    var u;
    try { u = new URL(String(url), location.href); } catch (e) { return false; }
    if (u.protocol !== 'http:' && u.protocol !== 'https:') return false;
    if (u.pathname === RUTA_BLOQUEADO) return false;
    var host = u.hostname.toLowerCase();
    for (var i = 0; i < reglas.length; i++) {
      if (reglas[i][0] && !reglas[i][0].test(host)) continue;
      if (reglas[i][1] && !reglas[i][1].test(u.pathname)) continue;
      return true;
    }
    return false;
  }
  var enviarBeacon = navigator.sendBeacon ? navigator.sendBeacon.bind(navigator) : null;
  function registrar(url) {
    var host = '';
    try { host = new URL(String(url), location.href).hostname; } catch (e) {}
    cb.bloqueadas.push(host || String(url).slice(0, 80));
    if (enviarBeacon) { try { enviarBeacon(RUTA_BLOQUEADO + '?u=' + encodeURIComponent(host)); } catch (e) {} }
  }
  function revisar(url) {
    if (bloqueada(url)) { registrar(url); return RUTA_BLOQUEADO; }
    return url;
  }

  if (window.fetch) {
    var fetchOriginal = window.fetch;
    window.fetch = function (entrada, init) {
      var url = typeof entrada === 'string' || entrada instanceof URL ? entrada : entrada && entrada.url;
      if (bloqueada(url)) { registrar(url); return Promise.resolve(new Response('', { status: 200 })); }
      return fetchOriginal.apply(this, arguments);
    };
  }
  var abrirOriginal = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (metodo, url) {
    var a = Array.prototype.slice.call(arguments);
    a[1] = revisar(url);
    return abrirOriginal.apply(this, a);
  };
  if (enviarBeacon) {
    navigator.sendBeacon = function (url, datos) {
      if (bloqueada(url)) { registrar(url); return true; }
      return enviarBeacon(url, datos);
    };
  }
  [[window.HTMLScriptElement, 'src'], [window.HTMLImageElement, 'src'], [window.HTMLIFrameElement, 'src'],
   [window.HTMLLinkElement, 'href']].forEach(function (par) {
    if (!par[0]) return;
    var d = Object.getOwnPropertyDescriptor(par[0].prototype, par[1]);
    if (!d || !d.set) return;
    Object.defineProperty(par[0].prototype, par[1], {
      configurable: true, enumerable: d.enumerable, get: d.get,
      set: function (v) { d.set.call(this, revisar(v)); }
    });
  });
  var setAttributeOriginal = Element.prototype.setAttribute;
  Element.prototype.setAttribute = function (nombre, valor) {
    if (nombre === 'src' || nombre === 'href') valor = revisar(valor);
    return setAttributeOriginal.call(this, nombre, valor);
  };

  // ------------------------------------------------------------------------------------------------
  // 2. Pasos del estado (contrato.md §4): almacenamiento → carga con la consulta → clic y esperar
  //
  // El lienzo carga la ruta con su `?consulta` ya puesta, así que normalmente la carga la hace él. Lo que no
  // puede hacer es dejar valores en el almacenamiento del origen de la pantalla: lo hace este script y, si algo
  // cambió, recarga una vez para que la app los lea al arrancar. Los pasos se guardan en sessionStorage de la
  // pantalla para que una recarga (la recarga en caliente del servidor de desarrollo) vuelva a dejarla en su estado.
  // ------------------------------------------------------------------------------------------------
  // sessionStorage lo comparten todos los marcos del mismo origen dentro de una pestaña: cada pantalla guarda lo suyo
  // bajo su propio nombre de marco (el lienzo pone `name="cb:<id>@<tamano>"` y `window.name` sobrevive a las recargas).
  var SUFIJO = ':' + window.name;
  var CLAVE_PASOS = '__cb_pasos' + SUFIJO, CLAVE_INTENTOS = '__cb_intentos' + SUFIJO, CLAVE_RUTA = '__cb_ruta' + SUFIJO;
  var TOPE_MS = 5000;

  function guardado(clave) { try { return JSON.parse(sessionStorage.getItem(clave)); } catch (e) { return null; } }
  function guardar(clave, valor) { try { sessionStorage.setItem(clave, JSON.stringify(valor)); } catch (e) {} }
  function olvidar() { try { [CLAVE_PASOS, CLAVE_INTENTOS, CLAVE_RUTA].forEach(function (k) { sessionStorage.removeItem(k); }); } catch (e) {} }
  function dormir(ms) { return new Promise(function (ok) { setTimeout(ok, ms); }); }

  function esperarElemento(selector, limite) {
    var fin = Date.now() + limite;
    return new Promise(function (ok) {
      (function sondear() {
        var el = null;
        try { el = document.querySelector(selector); } catch (e) { return ok(null); }
        if (el || Date.now() > fin) return ok(el);
        setTimeout(sondear, 50);
      })();
    });
  }

  // Devuelve { ok, paso_fallido } o null si la página se está recargando y seguirá en la carga siguiente.
  async function aplicarPasos(pasos) {
    var i, p, fallo = null;
    // 1. almacenamiento
    var cambio = false;
    for (i = 0; i < pasos.length; i++) {
      p = pasos[i];
      if (p.accion !== 'almacenamiento') continue;
      try {
        var almacen = p.donde === 'sesion' ? sessionStorage : localStorage;
        if (almacen.getItem(p.clave) !== String(p.valor)) { almacen.setItem(p.clave, String(p.valor)); cambio = true; }
      } catch (e) { if (fallo === null) fallo = i + 1; }
    }
    var intentos = guardado(CLAVE_INTENTOS) || 0;
    if (cambio && intentos < 2) { guardar(CLAVE_INTENTOS, intentos + 1); location.reload(); return null; }
    // 2. carga con la consulta
    for (i = 0; i < pasos.length; i++) {
      p = pasos[i];
      if (p.accion !== 'url') continue;
      if (location.search !== p.consulta) {
        if (intentos < 2) { guardar(CLAVE_INTENTOS, intentos + 1); location.replace(location.pathname + p.consulta + location.hash); return null; }
        if (fallo === null) fallo = i + 1;
      }
    }
    // 3. clic y esperar, en el orden escrito
    for (i = 0; i < pasos.length && fallo === null; i++) {
      p = pasos[i];
      if (p.accion === 'clic') {
        var el = await esperarElemento(p.selector, 2000);
        if (!el) { fallo = i + 1; break; }
        el.click();
      } else if (p.accion === 'esperar') {
        if (p.selector) { if (!(await esperarElemento(p.selector, TOPE_MS))) fallo = i + 1; }
        else await dormir(Math.max(0, Math.min(+p.ms || 0, TOPE_MS)));
      }
    }
    try { sessionStorage.removeItem(CLAVE_INTENTOS); } catch (e) {}
    return { ok: fallo === null, paso_fallido: fallo };
  }

  async function preparar(pasos) {
    var r = await aplicarPasos(pasos);
    if (r) enviar({ type: 'cb:preparada', ok: r.ok, paso_fallido: r.paso_fallido });
  }

  // ------------------------------------------------------------------------------------------------
  // Mensajes con el lienzo
  // ------------------------------------------------------------------------------------------------
  cb.mensajes['cb:preparar'] = function (m) {
    var pasos = Array.isArray(m.pasos) ? m.pasos : [];
    if (!pasos.length) { olvidar(); return enviar({ type: 'cb:preparada', ok: true, paso_fallido: null }); }
    guardar(CLAVE_PASOS, pasos);
    guardar(CLAVE_RUTA, location.pathname);
    preparar(pasos);
  };

  // Otras piezas agregan su manejador en `window.__cb.mensajes['cb:…']`.
  window.addEventListener('message', function (e) {
    if (!padre || e.source !== padre || e.origin !== origenLienzo) return;
    var m = e.data;
    if (!m || typeof m.type !== 'string') return;
    var f = cb.mensajes[m.type];
    if (f) f(m, e);
  });

  cb.enviar = enviar;

  // Dentro del lienzo, la barra de desarrollo de Astro estorba y se oculta (solo en el marco, solo en pantalla).
  if (padre) {
    var estilo = document.createElement('style');
    estilo.setAttribute('data-cb-ui', '');
    // overscroll-behavior: al llegar al final de la pantalla, el desplazamiento no se encadena al lienzo (BL-031).
    estilo.textContent = 'astro-dev-toolbar{display:none!important}html,body{overscroll-behavior:contain!important}';
    document.documentElement.appendChild(estilo);
    // La pinza del trackpad (rueda con Ctrl) sobre la pantalla agrandaría la página entera del tablero. Se frena aquí y
    // se le avisa al lienzo, que acerca su vista hacia ese punto. El desplazamiento normal sigue siendo de la pantalla.
    window.addEventListener('wheel', function (e) {
      if (!e.ctrlKey) return;
      e.preventDefault();
      enviar({ type: 'cb:rueda', dy: e.deltaY * (e.deltaMode === 1 ? 16 : 1), x: e.clientX, y: e.clientY });
    }, { passive: false, capture: true });
    // La pantalla recibe la rueda directamente. Si no hay nada que desplazar en esa dirección (página completa, o una
    // página que cabe entera), la rueda se le pasa al lienzo para que no quede bloqueado; si lo hay, se desplaza la
    // pantalla y, al llegar al final, el desplazamiento no se encadena al lienzo (overscroll-behavior).
    // Qué hacer con una rueda sin Ctrl sobre la pantalla (pura, para probarla): `puede` = algo bajo el puntero se desplaza
    // en esa dirección; `hay` = algo se desplaza en alguna dirección de ese eje. Safari no siempre respeta
    // overscroll-behavior, así que en el tope o el final se frena la rueda a mano y no se encadena al lienzo.
    cb.decidirRueda = function (puede, hay) { return puede ? 'nativa' : hay ? 'frenar' : 'lienzo'; };
    var desplazable = function (el, vertical, signo) {       // signo: 0 = en cualquier dirección del eje
      for (; el && el.nodeType === 1; el = el.parentElement) {
        var s = getComputedStyle(el), o = vertical ? s.overflowY : s.overflowX;
        var raiz = el === document.documentElement || el === document.body;
        if (raiz ? o === 'hidden' : (o !== 'auto' && o !== 'scroll')) continue;
        var pos = vertical ? el.scrollTop : el.scrollLeft;
        var max = vertical ? el.scrollHeight - el.clientHeight : el.scrollWidth - el.clientWidth;
        if (raiz) pos = vertical ? (window.pageYOffset || 0) : (window.pageXOffset || 0);
        if (max <= 1) continue;
        if (!signo || (signo > 0 && pos < max - 1) || (signo < 0 && pos > 0)) return true;
      }
      return false;
    };
    window.addEventListener('wheel', function (e) {
      if (e.ctrlKey || e.metaKey || e.defaultPrevented) return;
      var k = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? window.innerHeight : 1;
      var dx = e.deltaX * k, dy = e.deltaY * k, vertical = Math.abs(dy) >= Math.abs(dx) && !e.shiftKey;
      var d = vertical ? dy : (e.shiftKey && !dx ? dy : dx);
      var h = e.shiftKey && !dx ? false : vertical;
      var que = cb.decidirRueda(desplazable(e.target, h, d < 0 ? -1 : 1), desplazable(e.target, h, 0));
      if (que === 'nativa') return;
      e.preventDefault();
      if (que === 'lienzo') enviar({ type: 'cb:pan', dx: dx, dy: dy, shift: !!e.shiftKey });
    }, { passive: false });
    // Mantener la barra espaciadora mueve el lienzo aunque el puntero esté sobre la pantalla: el foco puede estar aquí
    // dentro, así que se le avisa al lienzo. No se toca donde la barra es parte de usar la página (campos, botones).
    var espacio = function (e, abajo) {
      if (e.key !== ' ' && e.code !== 'Space') return;
      var t = e.target;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT|BUTTON|A|SUMMARY)$/.test(t.tagName))) return;
      if (abajo) e.preventDefault();
      enviar({ type: 'cb:espacio', abajo: abajo });
    };
    window.addEventListener('keydown', function (e) { espacio(e, true); }, true);
    window.addEventListener('keyup', function (e) { espacio(e, false); }, true);
  }

  // Cajas de los elementos que disparan transiciones (BL-029). Se miden en la ventana de la pantalla (lo que se ve en
  // la tarjeta) y se reenvían cuando cambian el desplazamiento o el tamaño, y unas veces tras la petición por si la
  // página termina de pintarse después.
  var selectoresCajas = [], pendienteCajas = false, ultimasCajas = '';
  function medirCajas() {
    var cajas = {};
    selectoresCajas.forEach(function (sel) {
      var el = null, r;
      try { el = document.querySelector(sel); } catch (e) {}
      if (!el) return (cajas[sel] = null);
      r = el.getBoundingClientRect();
      cajas[sel] = r.width > 0 && r.height > 0 ? { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) } : null;
    });
    var json = JSON.stringify(cajas);
    if (json === ultimasCajas) return;
    ultimasCajas = json;
    enviar({ type: 'cb:cajas-listas', cajas: cajas });
  }
  function medirPronto() {
    if (pendienteCajas || !selectoresCajas.length) return;
    pendienteCajas = true;
    requestAnimationFrame(function () { pendienteCajas = false; medirCajas(); });
  }
  cb.mensajes['cb:cajas'] = function (m) {
    selectoresCajas = (Array.isArray(m.selectores) ? m.selectores : []).filter(function (s) { return typeof s === 'string'; }).slice(0, 200);
    ultimasCajas = '';
    medirCajas();
    [400, 1200, 3000].forEach(function (ms) { setTimeout(medirCajas, ms); });
  };
  if (padre) {
    window.addEventListener('scroll', medirPronto, { passive: true, capture: true });
    window.addEventListener('resize', medirPronto);
  }

  // Scroll sincronizado con la tarjeta hermana (BL-037). Emite el ancla visible en el borde superior, a lo más una vez por
  // cuadro; lo que provoca el lienzo se marca (`esperado`) y no se reemite. Solo el desplazamiento del documento.
  if (padre && window.CBScrollPareja) {
    var SP = window.CBScrollPareja, esperado = null, pendienteScroll = false, limpiar = 0;
    var maxScroll = function () { return Math.max(0, Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0) - window.innerHeight); };
    var anclas = function () {
      var y0 = window.pageYOffset || 0, r = [], els = document.querySelectorAll('[id]');
      for (var i = 0; i < els.length && r.length < 400; i++) {
        var b = els[i].getBoundingClientRect();
        if (b.height >= 40 && els[i] !== document.body) r.push({ id: els[i].id, top: b.top + y0, h: b.height });
      }
      return r;
    };
    window.addEventListener('scroll', function () {
      var y = window.pageYOffset || 0;
      if (esperado !== null) { var mio = Math.abs(y - esperado) <= 2; esperado = null; if (mio) return; }
      if (pendienteScroll) return;
      pendienteScroll = true;
      requestAnimationFrame(function () {
        pendienteScroll = false;
        var a = SP.ancla(anclas(), window.pageYOffset || 0, maxScroll());
        enviar({ type: 'cb:scroll-pareja', id: a.id, f: a.f, p: a.p });
      });
    }, { passive: true });
    cb.mensajes['cb:scroll-de-pareja'] = function (m) {
      if (!SP.valido(m)) return;
      var hallado = null, el = null;
      if (m.id) { try { el = document.getElementById(m.id); } catch (e) {} }
      if (el) { var b = el.getBoundingClientRect(); hallado = { top: b.top + (window.pageYOffset || 0), h: b.height }; }
      var max = maxScroll(), y = SP.destino({ id: m.id, f: m.f, p: m.p }, hallado, max);
      if (y === null || Math.abs(y - (window.pageYOffset || 0)) <= 1) return;
      esperado = y;
      window.scrollTo({ top: y, left: window.pageXOffset || 0, behavior: 'instant' });
      clearTimeout(limpiar); limpiar = setTimeout(function () { esperado = null; }, 250);
    };
  }

  function lista() {
    enviar({ type: 'cb:lista', url: location.pathname + location.search, titulo: document.title,
             alto: Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0) });
    // Si el lienzo ya preparó esta pantalla antes (recarga en caliente), se deja otra vez en su estado.
    var pasos = guardado(CLAVE_PASOS);
    if (padre && pasos && guardado(CLAVE_RUTA) === location.pathname) preparar(pasos);
  }
  if (document.readyState === 'complete') lista(); else window.addEventListener('load', lista);
})();
