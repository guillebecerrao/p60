/* Creative Board: parte «Comentarios» del script que el intermediario agrega a cada página (interfaz.md §4).

   No se carga por su cuenta: `cb.py` la sirve a continuación de `pantalla.js` dentro de /__cb/pantalla.js, y usa su
   objeto `window.__cb` (`cb.mensajes`, `cb.enviar`). Sin compilación ni dependencias.

   lienzo → pantalla   cb:modo { comentar }        entra o sale del modo comentar: la app deja de reaccionar a los clics
                       cb:ubicar { anclas }        reubica anclas guardadas contra el documento vivo
                       cb:desplazar { y }          desplaza la pantalla hasta esa posición de la página
                       cb:copiar { comentario }    arma la copia de lo que está a la vista
   pantalla → lienzo   cb:elegido { ancla | caja, cerca, vista, url }   el builder señaló un elemento o dibujó una región
                       cb:ubicado { resultados }   por ancla: id, marca, detalle, selector, caja
                       cb:copia-lista { comentario, ok, bytes, error, datos }   `datos` = { html, recursos } (ver abajo)
                       cb:scroll { x, y, ancho, alto, alto_pagina }              desplazamiento de la pantalla (pines)
                       cb:cancelar                                              Esc dentro de la pantalla

   Las huellas y su normalización son las de contrato.md §5.2: cambiarlas invalida los comentarios ya guardados.
   Las coordenadas de `caja` son de la PÁGINA, no de la ventana: así el pin cae en su lugar aunque el elemento esté
   bajo el pliegue (el lienzo resta el desplazamiento que informa `cb:scroll`). */
(function () {
  'use strict';
  var cb = window.__cb;
  if (!cb || cb.comentarios) return;
  cb.comentarios = true;
  var padre = window.parent !== window ? window.parent : null;
  if (!padre) return;                                // fuera del lienzo no hay nada que comentar

  // ----------------------------------------------------------------------------------------------------------
  // Huellas, selectores y descripción de un elemento
  // ----------------------------------------------------------------------------------------------------------
  function hash(s) { var h = 5381; for (var i = 0; i < s.length; i++) h = ((h * 33) + s.charCodeAt(i)) % 4294967296; return h.toString(36); }
  function normHtml(el) {
    return el.outerHTML.replace(/\sdata-(?:astro-source-[a-z]+|cb-[a-z-]+)(?:="[^"]*")?/g, '').replace(/\s+/g, ' ').trim();
  }
  function normText(el) { return (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim(); }

  // Astro (desarrollo) marca cada elemento con su archivo y línea, pero su barra de desarrollo borra esos atributos
  // al cargar: se capturan en cuanto el elemento entra al documento (este script corre al inicio del <head>).
  var fuentes = new WeakMap();
  function guardarFuente(n) {
    if (n.nodeType !== 1) return;
    var f = n.getAttribute('data-astro-source-file');
    if (f) fuentes.set(n, { archivo: f, loc: n.getAttribute('data-astro-source-loc') });
    for (var c = n.firstElementChild; c; c = c.nextElementSibling) guardarFuente(c);
  }
  guardarFuente(document.documentElement);
  new MutationObserver(function (ms) { ms.forEach(function (m) { m.addedNodes.forEach(guardarFuente); }); })
    .observe(document, { childList: true, subtree: true });

  // Sube hasta un id único, un data-testid único o <body>; etiqueta + :nth-of-type; nunca clases.
  function selectorDe(el) {
    var partes = [];
    while (el && el.nodeType === 1 && el !== document.documentElement) {
      if (el.id && document.querySelectorAll('#' + CSS.escape(el.id)).length === 1) { partes.unshift('#' + CSS.escape(el.id)); break; }
      var tid = el.getAttribute('data-testid');
      if (tid && document.querySelectorAll('[data-testid="' + CSS.escape(tid) + '"]').length === 1) { partes.unshift('[data-testid="' + CSS.escape(tid) + '"]'); break; }
      if (el === document.body) { partes.unshift('body'); break; }
      var tag = el.tagName.toLowerCase(), mismos = [], hermanos = el.parentElement ? el.parentElement.children : [];
      for (var i = 0; i < hermanos.length; i++) if (hermanos[i].tagName === el.tagName) mismos.push(hermanos[i]);
      partes.unshift(mismos.length > 1 ? tag + ':nth-of-type(' + (mismos.indexOf(el) + 1) + ')' : tag);
      el = el.parentElement;
    }
    return partes.join(' > ');
  }

  // Un elemento fijo o pegajoso (la barra de arriba) no se mueve con la página: su posición «de página» depende de
  // cuánto se había desplazado quien miraba. Se guarda como si la página estuviera arriba del todo, para que el
  // ancla sea estable y no cambie cada vez que se reubica con otro desplazamiento.
  function esFijo(el) {
    for (var e = el; e && e.nodeType === 1; e = e.parentElement) {
      var p = getComputedStyle(e).position;
      if (p === 'fixed' || p === 'sticky') return true;
    }
    return false;
  }
  function cajaPagina(el) {
    var r = el.getBoundingClientRect(), f = esFijo(el);
    return { x: Math.round(r.left + (f ? 0 : window.scrollX)), y: Math.round(r.top + (f ? 0 : window.scrollY)), ancho: Math.round(r.width), alto: Math.round(r.height) };
  }

  function fuenteDe(el) {
    var f = fuentes.get(el);
    if (!f) return null;
    var m = /^(\d+):(\d+)$/.exec(f.loc || '');
    return { archivo: f.archivo, linea: m ? +m[1] : null, columna: m ? +m[2] : null };
  }

  function describir(el) {
    var texto = normText(el), html = normHtml(el);
    return { selector: selectorDe(el), etiqueta: el.tagName.toLowerCase(), texto: texto.slice(0, 300),
             huella_texto: hash(texto), huella_html: hash(html), html: html.slice(0, 600),
             caja: cajaPagina(el), fuente: fuenteDe(el) };
  }

  function vistaActual() {
    return { ancho: window.innerWidth, alto: window.innerHeight, scroll_x: Math.round(window.scrollX), scroll_y: Math.round(window.scrollY) };
  }
  function urlActual() { return location.pathname + location.search; }

  // ----------------------------------------------------------------------------------------------------------
  // Desplazamiento: el lienzo lo necesita para ubicar los pines cuando el elemento está bajo el pliegue
  // ----------------------------------------------------------------------------------------------------------
  var scrollPendiente = false;
  function informarScroll() {
    scrollPendiente = false;
    cb.enviar({ type: 'cb:scroll', x: Math.round(window.scrollX), y: Math.round(window.scrollY), ancho: window.innerWidth,
                alto: window.innerHeight, alto_pagina: Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0) });
  }
  function programarScroll() { if (!scrollPendiente) { scrollPendiente = true; requestAnimationFrame(informarScroll); } }
  window.addEventListener('scroll', programarScroll, { passive: true });
  window.addEventListener('resize', programarScroll);
  if (document.readyState === 'complete') programarScroll(); else window.addEventListener('load', programarScroll);

  // ----------------------------------------------------------------------------------------------------------
  // Modo comentar: señalar un elemento (clic) o una región (arrastre)
  // ----------------------------------------------------------------------------------------------------------
  var caja = document.createElement('div');
  caja.setAttribute('data-cb-ui', '');
  caja.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;border:2px solid #ff3d7f;background:rgba(255,61,127,.14);border-radius:3px;display:none;box-sizing:border-box';
  var modo = false, actual = null, arrastre = null;

  function señalable(el) { return el && el.nodeType === 1 && !el.hasAttribute('data-cb-ui') && el !== document.documentElement; }
  function bajo(x, y) { var el = document.elementFromPoint(x, y); return señalable(el) ? el : null; }
  function pintarCaja(x, y, w, h) {
    var s = caja.style;
    s.display = 'block'; s.left = x + 'px'; s.top = y + 'px'; s.width = w + 'px'; s.height = h + 'px';
  }
  function frenar(e) { e.preventDefault(); e.stopPropagation(); e.stopImmediatePropagation(); }

  function alMover(e) {
    if (arrastre) {
      var x = Math.min(arrastre.x, e.clientX), y = Math.min(arrastre.y, e.clientY);
      var w = Math.abs(e.clientX - arrastre.x), h = Math.abs(e.clientY - arrastre.y);
      if (w > 6 || h > 6) arrastre.region = true;
      if (arrastre.region) pintarCaja(x, y, w, h);
      return;
    }
    var el = bajo(e.clientX, e.clientY);
    if (!el) return;
    actual = el;
    var r = el.getBoundingClientRect();
    pintarCaja(r.left, r.top, r.width, r.height);
  }
  function alBajar(e) {
    frenar(e);
    if (e.button !== 0) return;
    arrastre = { x: e.clientX, y: e.clientY, region: false };
  }
  function alSubir(e) {
    frenar(e);
    var a = arrastre;
    arrastre = null;
    if (!a) return;
    if (a.region) {
      var x = Math.min(a.x, e.clientX), y = Math.min(a.y, e.clientY);
      var w = Math.abs(e.clientX - a.x), h = Math.abs(e.clientY - a.y);
      var c = { x: Math.round(x + window.scrollX), y: Math.round(y + window.scrollY), ancho: Math.round(w), alto: Math.round(h) };
      // «cerca»: el elemento más pequeño que contiene la región.
      var el = bajo(x + w / 2, y + h / 2), cerca = null;
      while (el && el !== document.documentElement) {
        var r = el.getBoundingClientRect();
        if (r.left <= x + 1 && r.top <= y + 1 && r.right >= x + w - 1 && r.bottom >= y + h - 1) { cerca = describir(el); break; }
        el = el.parentElement;
      }
      cb.enviar({ type: 'cb:elegido', caja: c, cerca: cerca, vista: vistaActual(), url: urlActual() });
    } else {
      var objetivo = bajo(e.clientX, e.clientY) || actual;
      if (objetivo) cb.enviar({ type: 'cb:elegido', ancla: describir(objetivo), vista: vistaActual(), url: urlActual() });
    }
  }
  function alTeclado(e) { if (e.key === 'Escape') { frenar(e); cb.enviar({ type: 'cb:cancelar' }); } }
  var BLOQUEAR = ['click', 'dblclick', 'auxclick', 'contextmenu', 'submit', 'dragstart', 'touchstart'];

  function poner(si) {
    modo = !!si;
    var f = modo ? 'addEventListener' : 'removeEventListener';
    document[f]('mousemove', alMover, true);
    document[f]('mousedown', alBajar, true);
    document[f]('mouseup', alSubir, true);
    document[f]('keydown', alTeclado, true);
    BLOQUEAR.forEach(function (t) { document[f](t, frenar, true); });
    if (modo) (document.body || document.documentElement).appendChild(caja);
    else { caja.style.display = 'none'; caja.remove(); arrastre = null; }
    document.documentElement.style.cursor = modo ? 'crosshair' : '';
  }
  cb.mensajes['cb:modo'] = function (m) { poner(m.comentar); };

  // ----------------------------------------------------------------------------------------------------------
  // Reubicar anclas guardadas (vigencia, contrato.md §5.5)
  // ----------------------------------------------------------------------------------------------------------
  function parecido(x, y) {                                // proporción de palabras compartidas
    var A = x.toLowerCase().split(/\s+/).filter(Boolean), B = y.toLowerCase().split(/\s+/).filter(Boolean);
    if (!A.length && !B.length) return 1;
    var n = 0; A.forEach(function (w) { if (B.indexOf(w) >= 0) n++; });
    return n / Math.max(A.length, B.length);
  }

  // Devuelve { marca, detalle, selector, caja }. El selector es estructural: si se insertó un hermano antes, puede
  // apuntar a OTRO elemento; por eso, si lo encontrado no coincide, se busca el original por contenido.
  function ubicar(a) {
    var el = null, como = 'selector';
    try { el = document.querySelector(a.selector); } catch (e) {}
    if (el && el.tagName.toLowerCase() !== a.etiqueta) el = null;
    if (!el || hash(normHtml(el)) !== a.huella_html) {
      var todos = document.getElementsByTagName(a.etiqueta), porHtml = null, porTexto = null;
      for (var i = 0; i < todos.length; i++) {
        if (todos[i] === el || todos[i].hasAttribute('data-cb-ui')) continue;
        if (!porHtml && hash(normHtml(todos[i])) === a.huella_html) porHtml = todos[i];
        if (!porTexto && a.texto && hash(normText(todos[i])) === a.huella_texto) porTexto = todos[i];
      }
      if (porHtml) { el = porHtml; como = 'contenido'; }
      else if (!el && porTexto) { el = porTexto; como = 'contenido'; }
    }
    // El selector cayó en un elemento sin parecido con el original: lo más probable es que se eliminó.
    if (el && como === 'selector' && hash(normText(el)) !== a.huella_texto && parecido(normText(el), a.texto || '') < 0.4) {
      return { marca: 'ancla-perdida', detalle: null, selector: null, caja: null };
    }
    if (!el) return { marca: 'ancla-perdida', detalle: null, selector: null, caja: null };
    var ahora = describir(el);
    var igualTexto = ahora.huella_texto === a.huella_texto, igualHtml = ahora.huella_html === a.huella_html;
    var movida = como === 'contenido';
    return {
      marca: (igualTexto && igualHtml) ? 'vigente' : 'cambio',     // movida sin cambiar de contenido sigue vigente
      detalle: { texto: !igualTexto, html: !igualHtml, movida: movida },
      selector: ahora.selector, caja: ahora.caja, fijo: esFijo(el),
    };
  }

  cb.mensajes['cb:desplazar'] = function (m) {       // «Ir a la pantalla» del panel: lleva la vista hasta el comentario
    var y = Number(m.y);
    if (isFinite(y)) window.scrollTo({ top: Math.max(0, y), left: window.scrollX, behavior: 'smooth' });
  };

  cb.mensajes['cb:ubicar'] = function (m) {
    var resultados = (Array.isArray(m.anclas) ? m.anclas : []).map(function (a) {
      var r;
      try { r = ubicar(a); } catch (e) { r = { marca: 'cambio', detalle: null, selector: null, caja: null }; }
      r.id = a.id;
      return r;
    });
    cb.enviar({ type: 'cb:ubicado', resultados: resultados });
  };

  // ----------------------------------------------------------------------------------------------------------
  // Copia de pantalla (contrato.md §7): HTML + recursos que el servidor nombra por su hash
  //
  // La copia guarda lo que el builder tenía a la vista y NO recorre la página. Las imágenes, fuentes y demás
  // binarios no se incrustan: cada uno sale como un marcador `@@CB:n@@` y viaja aparte; el servidor lo reemplaza
  // por `recursos/<hash>.<ext>`. Un recurso que no se pudo descargar conserva su dirección original.
  // ----------------------------------------------------------------------------------------------------------
  var MIME_EXT = { 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'image/gif': 'gif', 'image/svg+xml': 'svg',
                   'image/avif': 'avif', 'image/x-icon': 'ico', 'image/vnd.microsoft.icon': 'ico', 'font/woff2': 'woff2',
                   'font/woff': 'woff', 'font/ttf': 'ttf', 'font/otf': 'otf', 'application/font-woff2': 'woff2',
                   'application/font-woff': 'woff', 'application/vnd.ms-fontobject': 'eot' };

  function Recursos() {
    this.porUrl = {}; this.lista = []; this.fallidos = [];
  }
  // Devuelve una promesa del texto que reemplaza a `url` (el marcador, o la dirección original si falla).
  Recursos.prototype.pedir = function (url) {
    var yo = this;
    if (yo.porUrl[url]) return yo.porUrl[url];
    return (yo.porUrl[url] = fetch(url).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.blob();
    }).then(function (b) {
      return new Promise(function (ok, ko) {
        var fr = new FileReader();
        fr.onload = function () { ok({ b: b, data: String(fr.result).split(',')[1] || '' }); };
        fr.onerror = ko; fr.readAsDataURL(b);
      });
    }).then(function (d) {
      var ext = '', m = /\.([A-Za-z0-9]{1,8})(?:[?#]|$)/.exec(new URL(url).pathname + '#');
      if (m) ext = m[1].toLowerCase();
      if (!ext) ext = MIME_EXT[(d.b.type || '').split(';')[0]] || 'bin';
      var ref = yo.lista.length + 1;
      yo.lista.push({ ref: ref, ext: ext, base64: d.data });
      return '@@CB:' + ref + '@@';
    }, function () { yo.fallidos.push(url); return url; }));
  };

  function absoluta(raw, base) { try { return new URL(raw, base).href; } catch (e) { return null; } }

  // Reemplaza cada url(...) de un texto CSS. `base` resuelve las rutas relativas (la hoja, o la página).
  function recursosEnCss(css, base, rec) {
    var re = /url\(\s*(['"]?)([^'")]+)\1\s*\)/g, m, trabajos = [], vistos = {};
    while ((m = re.exec(css))) {
      var raw = m[2];
      if (/^(data:|#|about:|blob:)/.test(raw) || vistos[raw]) continue;
      vistos[raw] = 1;
      (function (raw) {
        var abs = absoluta(raw, base);
        if (!abs) return;
        trabajos.push(rec.pedir(abs).then(function (nuevo) { return [raw, nuevo]; }));
      })(raw);
    }
    return Promise.all(trabajos).then(function (pares) {
      var mapa = {};
      pares.forEach(function (p) { mapa[p[0]] = p[1]; });
      return css.replace(re, function (todo, q, raw) { return mapa[raw] ? 'url("' + mapa[raw] + '")' : todo; });
    });
  }

  function claveFuente(familia, peso, estilo, rango) {
    var p = String(peso || '400').replace('normal', '400').replace('bold', '700').trim();
    var r = String(rango || 'U+0-10FFFF').toUpperCase().split(',').map(function (x) {
      return x.replace(/U\+/, '').trim().split('-').map(function (h) { return parseInt(h, 16); }).join('-');
    }).join(',');
    return [String(familia).replace(/['"]/g, '').trim().toLowerCase(), p, String(estilo || 'normal').trim(), r].join('|');
  }
  // Solo las reglas @font-face que la página usó: las demás no pesan ni piden red al abrir la copia.
  function soloFuentesUsadas(css, usadas) {
    return css.replace(/@font-face\s*\{[^}]*\}/g, function (bloque) {
      function prop(n) { var m = new RegExp(n + '\\s*:\\s*([^;}]+)').exec(bloque); return m ? m[1].trim() : ''; }
      return usadas[claveFuente(prop('font-family'), prop('font-weight'), prop('font-style'), prop('unicode-range'))] ? bloque : '';
    });
  }

  function cssDeHoja(hoja, usadas, rec) {
    var base = hoja.href || location.href, reglas;
    try { reglas = hoja.cssRules; } catch (e) {            // de otro origen sin CORS: se intenta bajar el texto
      if (!hoja.href) return Promise.resolve('');
      return fetch(hoja.href).then(function (r) { return r.text(); })
        .then(function (t) { return recursosEnCss(soloFuentesUsadas(t, usadas), base, rec); }, function () { return ''; });
    }
    var medio = hoja.media && hoja.media.mediaText;
    var texto = '';
    var subhojas = [];
    for (var i = 0; i < reglas.length; i++) {
      var r = reglas[i];
      if (r.type === 3 && r.styleSheet) subhojas.push(cssDeHoja(r.styleSheet, usadas, rec));   // @import
      else texto += r.cssText + '\n';
    }
    return Promise.all(subhojas).then(function (ss) {
      return recursosEnCss(soloFuentesUsadas(texto, usadas), base, rec).then(function (css) {
        css = ss.join('') + css;
        return medio && medio !== 'all' ? '@media ' + medio + '{' + css + '}' : css;
      });
    });
  }

  async function armarCopia() {
    var rec = new Recursos();
    var t0 = performance.now();
    if (document.fonts && document.fonts.ready) await document.fonts.ready;
    var usadas = {};
    if (document.fonts) document.fonts.forEach(function (f) { if (f.status === 'loaded') usadas[claveFuente(f.family, f.weight, f.style, f.unicodeRange)] = 1; });
    var estabaComentando = modo;
    if (estabaComentando) poner(false);

    // 1) estilos: lo que el navegador tiene aplicado, en orden de cascada, en un solo <style>
    var hojas = Array.prototype.slice.call(document.styleSheets).concat(document.adoptedStyleSheets || []);
    var css = '';
    for (var i = 0; i < hojas.length; i++) if (!hojas[i].disabled) css += await cssDeHoja(hojas[i], usadas, rec);

    // 2) clon del DOM vivo (conserva lo que dejó el JavaScript: clases, textos, valores)
    var vivo = document.documentElement, clon = vivo.cloneNode(true);
    var vivos = vivo.querySelectorAll('*'), clones = clon.querySelectorAll('*');
    var pendientes = [];
    for (var j = 0; j < vivos.length; j++) (function (a, b) {
      var tag = a.tagName;
      if (tag === 'IMG' && (a.currentSrc || a.src)) {
        var src = a.currentSrc || a.src;
        b.removeAttribute('srcset'); b.removeAttribute('sizes'); b.removeAttribute('loading');
        if (/^(data:|blob:)/.test(src)) { if (src.indexOf('blob:') === 0) b.removeAttribute('src'); }
        else pendientes.push(rec.pedir(src).then(function (n) { b.setAttribute('src', n); }));
      } else if (tag === 'SOURCE') { b.removeAttribute('srcset'); }
      else if (tag === 'VIDEO' || tag === 'AUDIO') { b.removeAttribute('src'); }
      else if (tag === 'CANVAS') { try { b.setAttribute('data-cb-canvas', a.toDataURL()); } catch (e) {} }
      else if (tag === 'IFRAME') {                         // contenido de otro origen: no se copia
        b.setAttribute('data-cb-iframe-src', a.src); b.removeAttribute('src');
        b.setAttribute('srcdoc', '<body style="margin:0;display:grid;place-items:center;height:100vh;font:13px system-ui;color:#666;background:#e9e9e9">contenido incrustado no copiado</body>');
      } else if (tag === 'INPUT') {
        if (a.type === 'checkbox' || a.type === 'radio') { if (a.checked) b.setAttribute('checked', ''); else b.removeAttribute('checked'); }
        else if (a.type === 'password' || a.type === 'file') { b.removeAttribute('value'); }        // nunca se copian
        else b.setAttribute('value', a.value);
      } else if (tag === 'TEXTAREA') { b.textContent = a.value; }
      else if (tag === 'OPTION') { if (a.selected) b.setAttribute('selected', ''); else b.removeAttribute('selected'); }
      else if (tag === 'LINK' && /icon/i.test(a.rel) && a.href) { pendientes.push(rec.pedir(a.href).then(function (n) { b.setAttribute('href', n); })); }
      var estilo = a.getAttribute('style');
      if (estilo && /url\(/.test(estilo)) pendientes.push(recursosEnCss(estilo, location.href, rec).then(function (s) { b.setAttribute('style', s); }));
      if (a.scrollTop || a.scrollLeft) b.setAttribute('data-cb-scroll', a.scrollLeft + ',' + a.scrollTop);
      // la copia no ejecuta nada de la app: fuera los manejadores y los enlaces javascript:
      Array.prototype.slice.call(b.attributes).forEach(function (at) {
        if (/^on/i.test(at.name)) b.removeAttribute(at.name);
        else if ((at.name === 'href' || at.name === 'src') && /^\s*javascript:/i.test(at.value)) b.setAttribute(at.name, '#');
      });
    })(vivos[j], clones[j]);
    await Promise.all(pendientes);

    // 3) limpieza: scripts, hojas originales, herramientas de desarrollo y nuestra propia interfaz
    clon.querySelectorAll('script').forEach(function (s) { s.remove(); });
    clon.querySelectorAll('style, link[rel~="stylesheet"], link[rel="modulepreload"], link[rel="preload"], astro-dev-toolbar, vite-error-overlay, [data-cb-ui], noscript').forEach(function (n) { n.remove(); });
    clon.querySelectorAll('canvas[data-cb-canvas]').forEach(function (c) {
      var im = document.createElement('img'); im.src = c.getAttribute('data-cb-canvas'); im.className = c.className;
      im.style.cssText = c.style.cssText; im.width = c.width; im.height = c.height; c.replaceWith(im);
    });
    var cabeza = clon.querySelector('head');
    if (!cabeza) { cabeza = document.createElement('head'); clon.insertBefore(cabeza, clon.firstChild); }
    var estilos = document.createElement('style');
    estilos.setAttribute('data-cb-estilos', ''); estilos.textContent = css; cabeza.appendChild(estilos);
    // único script de la copia: devuelve cada desplazamiento a su posición
    var sc = document.createElement('script');
    sc.textContent = 'addEventListener("load",function(){scrollTo(' + Math.round(window.scrollX) + ',' + Math.round(window.scrollY) +
      ');document.querySelectorAll("[data-cb-scroll]").forEach(function(e){var p=e.getAttribute("data-cb-scroll").split(",");e.scrollLeft=+p[0];e.scrollTop=+p[1]})})';
    (clon.querySelector('body') || clon).appendChild(sc);

    if (estabaComentando) poner(true);
    var html = '<!doctype html>\n' + clon.outerHTML;
    return { html: html, recursos: rec.lista, fallidos: rec.fallidos, ms: Math.round(performance.now() - t0) };
  }

  cb.mensajes['cb:copiar'] = function (m) {
    var id = m.comentario;
    armarCopia().then(function (datos) {
      var bytes = datos.html.length; datos.recursos.forEach(function (r) { bytes += r.base64.length * 0.75; });
      cb.enviar({ type: 'cb:copia-lista', comentario: id, ok: true, bytes: Math.round(bytes), error: null,
                  datos: { html: datos.html, recursos: datos.recursos }, fallidos: datos.fallidos });
    }, function (err) {
      cb.enviar({ type: 'cb:copia-lista', comentario: id, ok: false, bytes: 0, error: String(err && err.message || err) });
    });
  };
})();
