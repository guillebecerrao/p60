/* Creative Board: pieza «Comentarios» del lienzo. JavaScript sin compilación y sin dependencias.

   Se monta sobre `window.CB` (lienzo.js): `S` (estado y fichas), `alEstado`, `alMensaje`, `alCabecera`, `h`, `$`, `irA`.

   Qué hace:
   - Modo comentar: el builder señala un elemento (clic), una región (arrastre), una pantalla (botón de su cabecera),
     una conexión (clic en su etiqueta) o el lienzo (botón de la barra). Elige el camino `ahora` o `ronda`.
   - Guarda por `/api/comentarios`; si hay pantalla, le pide su copia (`cb:copiar`) y la guarda antes de enviar.
   - Dibuja pines sobre cada pantalla. La posición sale de la caja de la PÁGINA menos el desplazamiento que la
     pantalla informa (`cb:scroll`), así el pin cae en su lugar aunque el elemento esté bajo el pliegue.
   - Al cargar una pantalla pide reubicar sus anclas (`cb:ubicar`) y guarda la vigencia que vuelve.
   - Bandeja con todos los comentarios (no depende de que las pantallas carguen), zona «Retiradas» y la revisión
     previa al envío de una ronda.
   Nunca escribe archivos: todo pasa por el servidor del visor (contrato.md §1). */
(function () {
  'use strict';
  var CB = window.CB;
  if (!CB) return;
  var S = CB.S, h = CB.h, $ = CB.$;
  var ABIERTOS = ['borrador', 'enviado', 'en-trabajo', 'reabierto'];
  var NOMBRE_ESTADO = { borrador: 'borrador', enviado: 'enviado', 'en-trabajo': 'en trabajo', resuelto: 'resuelto',
                        'ya-no-aplica': 'ya no aplica', reabierto: 'reabierto', verificado: 'verificado' };
  var NOMBRE_ANCLA = { elemento: 'elemento', region: 'región', pantalla: 'pantalla', conexion: 'conexión', lienzo: 'lienzo' };
  var ESPERA_COPIA = 30000;

  var C = {
    modo: false,            // modo comentar activo
    pendiente: null,        // comentario en redacción: { ancla, ficha, vista, url }
    vista: null,            // 'bandeja' | 'detalle' | null (lo que muestra el panel)
    pestana: 'comentarios', // 'comentarios' | 'retiradas'
    filtro: 'abiertos',
    abierto: null,          // id del comentario que muestra el panel de detalle
    retiradas: [],          // respuesta de /api/retiradas
    firmaRetiradas: '',
    barridoPedido: {},      // ids ya enviados a /api/vigencia/retiradas
    posteando: {},          // vigencias en vuelo
    esperasCopia: {},       // id de comentario → función que recibe cb:copia-lista
    respuestas: {},         // id de comentario → lo que se está escribiendo en su caja de respuesta (sobrevive al repintado)
  };

  // ---------------------------------------------------------------------------------------------------------
  // Utilidades
  // ---------------------------------------------------------------------------------------------------------
  function comentarios() { return (S.estado && S.estado.comentarios) || []; }
  function porId(id) { return comentarios().filter(function (c) { return c.id === id; })[0] || null; }
  function ultimoRol(c) { var u = c.historial[c.historial.length - 1]; return u ? u.rol : null; }
  function esperaAlBuilder(c) { return c.estado === 'resuelto' || (c.estado === 'ya-no-aplica' && ultimoRol(c) !== 'builder'); }
  function esAbierto(c) { return ABIERTOS.indexOf(c.estado) >= 0; }
  function esCerrado(c) { return c.estado === 'verificado' || (c.estado === 'ya-no-aplica' && ultimoRol(c) === 'builder'); }
  // Número corto del tablero (BL-035): derivado al vuelo de la lista; el id CB-… queda en el tooltip.
  var numeros = { firma: '', mapa: {} };
  function numero(c) {
    var l = comentarios(), firma = l.map(function (x) { return x.id + x.creado; }).join('|');
    if (numeros.firma !== firma) numeros = { firma: firma, mapa: CBNumeracion.numerar(l) };
    return '#' + (numeros.mapa[c.id] || '?');
  }
  CB.numeroDe = numero;
  function recorta(t, n) { t = String(t || '').replace(/\s+/g, ' ').trim(); return t.length > n ? t.slice(0, n - 1) + '…' : t; }

  function describirAncla(a) {
    if (a.tipo === 'elemento') return 'elemento «' + recorta(a.texto || a.etiqueta, 40) + '» · ' + a.pantalla + '@' + a.tamano;
    if (a.tipo === 'region') return 'región · ' + a.pantalla + '@' + a.tamano;
    if (a.tipo === 'pantalla') return 'pantalla ' + a.pantalla + '@' + a.tamano;
    if (a.tipo === 'conexion') return 'conexión ' + a.pantalla + '#' + a.conexion;
    return a.flujo ? 'flujo ' + a.flujo : 'el lienzo';
  }
  function caminoPorDefecto(tipo) { return tipo === 'elemento' || tipo === 'region' ? 'ahora' : 'ronda'; }

  function api(ruta, cuerpo) {
    return fetch(ruta, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo || {}) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, status: r.status, datos: d }; }, function () { return { ok: r.ok, status: r.status, datos: {} }; }); })
      .catch(function (e) { return { ok: false, status: 0, datos: { error: String(e) } }; });
  }

  var toastTimer = null;
  function aviso(texto, tipo) {
    var t = $('cb-toast');
    t.textContent = texto; t.className = tipo || ''; t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.hidden = true; }, 4500);
  }

  // Teclas dentro de los paneles no deben llegar a los atajos del lienzo («+», «-», «0»).
  function aislarTeclas(el) { el.addEventListener('keydown', function (e) { e.stopPropagation(); }); return el; }

  // Tarjeta donde vive un comentario: la de su carril (la de la rama, no la «integrada») mientras esa tarjeta exista;
  // si el carril ya no la muestra (rama integrada o worktree retirado), la de la base. null si no hay ninguna.
  // Clave de la tarjeta del carril donde se comentó: `[<origen>/]<carril>:<pantalla>@<tamano>` (carriles.js).
  function claveCarril(c) {
    var a = c.ancla, carril = c.contexto && c.contexto.carril;
    return carril ? (c.origen && c.origen !== 'app' ? c.origen + '/' : '') + carril + ':' + a.pantalla + '@' + a.tamano : null;
  }
  function claveDeComentario(c) {
    var a = c.ancla, carril = c.contexto && c.contexto.carril;
    if (!a || !a.pantalla || !a.tamano) return null;
    var kc = claveCarril(c);
    if (carril && S.tarjetas.has(kc)) return kc;
    var k = a.pantalla + '@' + a.tamano;
    return S.tarjetas.has(k) ? k : null;
  }
  // BL-034: un comentario que la rama atendió (contrato §8.2: `carriles[].comentarios`) también se dibuja sobre la pantalla
  // equivalente de la tarjeta de ese carril. Es el mismo comentario, solo dibujado en dos lugares; no se duplica nada.
  function atendidoEn(c, ficha) {
    var k = ficha.carril;
    if (!k || k.rol === 'integrada' || !c.ancla || c.ancla.pantalla !== ficha.p.id || c.ancla.tamano !== ficha.t || esDeFicha(c, ficha)) return false;
    return enCarril(c, k);
  }
  // ¿El comentario es de ese carril? (regla de BL-030, calculada por el servidor en carriles[].comentarios)
  function enCarril(c, k) {
    var lista = (S.estado && S.estado.carriles && S.estado.carriles.carriles) || [];
    return lista.some(function (x) { return x.id === k.id && (x.origen || 'app') === (k.origen || 'app') && (x.comentarios || []).indexOf(c.id) >= 0; });
  }
  function esDeFicha(c, ficha) { return c.ancla.pantalla === ficha.p.id && c.ancla.tamano === ficha.t && claveDeComentario(c) === ficha.key; }

  function fichaDe(pantalla, tamano) { return S.tarjetas.get(pantalla + '@' + tamano) || null; }
  function enviarAFicha(ficha, msg) {
    if (!ficha || !ficha.iframe || !ficha.iframe.contentWindow) return false;
    ficha.iframe.contentWindow.postMessage(msg, ficha.origen);
    return true;
  }

  // ---------------------------------------------------------------------------------------------------------
  // Estructura: barra, panel, compositor, revisión de ronda, aviso
  // ---------------------------------------------------------------------------------------------------------
  var barra = $('barra'), antesDe = $('btn-errores');
  var btnBandeja = h('button', { id: 'cb-bandeja', clase: 'chip cb-btn', texto: 'Bandeja' });
  barra.insertBefore(btnBandeja, antesDe);
  // «Enviar ronda» va en la barra de herramientas, junto a los modos de comentar: aparece cuando hay borradores.
  var btnRonda = h('button', { id: 'cb-ronda', clase: 'cb-ronda', texto: 'Enviar ronda', hidden: '', title: 'Revisa y envía juntos los comentarios guardados en la ronda' });
  $('herramientas-extra').appendChild(btnRonda);

  var ayuda = h('div', { id: 'cb-ayuda', hidden: '' }, h('span', { texto: 'Comentar: clic en un elemento · arrastra para una región · clic en la etiqueta de una conexión · Esc para salir' }));
  var panel = aislarTeclas(h('aside', { id: 'cb-panel', hidden: '' }));
  var compositor = aislarTeclas(h('div', { id: 'cb-compositor', hidden: '' }));
  var modalRonda = aislarTeclas(h('div', { id: 'cb-modal', hidden: '' }));
  var toast = h('div', { id: 'cb-toast', hidden: '', role: 'status' });
  [ayuda, panel, compositor, modalRonda, toast].forEach(function (e) { document.body.appendChild(e); });

  // ---------------------------------------------------------------------------------------------------------
  // Modo comentar
  // ---------------------------------------------------------------------------------------------------------
  // Comentar es un modo de la barra de herramientas (tecla C); «sobre el lienzo» es una acción de la misma barra (tecla L),
  // que se muestra activa mientras su comentario se escribe. El modo lo lleva `CB.herramienta`: aquí se aplica su efecto.
  function aplicarModo(si) {
    C.modo = !!si;
    $('mundo').classList.toggle('comentando', C.modo);
    ayuda.hidden = !C.modo;
    S.tarjetas.forEach(function (f) { enviarAFicha(f, { type: 'cb:modo', comentar: C.modo }); });
  }
  function setModo(si) {
    if (si) CB.herramienta('comentar');
    else if (C.modo) CB.herramienta('seleccionar');
  }
  CB.alHerramienta.push(function (nombre) {
    var si = nombre === 'comentar';
    if (si === C.modo) return;
    if (si) cerrarCompositor();
    aplicarModo(si);
  });
  CB.registrarHerramienta({ id: 'comentar', nombre: 'Comentar', tecla: 'c', orden: 30, grupo: 'comentar', clase: 'comenta',
    ayuda: 'Clic en un elemento, arrastra una región o toca una conexión',
    icono: '<path d="M3.8 4.2h12.4v8.6H9.6L6.2 15.9v-3.1H3.8z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>' });
  CB.registrarHerramienta({ id: 'sobre-lienzo', nombre: 'Comentar el lienzo', tecla: 'l', orden: 40, grupo: 'comentar', clase: 'comenta',
    ayuda: 'Un comentario sobre un flujo o el producto entero',
    icono: '<rect x="3.2" y="3.2" width="13.6" height="13.6" rx="2.2" fill="none" stroke="currentColor" stroke-width="1.5" stroke-dasharray="2.6 2.2"/><path d="M10 7v6M7 10h6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>',
    activa: function () { return !!(C.pendiente && C.pendiente.ancla.tipo === 'lienzo'); },
    accion: function () {
      if (C.pendiente && C.pendiente.ancla.tipo === 'lienzo') return cerrarCompositor();
      setModo(false);
      var flujos = (S.estado && S.estado.mapa && S.estado.mapa.flujos) || [];
      abrirCompositor({ ancla: { tipo: 'lienzo' }, flujos: flujos });
    } });
  btnBandeja.onclick = function () { C.pantallaFiltro = null; C.vista = C.vista === 'bandeja' ? null : 'bandeja'; pintarPanel(); };
  btnRonda.onclick = abrirRevisionRonda;
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    if (!modalRonda.hidden) cerrarRevision();
    else if (!compositor.hidden) cerrarCompositor();
    else if (C.modo) setModo(false);
    else if (C.vista) { C.vista = null; pintarPanel(); }
  });

  // Una conexión se comenta con un clic en su etiqueta o en su línea. En fase de captura, antes de que el lienzo
  // empiece a arrastrar.
  $('escenario').addEventListener('pointerdown', function (e) {
    if (!C.modo) return;
    var el = e.target.closest ? e.target.closest('.etiqueta-conexion, #capa-lineas path') : null;
    if (!el) return;
    var titulo = el.tagName.toLowerCase() === 'path' ? (el.querySelector('title') || {}).textContent : el.getAttribute('title');
    var m = /^([a-z0-9-]+)#([a-z0-9-]+) →/.exec(titulo || '');
    if (!m) return;
    e.stopPropagation(); e.preventDefault();
    setModo(false);
    abrirCompositor({ ancla: { tipo: 'conexion', pantalla: m[1], conexion: m[2] } });
  }, true);

  // «Comentar la pantalla» en la cabecera de cada tarjeta, y el contador de sus comentarios.
  CB.alCabecera.push(function (ficha, cab) {
    // Un comentario hecho en un carril tiene su pin solo en la tarjeta de esa rama. En la tarjeta de la base de la misma
    // pantalla (y en su «integrada») va un indicador aparte, sin ubicar el ancla: el elemento puede no existir ahí.
    if (!ficha.carril || ficha.carril.rol === 'integrada') {
      var porRama = {};
      comentarios().forEach(function (c) {
        if (!c.contexto || !c.contexto.carril || c.ancla.pantalla !== ficha.p.id || c.ancla.tamano !== ficha.t || esCerrado(c)) return;
        if (!S.tarjetas.has(claveCarril(c))) return;           // sin tarjeta de rama, el comentario se cuenta aquí, como siempre
        var k = (c.origen && c.origen !== 'app' ? c.origen + '/' : '') + c.contexto.carril;
        (porRama[k] = porRama[k] || { id: c.contexto.carril, origen: c.origen, n: 0 }).n++;
      });
      Object.keys(porRama).forEach(function (k) {
        var r = porRama[k];
        cab.appendChild(h('button', { clase: 'cb-en-rama', texto: r.n + (r.n === 1 ? ' comentario' : ' comentarios') + ' en ' + r.id,
          title: 'Comentarios hechos en la rama ' + r.id + ': el elemento puede no existir en esta versión. Se abren en la bandeja; desde ahí vas a la tarjeta de la rama.',
          onclick: function () { C.pantallaFiltro = null; C.carrilFiltro = { id: r.id, origen: r.origen }; C.vista = 'bandeja'; C.pestana = 'comentarios'; pintarPanel(); } }));
      });
    }
    var n = comentarios().filter(function (c) { return delaFicha(c, ficha); }).length;
    // Con comentarios, el botón los muestra (bandeja filtrada por esta pantalla); comentar la pantalla es una acción aparte dentro
    // del panel. Sin comentarios, sigue comentando la pantalla, con el texto que lo dice.
    cab.appendChild(h('button', { texto: '💬' + (n ? ' ' + n : ''),
      title: n ? 'Ver los ' + n + (n === 1 ? ' comentario' : ' comentarios') + ' de esta pantalla' : 'Comentar pantalla',
      'aria-label': n ? 'Ver ' + n + ' comentarios de esta pantalla' : 'Comentar pantalla',
      onclick: function () {
        setModo(false);
        if (n) { C.pantallaFiltro = ficha.key; C.carrilFiltro = null; C.vista = 'bandeja'; C.pestana = 'comentarios'; pintarPanel(); }
        else comentarPantalla(ficha);
      } }));
  });

  // ---------------------------------------------------------------------------------------------------------
  // Mensajes de las pantallas
  // ---------------------------------------------------------------------------------------------------------
  var listaBase = CB.alMensaje['cb:lista'], preparadaBase = CB.alMensaje['cb:preparada'];
  CB.alMensaje['cb:lista'] = function (ficha, m) {
    listaBase(ficha, m);
    ficha.cbUrl = m.url || null;
    ficha.cbRes = {}; ficha.cbSolicitada = '';
    ficha.cbListo = !(ficha.p.estado.pasos || []).length;       // con pasos, espera a `cb:preparada`
    if (C.modo) enviarAFicha(ficha, { type: 'cb:modo', comentar: true });
    if (ficha.cbListo) programarUbicar(ficha);
    pintarPines();
  };
  CB.alMensaje['cb:preparada'] = function (ficha, m) {
    preparadaBase(ficha, m);
    ficha.cbListo = true;
    programarUbicar(ficha);
  };
  CB.alMensaje['cb:scroll'] = function (ficha, m) {
    ficha.cbScroll = { x: m.x || 0, y: m.y || 0 };
    ficha.cbVista = { ancho: m.ancho, alto: m.alto, scroll_x: m.x || 0, scroll_y: m.y || 0 };
    ficha.cbAltoPagina = m.alto_pagina || null;
    pintarPinesDe(ficha);
  };
  CB.alMensaje['cb:cancelar'] = function () { setModo(false); };
  CB.alMensaje['cb:elegido'] = function (ficha, m) {
    if (!C.modo) return;
    var base = { pantalla: ficha.p.id, tamano: ficha.t }, ancla;
    if (m.ancla) ancla = Object.assign({ tipo: 'elemento' }, base, m.ancla);
    else if (m.caja) ancla = Object.assign({ tipo: 'region' }, base, { caja: m.caja }, m.cerca ? { cerca: m.cerca } : {});
    else return;
    setModo(false);
    abrirCompositor({ ancla: ancla, ficha: ficha, vista: m.vista, url: m.url });
  };
  CB.alMensaje['cb:ubicado'] = function (ficha, m) {
    (m.resultados || []).forEach(function (r) {
      ficha.cbRes[r.id] = r;
      var c = porId(r.id);
      if (!(c && atendidoEn(c, ficha))) guardarVigencia(r);       // lo que se ve en la rama no cambia la vigencia del comentario
    });
    pintarPinesDe(ficha);
  };
  CB.alMensaje['cb:copia-lista'] = function (ficha, m) {
    var f = C.esperasCopia[m.comentario];
    if (f) f(m);
  };

  // ---------------------------------------------------------------------------------------------------------
  // Vigencia: reubicar anclas al cargar una pantalla y guardar la marca (contrato.md §5.5)
  // ---------------------------------------------------------------------------------------------------------
  function anclasDe(ficha) {
    return comentarios().filter(function (c) {
      var a = c.ancla;
      return (esAbierto(c) || esperaAlBuilder(c)) && (esDeFicha(c, ficha) || atendidoEn(c, ficha)) &&
             (a.tipo === 'elemento' || (a.tipo === 'region' && a.cerca));
    });
  }
  function programarUbicar(ficha) {
    clearTimeout(ficha.cbTimerUbicar);
    ficha.cbTimerUbicar = setTimeout(function () {
      if (!ficha.cbListo || ficha.estadoCarga !== 'lista') return;
      var lista = anclasDe(ficha);
      var firma = lista.map(function (c) { return c.id; }).join(',');
      if (!lista.length || firma === ficha.cbSolicitada) return;       // sin anclas, o ya se pidió exactamente esto
      ficha.cbSolicitada = firma;
      enviarAFicha(ficha, { type: 'cb:ubicar', anclas: lista.map(function (c) {
        var a = c.ancla.tipo === 'region' ? c.ancla.cerca : c.ancla;
        return { id: c.id, selector: a.selector, etiqueta: a.etiqueta, texto: a.texto, huella_texto: a.huella_texto, huella_html: a.huella_html };
      }) });
    }, 450);                                                            // deja hidratar la app antes de comparar
  }

  function guardarVigencia(r) {
    var c = porId(r.id);
    if (!c || !(esAbierto(c) || esperaAlBuilder(c)) || C.posteando[c.id]) return;
    var a = c.ancla, v = c.vigencia || {};
    var cuerpo = { marca: r.marca, detalle: r.detalle || undefined };
    if (a.tipo === 'elemento' && r.marca === 'vigente' && r.selector) {
      var mueve = r.selector !== a.selector || JSON.stringify(r.caja) !== JSON.stringify(a.caja);
      if (mueve) { cuerpo.selector = r.selector; cuerpo.caja = r.caja; }
    }
    var igual = v.marca === r.marca && JSON.stringify(v.detalle || null) === JSON.stringify(r.detalle || null) && !cuerpo.selector;
    if (igual) return;
    C.posteando[c.id] = true;
    api('/api/comentarios/' + c.id + '/vigencia', cuerpo).then(function () { delete C.posteando[c.id]; });
  }

  // Pantallas retiradas o conexiones que ya no están: sus comentarios quedan `ancla-perdida` (sin navegador de por medio).
  function barrerRetiradas(estado) {
    var porPantalla = {};
    estado.pantallas.forEach(function (p) { porPantalla[p.id] = p; });
    var hay = comentarios().some(function (c) {
      var a = c.ancla;
      if (a.tipo === 'lienzo' || !(esAbierto(c) || esperaAlBuilder(c)) || c.vigencia.marca === 'ancla-perdida' || C.barridoPedido[c.id]) return false;
      var p = porPantalla[a.pantalla], kid = c.contexto && c.contexto.carril;
      if (!p && kid) {                                  // una pantalla que solo existe en la rama de su carril
        var k = ((estado.carriles && estado.carriles.carriles) || []).filter(function (x) { return x.id === kid && (!c.origen || !x.origen || x.origen === c.origen); })[0];
        p = k && (k.pantallas_detalle || []).filter(function (x) { return x.id === a.pantalla; })[0];
      }
      return !p || !!p.retirada || (a.tipo === 'conexion' && !p.conexiones.some(function (x) { return x.id === a.conexion; }));
    });
    if (!hay) return;
    comentarios().forEach(function (c) { C.barridoPedido[c.id] = true; });
    api('/api/vigencia/retiradas', {});
  }

  // ---------------------------------------------------------------------------------------------------------
  // Pines
  // ---------------------------------------------------------------------------------------------------------
  function capaPines(ficha) {
    if (!ficha.cbPines) {
      ficha.cbPines = h('div', { clase: 'cb-pines' });
      ficha.marco.appendChild(ficha.cbPines);
    }
    return ficha.cbPines;
  }
  function claseDe(c, marca) {
    if (marca === 'ancla-perdida') return 'perdida';
    if (c.estado === 'resuelto' || (c.estado === 'ya-no-aplica' && esperaAlBuilder(c))) return 'resuelto';
    if (c.estado === 'borrador') return 'borrador';
    return marca === 'cambio' ? 'cambio' : 'vivo';
  }

  function pintarPinesDe(ficha) {
    var capa = capaPines(ficha);
    capa.textContent = '';
    if (ficha.estadoCarga !== 'lista' || !ficha.iframe) return;
    var sc = ficha.cbScroll || { x: 0, y: 0 }, w = ficha.w, alto = ficha.h;
    var arriba = 0, abajo = 0, perdidos = 0;
    comentarios().forEach(function (c) {
      var a = c.ancla;
      var atendido = atendidoEn(c, ficha);
      if (!(esDeFicha(c, ficha) && !esCerrado(c)) && !atendido) return;
      if (a.tipo !== 'elemento' && a.tipo !== 'region') return;
      var res = ficha.cbRes && ficha.cbRes[c.id];
      var marca = res ? res.marca : c.vigencia.marca;
      var aprox = false;
      if (atendido) {                                    // en la rama el elemento puede no estar: se queda en la posición guardada, marcada como aproximada
        aprox = !res || res.marca === 'ancla-perdida' || !res.caja || a.tipo !== 'elemento';
        if (res && res.marca === 'ancla-perdida') res = null;
        marca = (res && res.marca) || 'vigente';
      }
      var extra = atendido ? ' atendido' + (aprox ? ' aprox' : '') : '';
      var pin = h('button', { clase: 'cb-pin ' + claseDe(c, marca) + extra + (C.destacado === c.id ? ' destacado' : '') + (C.abierto === c.id && C.vista === 'detalle' ? ' sel' : ''), texto: numero(c),
        title: (atendido ? 'Atendido en esta rama' + (aprox ? ' (posición aproximada: el elemento no se encontró aquí)' : '') + ' · ' : '') +
               numero(c) + ' · ' + c.id + ' · ' + NOMBRE_ESTADO[c.estado] + ' — ' + recorta(c.texto, 90),
        onclick: function (e) { e.stopPropagation(); if (atendido && CB.abrirComentario) CB.abrirComentario(c); else abrirDetalle(c.id); } });
      if (marca === 'ancla-perdida' && !atendido) {                  // sube al nivel de la pantalla: pila en la esquina
        pin.style.left = (w - 18 - perdidos * 28) + 'px'; pin.style.top = '18px';
        perdidos++; capa.appendChild(pin); return;
      }
      var caja = (res && res.caja && a.tipo === 'elemento') ? res.caja : a.caja;
      var fijo = !!(res && res.fijo);                    // barras fijas: no se desplazan con la página
      var x = caja.x - (fijo ? 0 : sc.x), y = caja.y - (fijo ? 0 : sc.y);
      if (y + caja.alto < 0) { arriba++; return; }
      if (y > alto) { abajo++; return; }
      if (x + caja.ancho < 0 || x > w) return;
      var rect = h('div', { clase: 'cb-caja ' + claseDe(c, marca) + extra });
      rect.style.cssText = 'left:' + x + 'px;top:' + y + 'px;width:' + caja.ancho + 'px;height:' + caja.alto + 'px';
      capa.appendChild(rect);
      pin.style.left = Math.max(0, x) + 'px'; pin.style.top = Math.max(0, y) + 'px';
      capa.appendChild(pin);
    });
    var p = C.pendiente;
    if (p && p.ficha === ficha && (p.ancla.tipo === 'elemento' || p.ancla.tipo === 'region')) {
      var cj = p.ancla.caja, bx = h('div', { clase: 'cb-caja borrador nuevo' });
      bx.style.cssText = 'left:' + (cj.x - sc.x) + 'px;top:' + (cj.y - sc.y) + 'px;width:' + cj.ancho + 'px;height:' + cj.alto + 'px';
      capa.appendChild(bx);
    }
    if (abajo) capa.appendChild(h('div', { clase: 'cb-borde abajo', texto: '↓ ' + abajo + (abajo === 1 ? ' comentario más abajo' : ' comentarios más abajo') }));
    if (arriba) capa.appendChild(h('div', { clase: 'cb-borde arriba', texto: '↑ ' + arriba + (arriba === 1 ? ' comentario más arriba' : ' comentarios más arriba') }));
  }
  function pintarPines() { S.tarjetas.forEach(pintarPinesDe); }

  // ---------------------------------------------------------------------------------------------------------
  // Compositor: escribir un comentario nuevo
  // ---------------------------------------------------------------------------------------------------------
  function cerrarCompositor() {
    compositor.hidden = true; compositor.textContent = '';
    C.pendiente = null; pintarPines();
    CB.pintarHerramientas();
  }

  function abrirCompositor(p) {
    C.pendiente = p;
    var tipo = p.ancla.tipo, camino = caminoPorDefecto(tipo);
    compositor.textContent = '';
    compositor.hidden = false;
    var texto = h('textarea', { id: 'cb-texto', rows: '4', placeholder: 'Escribe lo que quieres cambiar o decir…' });
    var bAhora = h('button', { clase: 'cb-camino', texto: '⚡ Ahora', title: 'Sale al guardar' });
    var bRonda = h('button', { clase: 'cb-camino', texto: '🗂 En la ronda', title: 'Sale junta con las demás al pulsar «Enviar ronda»' });
    var nota = h('small', { clase: 'cb-nota' });
    var guardar = h('button', { clase: 'cb-primario', texto: 'Guardar' });
    var flujo = null;
    function pintarCamino() {
      bAhora.classList.toggle('on', camino === 'ahora'); bRonda.classList.toggle('on', camino === 'ronda');
      nota.textContent = camino === 'ahora' ? 'Sale al guardarse hacia el orquestador.' : 'Queda como borrador hasta «Enviar ronda».';
    }
    bAhora.onclick = function () { camino = 'ahora'; pintarCamino(); };
    bRonda.onclick = function () { camino = 'ronda'; pintarCamino(); };
    if (p.flujos && p.flujos.length) {
      flujo = h('select', { id: 'cb-flujo' }, h('option', { value: '', texto: 'todo el producto' }));
      p.flujos.forEach(function (f) { flujo.appendChild(h('option', { value: f.id, texto: 'flujo ' + f.nombre })); });
    }
    function enviar() {
      var cuerpoTexto = texto.value.trim();
      if (!cuerpoTexto) { texto.focus(); return; }
      guardar.disabled = true; guardar.textContent = 'Guardando…';
      var ancla = Object.assign({}, p.ancla);
      if (flujo && flujo.value) ancla.flujo = flujo.value;
      guardarComentario({ texto: cuerpoTexto, camino: camino, ancla: ancla, ficha: p.ficha, vista: p.vista, url: p.url })
        .then(function (r) {
          if (r.ok) { cerrarCompositor(); } else { guardar.disabled = false; guardar.textContent = 'Guardar'; aviso(r.mensaje, 'error'); }
        });
    }
    guardar.onclick = enviar;
    texto.addEventListener('keydown', function (e) { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') enviar(); });
    compositor.appendChild(h('div', { clase: 'cb-cab' },
      h('b', { texto: 'Comentar ' + NOMBRE_ANCLA[tipo] }),
      h('span', { clase: 'cb-sub', texto: describirAncla(p.ancla) }),
      h('button', { clase: 'cb-x', texto: '×', title: 'Cancelar (Esc)', onclick: cerrarCompositor })));
    compositor.appendChild(texto);
    if (flujo) compositor.appendChild(h('div', { clase: 'cb-fila' }, h('span', { texto: 'Sobre: ' }), flujo));
    compositor.appendChild(h('div', { clase: 'cb-fila' }, h('span', { texto: 'Camino: ' }), bAhora, bRonda));
    compositor.appendChild(nota);
    compositor.appendChild(h('div', { clase: 'cb-fila fin' }, h('small', { texto: 'Ctrl/⌘ + Enter guarda' }), guardar));
    pintarCamino();
    pintarPines();
    CB.pintarHerramientas();
    texto.focus();
  }

  // Crea el comentario, guarda su copia (si corresponde) y, si era `ahora`, lo envía. Siempre devuelve {ok, mensaje}.
  function guardarComentario(p) {
    var tipo = p.ancla.tipo, ficha = p.ficha, conPantalla = tipo === 'elemento' || tipo === 'region' || tipo === 'pantalla';
    var vista = null, url = null;
    if (conPantalla) {
      vista = p.vista || (ficha && ficha.cbVista) || { ancho: ficha ? ficha.w : 0, alto: ficha ? ficha.h : 0, scroll_x: 0, scroll_y: 0 };
      url = p.url || (ficha && ficha.cbUrl) || null;
    }
    var intentaCopia = conPantalla && !!ficha && !!ficha.iframe;
    // Si se comentó sobre la pantalla de un carril, el comentario lleva su carril y su rama (contrato.md §5.1).
    var idCarril = ficha && ficha.carril && ficha.carril.rol !== 'integrada' ? ficha.carril.id : null;
    var delCarril = idCarril ? ((S.estado.carriles && S.estado.carriles.carriles) || []).filter(function (k) { return k.id === idCarril && (!ficha.carril.origen || k.origen === ficha.carril.origen); })[0] : null;
    var cuerpo = { texto: p.texto, camino: p.camino, ancla: p.ancla,
                   contexto: { url: url, vista: vista, con_copia: intentaCopia, carril: idCarril, rama: delCarril ? delCarril.rama : undefined } };
    return api('/api/comentarios', cuerpo).then(function (r) {
      if (!r.ok) return { ok: false, mensaje: (r.datos && r.datos.error) || 'no se pudo guardar' };
      var c = r.datos;
      var fin = function (motivo) {
        var envio = (c.camino === 'ahora' && c.estado === 'borrador') ? api('/api/comentarios/' + c.id + '/accion', { accion: 'adelantar' }) : Promise.resolve(null);
        return envio.then(function () {
          aviso(numero(c) + ' ' + (c.camino === 'ahora' ? 'enviado' : 'guardado en borrador') + (motivo ? ' · sin copia: ' + motivo : ''), motivo ? 'error' : '');
          CB.refrescar();
          return { ok: true };
        });
      };
      if (!conPantalla) return fin(null);
      if (!intentaCopia) return api('/api/comentarios/' + c.id + '/copia', { error: 'la pantalla no estaba cargada' }).then(function () { return fin('la pantalla no estaba cargada'); });
      return pedirCopia(ficha, c.id).then(function (resultado) { return fin(resultado.error); });
    });
  }

  // Pide la copia a la pantalla y la entrega al servidor. Devuelve {error|null}; nunca rechaza.
  function pedirCopia(ficha, id) {
    return new Promise(function (listo) {
      var vencio = setTimeout(function () { delete C.esperasCopia[id]; subirError('la pantalla no respondió a tiempo'); }, ESPERA_COPIA);
      function subirError(motivo) {
        api('/api/comentarios/' + id + '/copia', { error: motivo }).then(function () { listo({ error: motivo }); });
      }
      C.esperasCopia[id] = function (m) {
        clearTimeout(vencio); delete C.esperasCopia[id];
        if (!m.ok || !m.datos) return subirError(m.error || 'la copia falló');
        api('/api/comentarios/' + id + '/copia', m.datos).then(function (r) {
          if (r.ok) listo({ error: null });
          else subirError((r.datos && r.datos.error) || 'el servidor no guardó la copia');
        });
      };
      if (!enviarAFicha(ficha, { type: 'cb:copiar', comentario: id })) { clearTimeout(vencio); delete C.esperasCopia[id]; subirError('la pantalla no estaba disponible'); }
    });
  }

  // ---------------------------------------------------------------------------------------------------------
  // Panel: bandeja, retiradas y detalle
  // ---------------------------------------------------------------------------------------------------------
  function insigniaEstado(c) {
    return h('span', { clase: 'cb-estado e-' + c.estado + (esperaAlBuilder(c) ? ' espera' : ''), texto: NOMBRE_ESTADO[c.estado] + (esperaAlBuilder(c) ? ' · te toca' : '') });
  }
  function insigniaVigencia(c) {
    var m = c.vigencia && c.vigencia.marca;
    if (!m || m === 'vigente' || !(esAbierto(c) || esperaAlBuilder(c))) return null;
    var t = { cambio: 'la pantalla cambió', 'ancla-perdida': 'ancla perdida', 'por-revisar': 'sin revisar' }[m];
    return h('span', { clase: 'cb-vig v-' + m, texto: t });
  }

  // En la tarjeta de un carril se cuentan todos los comentarios de esa rama, también los ya verificados: es lo que se
  // revisa ahí. En el resto, solo los abiertos, como siempre.
  function delaFicha(c, ficha) {
    if (esDeFicha(c, ficha)) {
      var k = ficha.carril;
      return !esCerrado(c) || !!(k && k.rol !== 'integrada' && enCarril(c, k));
    }
    return atendidoEn(c, ficha);
  }
  function comentarPantalla(ficha) {
    setModo(false);
    abrirCompositor({ ancla: { tipo: 'pantalla', pantalla: ficha.p.id, tamano: ficha.t }, ficha: ficha });
  }
  function filtrar(lista) {
    var pf = C.pantallaFiltro && S.tarjetas.get(C.pantallaFiltro);
    if (pf) return lista.filter(function (c) { return delaFicha(c, pf); })
      .sort(function (a, b) { return a.creado < b.creado ? 1 : (a.creado > b.creado ? -1 : (a.id < b.id ? 1 : -1)); });
    return lista.filter(function (c) {
      var cf = C.carrilFiltro;
      if (cf && !(c.contexto && c.contexto.carril === cf.id && (!cf.origen || c.origen === cf.origen))) return false;
      if (C.filtro === 'abiertos') return esAbierto(c) || esperaAlBuilder(c);
      if (C.filtro === 'espera') return esperaAlBuilder(c);
      if (C.filtro === 'cerrados') return esCerrado(c);
      return true;
    }).sort(function (a, b) { return a.creado < b.creado ? 1 : (a.creado > b.creado ? -1 : (a.id < b.id ? 1 : -1)); });
  }

  function avisoCarril(texto) {
    var el = $('cb-aviso-carril');
    if (!el) { el = h('div', { id: 'cb-aviso-carril', clase: 'cb-aviso-vig', style: 'position:fixed;left:50%;bottom:72px;transform:translateX(-50%);z-index:50;max-width:420px' }); document.body.appendChild(el); }
    el.textContent = texto; el.hidden = false;
    clearTimeout(avisoCarril.t); avisoCarril.t = setTimeout(function () { el.hidden = true; }, 6000);
  }
  // BL-036: dos destinos posibles. «En la rama»: la pantalla del carril que atendió el comentario (regla de BL-030) si está en el
  // tablero. «Donde se comentó»: la tarjeta donde se hizo. Los dos terminan desplazando la pantalla hasta el elemento anclado.
  function claveRama(c) {
    var a = c.ancla;
    if (!a || !a.pantalla || !a.tamano) return null;
    var lista = (S.estado && S.estado.carriles && S.estado.carriles.carriles) || [], k = null;
    lista.forEach(function (x) {
      if (k || (c.origen && x.origen && x.origen !== c.origen) || (x.comentarios || []).indexOf(c.id) < 0) return;
      var clave = (x.origen && x.origen !== 'app' ? x.origen + '/' : '') + x.id + ':' + a.pantalla + '@' + a.tamano;
      if (S.tarjetas.has(clave)) k = clave;
    });
    return k;
  }
  function destinosDe(c) {
    var rama = claveRama(c), donde = claveDeComentario(c);
    if (!donde && c.ancla.pantalla && c.ancla.tamano && S.tarjetas.has(c.ancla.pantalla + '@' + c.ancla.tamano)) donde = c.ancla.pantalla + '@' + c.ancla.tamano;
    if (!rama || rama === donde) return { rama: null, donde: rama || donde, unico: true };
    return { rama: rama, donde: donde, unico: !donde };
  }
  function yDeDestino(c, ficha) {
    var res = ficha.cbRes && ficha.cbRes[c.id], a = c.ancla, v = c.contexto && c.contexto.vista;
    if (res && res.caja && res.marca !== 'ancla-perdida' && !res.fijo) return res.caja.y;
    if (v && typeof v.scroll_y === 'number' && v.scroll_y > 0) return v.scroll_y;
    if (a.caja && typeof a.caja.y === 'number') return a.caja.y;
    return null;
  }
  function desplazarHasta(c, clave, intento) {
    var f = S.tarjetas.get(clave);
    if (!f || (c.ancla.tipo !== 'elemento' && c.ancla.tipo !== 'region')) return;
    intento = intento || 0;
    var listo = f.estadoCarga === 'lista' && f.iframe && f.cbListo && (f.cbRes && f.cbRes[c.id] || intento > 6 || !anclasDe(f).some(function (x) { return x.id === c.id; }));
    if (!listo) { if (intento < 30) setTimeout(function () { desplazarHasta(c, clave, intento + 1); }, 300); return; }
    var y = yDeDestino(c, f);
    if (y !== null) enviarAFicha(f, { type: 'cb:desplazar', y: Math.max(0, Math.round(y - 80)) });
    C.destacado = c.id; pintarPinesDe(f);
    setTimeout(function () { if (C.destacado === c.id) { C.destacado = null; pintarPinesDe(f); } }, 2800);
  }
  function irAComentario(c, destino) {
    var a = c.ancla, d = destinosDe(c);
    var clave = destino === 'rama' ? d.rama : (destino === 'donde' ? d.donde : (d.rama || d.donde));
    if (clave) {
      CB.irA(clave);
      var f = S.tarjetas.get(clave), sv = f && f.carril && f.carril.rol !== 'integrada' ? f.carril.servidor : null;
      if (sv && sv.estado !== 'vivo') avisoCarril('El carril ' + f.carril.id + ' no está abierto: ábrelo en la cabecera de su banda para ver el comentario en su pantalla.');
      else desplazarHasta(c, clave);
    } else if (c.contexto && c.contexto.carril && a.pantalla) avisoCarril('El carril ' + c.contexto.carril + ' no está abierto y esa pantalla aún no está en la base.');
    else if (a.pantalla && a.tamano) CB.irA(a.pantalla + '@' + a.tamano);
    else if (a.tipo === 'conexion') {
      var p = S.estado.pantallas.filter(function (x) { return x.id === a.pantalla; })[0];
      if (p && !p.retirada) CB.irA(a.pantalla + '@' + p.tamanos[0]);
    }
  }

  // Con el hogar en contexto, a quién le llega cada comentario (contrato.md §5.8): su origen.
  function destinoDe(c) {
    if (!S.estado.hogar || S.estado.hogar.modo !== 'contexto') return '';
    var o = c.origen;
    if (o === undefined) { var p = S.estado.pantallas.filter(function (x) { return x.id === c.ancla.pantalla; })[0]; o = p ? CB.origenDe(p) : null; }
    var info = (S.estado.origenes || []).filter(function (x) { return x.id === o; })[0];
    return ' · → ' + (info ? info.nombre : (o || 'producto (contexto)'));
  }

  // Cuántos comentarios esperan en cada destino y si alguna sesión viva lo atiende.
  function resumenDestinos() {
    var ds = (S.estado.destinos || []);
    if (!ds.length) return null;
    var caja = h('div', { clase: 'cb-destinos' });
    ds.forEach(function (d) {
      var info = (S.estado.origenes || []).filter(function (x) { return x.id === d.origen; })[0];
      var quien = d.atendido_por.length ? 'atiende ' + d.atendido_por.join(', ') : (d.pendientes ? 'nadie lo atiende' : 'sin sesión');
      caja.appendChild(h('div', { clase: 'cb-destino' + (d.pendientes && !d.atendido_por.length ? ' sin-atender' : ''), texto: (info ? info.nombre : d.origen) + ' · ' + d.pendientes + ' esperan · ' + quien }));
    });
    return caja;
  }

  function filaComentario(c) {
    var fila = h('div', { clase: 'cb-fila-c' + (C.abierto === c.id && C.vista === 'detalle' ? ' sel' : ''), tabindex: '0',
      onclick: function () { abrirDetalle(c.id); irAComentario(c); } },
      h('div', { clase: 'cb-l1' }, h('b', { texto: numero(c), title: c.id }), insigniaEstado(c), h('span', { clase: 'cb-camino-ins', texto: c.camino }), insigniaVigencia(c)),
      h('div', { clase: 'cb-l2', texto: recorta(c.texto, 110) }),
      h('div', { clase: 'cb-l3', texto: describirAncla(c.ancla) + destinoDe(c) }));
    return fila;
  }

  function pintarBandeja() {
    var todos = comentarios();
    var cab = h('div', { clase: 'cb-cab' }, h('b', { texto: 'Comentarios' }), h('span', { clase: 'cb-sub', texto: todos.length + ' en total' }),
      h('button', { clase: 'cb-x', texto: '×', title: 'Cerrar (Esc)', onclick: function () { C.vista = null; pintarPanel(); } }));
    var tabs = h('div', { clase: 'cb-tabs' },
      h('button', { clase: C.pestana === 'comentarios' ? 'on' : '', texto: 'Bandeja', onclick: function () { C.pestana = 'comentarios'; pintarPanel(); } }),
      h('button', { clase: C.pestana === 'retiradas' ? 'on' : '', texto: 'Retiradas' + (C.retiradas.length ? ' · ' + C.retiradas.length : ''), onclick: function () { C.pestana = 'retiradas'; pintarPanel(); } }));
    panel.appendChild(cab); panel.appendChild(tabs);
    if (C.pestana === 'retiradas') return pintarRetiradas();
    var pf = C.pantallaFiltro && S.tarjetas.get(C.pantallaFiltro);
    if (C.pantallaFiltro && !pf) C.pantallaFiltro = null;
    if (pf) {
      panel.appendChild(h('div', { clase: 'cb-filtro-rama' }, h('span', { texto: 'Pantalla ' + pf.p.id + '@' + pf.t + (pf.carril && pf.carril.rol !== 'integrada' ? ' · rama ' + pf.carril.id : '') + ' · ' }),
        h('button', { texto: 'ver todos', onclick: function () { C.pantallaFiltro = null; pintarPanel(); } })));
      panel.appendChild(h('div', { clase: 'cb-filtro' }, h('button', { clase: 'on', texto: '+ Comentar esta pantalla', onclick: function () { comentarPantalla(pf); } })));
      var lp = filtrar(todos), cp = h('div', { clase: 'cb-lista' });
      lp.forEach(function (c) { cp.appendChild(filaComentario(c)); });
      if (!lp.length) cp.appendChild(h('p', { clase: 'cb-vacio', texto: 'Esta pantalla ya no tiene comentarios abiertos.' }));
      panel.appendChild(cp);
      return;
    }
    var sel = h('select', { onchange: function () { C.filtro = sel.value; pintarPanel(); } });
    [['abiertos', 'Abiertos y por verificar'], ['espera', 'Esperan tu revisión'], ['cerrados', 'Cerrados'], ['todos', 'Todos']].forEach(function (o) {
      sel.appendChild(h('option', { value: o[0], texto: o[1] }));
    });
    sel.value = C.filtro;
    panel.appendChild(h('div', { clase: 'cb-filtro' }, sel));
    if (C.carrilFiltro) panel.appendChild(h('div', { clase: 'cb-filtro-rama' }, h('span', { texto: 'Solo los de la rama ' + C.carrilFiltro.id + ' · ' }),
      h('button', { texto: 'ver todos', onclick: function () { C.carrilFiltro = null; pintarPanel(); } })));
    var rd = resumenDestinos();
    if (rd) panel.appendChild(rd);
    var lista = filtrar(todos), caja = h('div', { clase: 'cb-lista' });
    if (!lista.length) caja.appendChild(h('p', { clase: 'cb-vacio', texto: todos.length ? 'Nada con este filtro.' : 'Aún no hay comentarios. Pulsa «Comentar» y señala algo en una pantalla.' }));
    lista.forEach(function (c) { caja.appendChild(filaComentario(c)); });
    panel.appendChild(caja);
  }

  // Enlace a una copia del tablero: solo con la forma `copias/CB-….html`; cualquier otra cosa (un comentario editado a mano
  // o traído de otra rama) no se usa como enlace.
  var COPIA_RE = /^copias\/CB-(?:\d{4,}|[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4})\.html$/;
  function enlaceCopia(ruta) { return typeof ruta === 'string' && COPIA_RE.test(ruta) ? '/' + ruta : null; }

  function pintarRetiradas() {
    var caja = h('div', { clase: 'cb-lista' });
    if (!C.retiradas.length) caja.appendChild(h('p', { clase: 'cb-vacio', texto: 'No hay pantallas retiradas.' }));
    C.retiradas.forEach(function (r) {
      var bloque = h('div', { clase: 'cb-retirada' },
        h('div', { clase: 'cb-l1' }, h('b', { texto: r.nombre }), h('span', { clase: 'cb-sub', texto: r.id })),
        h('div', { clase: 'cb-l2', texto: (r.retirada.motivo || '') + (r.retirada.fecha ? ' · ' + r.retirada.fecha.slice(0, 10) : '') }));
      bloque.appendChild(enlaceCopia(r.copia) ? h('a', { href: enlaceCopia(r.copia), target: '_blank', rel: 'noopener', texto: 'Abrir su última copia ↗' })
                                 : h('span', { clase: 'cb-sub', texto: 'sin copia guardada' }));
      r.comentarios.forEach(function (id) { var c = porId(id); if (c) bloque.appendChild(filaComentario(c)); });
      caja.appendChild(bloque);
    });
    panel.appendChild(caja);
  }

  // `entrega`: 'sin-entregar' | 'entregada' | null. Solo con el comentario en trabajo: dice si la respuesta de la persona
  // ya le llegó al orquestador (contrato.md §5.6, `tomado.hilo_visto`).
  function filaHilo(r, entrega) {
    var l1 = h('div', { clase: 'cb-l1' }, h('b', { texto: r.por }), h('span', { clase: 'cb-sub', texto: (r.rol === 'builder' ? 'tú' : r.rol) + ' · ' + String(r.fecha).slice(11, 16) }));
    if (entrega) l1.appendChild(h('span', { clase: 'cb-entrega ' + entrega, texto: entrega === 'entregada' ? 'entregada al agente' : 'aún sin entregar',
      title: entrega === 'entregada' ? 'El orquestador ya la recibió' : 'El orquestador la recibe en cuanto vuelva a esperar envíos' }));
    return h('div', { clase: 'cb-hilo-i rol-' + r.rol }, l1, h('div', { texto: r.texto }));
  }

  function entregaDe(c, i) {
    var visto = c.estado === 'en-trabajo' && c.tomado ? c.tomado.hilo_visto : null;
    if (typeof visto !== 'number' || c.hilo[i].rol !== 'builder') return null;
    return i >= visto ? 'sin-entregar' : 'entregada';
  }

  // Caja de respuesta de la persona (contrato.md §5.4, «Responder»): mientras el comentario no esté cerrado. En un comentario
  // que espera al builder, responder lo reabre; en uno en trabajo, la respuesta le llega al agente por el orquestador.
  function cajaRespuesta(c) {
    if (c.estado === 'borrador' || esCerrado(c)) return null;
    var reabre = esperaAlBuilder(c);
    var ta = aislarTeclas(h('textarea', { rows: '3', placeholder: reabre ? 'Contesta o cuéntale qué falta…' : 'Responde en el hilo…' }));
    ta.value = C.respuestas[c.id] || '';
    ta.addEventListener('input', function () { C.respuestas[c.id] = ta.value; });
    var boton = h('button', { clase: 'cb-primario', texto: reabre ? 'Reabrir con tu respuesta' : 'Responder' });
    function enviar() {
      if (!ta.value.trim()) { if (reabre) { ta.classList.add('cb-pide-texto'); ta.focus(); aviso('Cuéntale al agente qué falta para reabrir el comentario', 'error'); } return; }
      boton.disabled = true; ta.blur();
      api('/api/comentarios/' + c.id + '/accion', { accion: 'responder', texto: ta.value }).then(function (r) {
        if (r.ok) delete C.respuestas[c.id]; else aviso(r.datos.error || 'no se pudo responder', 'error');
        boton.disabled = false;
        CB.refrescar();
      });
    }
    boton.onclick = enviar;
    ta.addEventListener('keydown', function (e) { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') enviar(); });
    var nota = reabre ? 'Al responder, el comentario se reabre y vuelve al agente.'
      : (c.estado === 'en-trabajo' ? 'El orquestador se la entrega al agente que lo atiende.' : 'Se entrega junto con el comentario cuando el orquestador lo tome.');
    return h('div', { clase: 'cb-respuesta' }, ta, h('div', { clase: 'cb-fila' }, boton, h('span', { clase: 'cb-sub', texto: nota })));
  }

  function pintarDetalle() {
    var c = porId(C.abierto);
    if (!c) { C.vista = 'bandeja'; return pintarBandeja(); }
    panel.appendChild(h('div', { clase: 'cb-cab' },
      h('button', { clase: 'cb-x', texto: '←', title: 'Volver a la bandeja', onclick: function () { C.vista = 'bandeja'; pintarPanel(); } }),
      h('b', { texto: numero(c), title: c.id }), insigniaEstado(c),
      h('button', { clase: 'cb-x', texto: '×', title: 'Cerrar', onclick: function () { C.vista = null; pintarPanel(); } })));
    var cuerpo = h('div', { clase: 'cb-detalle' });
    cuerpo.appendChild(h('div', { clase: 'cb-l3', texto: describirAncla(c.ancla) + ' · camino ' + c.camino + (c.autor ? ' · ' + c.autor : '') }));
    var vig = insigniaVigencia(c);
    if (vig) cuerpo.appendChild(h('div', { clase: 'cb-aviso-vig' }, vig, h('span', { texto: c.vigencia.marca === 'ancla-perdida' ? ' El elemento ya no está: este comentario vale para la pantalla. Mira la copia original.' : (c.vigencia.marca === 'cambio' ? ' Lo comentado cambió desde que lo escribiste. Mira la copia original.' : '') })));
    // texto (editable en borrador)
    if (c.estado === 'borrador') {
      var ta = h('textarea', { rows: '4' }); ta.value = c.texto;
      cuerpo.appendChild(ta);
      var camino = c.camino;
      var bA = h('button', { clase: 'cb-camino' + (camino === 'ahora' ? ' on' : ''), texto: '⚡ Ahora' });
      var bR = h('button', { clase: 'cb-camino' + (camino === 'ronda' ? ' on' : ''), texto: '🗂 En la ronda' });
      bA.onclick = function () { api('/api/comentarios/' + c.id + '/accion', { accion: 'cambiar-camino', camino: 'ahora' }).then(CB.refrescar); };
      bR.onclick = function () { api('/api/comentarios/' + c.id + '/accion', { accion: 'cambiar-camino', camino: 'ronda' }).then(CB.refrescar); };
      cuerpo.appendChild(h('div', { clase: 'cb-fila' }, h('span', { texto: 'Camino: ' }), bA, bR));
      cuerpo.appendChild(h('div', { clase: 'cb-fila' },
        h('button', { texto: 'Guardar texto', onclick: function () { api('/api/comentarios/' + c.id + '/accion', { accion: 'editar', texto: ta.value }).then(function (r) { if (!r.ok) aviso(r.datos.error, 'error'); CB.refrescar(); }); } }),
        h('button', { clase: 'cb-primario', texto: 'Enviar ahora', title: 'Sale a los agentes sin esperar la ronda', onclick: function () { api('/api/comentarios/' + c.id + '/accion', { accion: 'adelantar' }).then(function (r) { if (!r.ok) aviso(r.datos.error, 'error'); CB.refrescar(); }); } }),
        h('button', { clase: 'cb-peligro', texto: 'Descartar', onclick: function () { api('/api/comentarios/' + c.id + '/accion', { accion: 'descartar' }).then(CB.refrescar); } })));
    } else {
      cuerpo.appendChild(h('div', { clase: 'cb-texto-c', texto: c.texto }));
    }
    // acciones del builder tras el trabajo
    if (esperaAlBuilder(c)) {
      var caja = h('div', { clase: 'cb-fila' });
      if (c.estado === 'resuelto') caja.appendChild(h('button', { clase: 'cb-primario cb-no-esta-bien', texto: 'No está bien', title: 'Falta algo: cuéntale qué y el comentario se reabre y vuelve al agente',
        onclick: function () { var ta = panel.querySelector('.cb-respuesta textarea'); if (!ta) return; ta.classList.add('cb-pide-texto'); ta.placeholder = '¿Qué falta? Cuéntaselo al agente y envía para reabrir…'; ta.scrollIntoView({ block: 'nearest' }); ta.focus(); } }));
      if (c.estado === 'resuelto') caja.appendChild(h('button', { clase: 'cb-primario', texto: '✓ Verificar', title: 'Comprobé el resultado: cierra el comentario', onclick: function () { api('/api/comentarios/' + c.id + '/accion', { accion: 'verificar' }).then(function (r) { if (!r.ok) aviso(r.datos.error, 'error'); CB.refrescar(); }); } }));
      else caja.appendChild(h('button', { clase: 'cb-primario', texto: 'Confirmar que no aplica', onclick: function () { api('/api/comentarios/' + c.id + '/accion', { accion: 'confirmar-no-aplica' }).then(CB.refrescar); } }));
      cuerpo.appendChild(caja);
    } else if (c.estado === 'enviado' || c.estado === 'reabierto' || c.estado === 'en-trabajo') {
      cuerpo.appendChild(h('p', { clase: 'cb-vacio', texto: c.estado === 'en-trabajo' ? 'En manos del orquestador' + (c.tomado ? ' (' + c.tomado.por + ')' : '') + '.' : 'Enviado: espera a que el orquestador lo tome.' }));
    }
    // contexto y copia
    var ctx = c.contexto, links = h('div', { clase: 'cb-fila' });
    if (enlaceCopia(ctx.copia)) links.appendChild(h('a', { href: enlaceCopia(ctx.copia), target: '_blank', rel: 'noopener', texto: 'Ver copia original ↗', title: 'Lo que viste al comentar; abre sin el servidor de desarrollo' }));
    else if (ctx.copia_error) links.appendChild(h('span', { clase: 'cb-sub', texto: 'sin copia: ' + ctx.copia_error }));
    if (c.ancla.pantalla) {
      var dd = destinosDe(c);
      if (dd.rama && dd.donde) {
        links.appendChild(h('button', { texto: 'Ver en la rama', title: 'Lleva a la pantalla del carril que atendió el comentario, hasta el elemento', onclick: function () { irAComentario(c, 'rama'); } }));
        links.appendChild(h('button', { texto: 'Ver donde se comentó', title: 'Lleva a la pantalla donde se hizo el comentario', onclick: function () { irAComentario(c, 'donde'); } }));
      } else links.appendChild(h('button', { texto: 'Ir a la pantalla', onclick: function () { irAComentario(c); } }));
    }
    cuerpo.appendChild(links);
    cuerpo.appendChild(h('div', { clase: 'cb-l3', texto: 'rama ' + ctx.rama + ' · ' + ctx.commit.slice(0, 7) + (ctx.sucio ? ' · con cambios sin commitear' : '') + (ctx.url ? ' · ' + ctx.url : '') }));
    var caja_r = cajaRespuesta(c);
    if (c.hilo.length || caja_r) cuerpo.appendChild(h('h4', { texto: 'Hilo' }));
    c.hilo.forEach(function (r, i) { cuerpo.appendChild(filaHilo(r, entregaDe(c, i))); });
    if (caja_r) cuerpo.appendChild(caja_r);
    panel.appendChild(cuerpo);
  }

  function pintarPanel() {
    var scroll = panel.scrollTop;
    panel.textContent = '';
    btnBandeja.classList.toggle('on', C.vista === 'bandeja' || C.vista === 'detalle');
    panel.hidden = !C.vista;
    $('escenario').classList.toggle('con-panel', !!C.vista);
    if (C.vista === 'bandeja') pintarBandeja();
    else if (C.vista === 'detalle') pintarDetalle();
    panel.scrollTop = scroll;
    pintarPines();
  }
  function abrirDetalle(id) { C.abierto = id; C.vista = 'detalle'; pintarPanel(); }
  CB.abrirComentario = function (c) { abrirDetalle(c.id); irAComentario(c); };      // lo usa la cabecera de un carril (carriles.js)
  CB.nombreEstadoComentario = function (c) { return NOMBRE_ESTADO[c.estado] || c.estado; };

  // ---------------------------------------------------------------------------------------------------------
  // Enviar ronda: revisión previa (contrato.md §6)
  // ---------------------------------------------------------------------------------------------------------
  function borradoresDeRonda() { return comentarios().filter(function (c) { return c.estado === 'borrador' && c.camino === 'ronda'; }).sort(function (a, b) { return a.creado < b.creado ? -1 : (a.creado > b.creado ? 1 : (a.id < b.id ? -1 : 1)); }); }

  function cerrarRevision() { modalRonda.hidden = true; modalRonda.textContent = ''; }

  function abrirRevisionRonda() {
    var lista = borradoresDeRonda();
    if (!lista.length) return;
    var incluidos = {};
    lista.forEach(function (c) { incluidos[c.id] = c.vigencia.marca === 'vigente' || c.vigencia.marca === 'por-revisar'; });
    modalRonda.hidden = false;
    function pintar() {
      modalRonda.textContent = '';
      var vivos = borradoresDeRonda();
      if (!vivos.length) return cerrarRevision();
      var caja = h('div', { clase: 'cb-modal-c' });
      var cambiaron = vivos.filter(function (c) { return c.vigencia.marca !== 'vigente' && c.vigencia.marca !== 'por-revisar'; });
      caja.appendChild(h('div', { clase: 'cb-cab' }, h('b', { texto: 'Enviar ronda' }),
        h('span', { clase: 'cb-sub', texto: vivos.length + (vivos.length === 1 ? ' borrador' : ' borradores') }),
        h('button', { clase: 'cb-x', texto: '×', title: 'Cancelar (Esc)', onclick: cerrarRevision })));
      if (cambiaron.length) caja.appendChild(h('p', { clase: 'cb-aviso-vig', texto: cambiaron.length + (cambiaron.length === 1 ? ' comentario es de una pantalla que cambió' : ' comentarios son de pantallas que cambiaron') + ': confírmalos, edítalos o descártalos. Los que no confirmes siguen en borrador.' }));
      var cuerpo = h('div', { clase: 'cb-lista' });
      vivos.forEach(function (c) {
        var cambio = c.vigencia.marca !== 'vigente' && c.vigencia.marca !== 'por-revisar';
        if (!(c.id in incluidos)) incluidos[c.id] = !cambio;
        var chk = h('input', { type: 'checkbox', id: 'cb-inc-' + c.id });
        chk.checked = !!incluidos[c.id];
        chk.onchange = function () { incluidos[c.id] = chk.checked; pintar(); };
        var fila = h('div', { clase: 'cb-fila-c rev' + (cambio ? ' cambio' : '') },
          h('div', { clase: 'cb-l1' }, h('label', { 'for': 'cb-inc-' + c.id }, chk, h('b', { texto: ' ' + numero(c), title: c.id })), insigniaVigencia(c)),
          h('div', { clase: 'cb-l3', texto: describirAncla(c.ancla) }));
        var texto = h('div', { clase: 'cb-l2', texto: c.texto });
        fila.appendChild(texto);
        var acc = h('div', { clase: 'cb-fila' });
        if (cambio) acc.appendChild(h('span', { clase: 'cb-sub', texto: chk.checked ? 'Confirmado' : 'Marca la casilla para confirmar' }));
        acc.appendChild(h('button', { texto: 'Editar', onclick: function () {
          var ta = h('textarea', { rows: '3' }); ta.value = c.texto;
          fila.replaceChild(ta, texto); acc.textContent = '';
          acc.appendChild(h('button', { clase: 'cb-primario', texto: 'Guardar', onclick: function () {
            api('/api/comentarios/' + c.id + '/accion', { accion: 'editar', texto: ta.value }).then(function (r) { if (!r.ok) aviso(r.datos.error, 'error'); CB.refrescar(); setTimeout(pintar, 250); }); } }));
        } }));
        if (enlaceCopia(c.contexto.copia)) acc.appendChild(h('a', { href: enlaceCopia(c.contexto.copia), target: '_blank', rel: 'noopener', texto: 'Copia ↗' }));
        acc.appendChild(h('button', { clase: 'cb-peligro', texto: 'Descartar', onclick: function () { api('/api/comentarios/' + c.id + '/accion', { accion: 'descartar' }).then(function () { delete incluidos[c.id]; CB.refrescar(); setTimeout(pintar, 250); }); } }));
        fila.appendChild(acc);
        cuerpo.appendChild(fila);
      });
      caja.appendChild(cuerpo);
      var elegidos = vivos.filter(function (c) { return incluidos[c.id]; }).map(function (c) { return c.id; });
      var enviar = h('button', { clase: 'cb-primario', id: 'cb-enviar-ronda', texto: 'Enviar ' + elegidos.length + (elegidos.length === 1 ? ' comentario' : ' comentarios'), onclick: function () {
        enviar.disabled = true;
        api('/api/rondas', { comentarios: elegidos }).then(function (r) {
          if (r.ok) { aviso('Ronda ' + r.datos.id + ' enviada (' + r.datos.comentarios.length + ')'); cerrarRevision(); }
          else { aviso(r.datos.error || 'no se pudo enviar', 'error'); enviar.disabled = false; }
          CB.refrescar();
        }); } });
      if (!elegidos.length) enviar.disabled = true;
      caja.appendChild(h('div', { clase: 'cb-fila fin' }, h('button', { texto: 'Cancelar', onclick: cerrarRevision }), enviar));
      modalRonda.appendChild(caja);
    }
    pintar();
  }

  // ---------------------------------------------------------------------------------------------------------
  // Cada vez que llega un estado nuevo del servidor
  // ---------------------------------------------------------------------------------------------------------
  function traerRetiradas(estado) {
    var firma = JSON.stringify([estado.pantallas.filter(function (p) { return p.retirada; }).map(function (p) { return p.id; }),
                                comentarios().map(function (c) { return c.id + (c.contexto.copia || ''); })]);
    if (firma === C.firmaRetiradas) return;
    C.firmaRetiradas = firma;
    fetch('/api/retiradas', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (d) {
      C.retiradas = d.retiradas || [];
      if (C.vista === 'bandeja' && C.pestana === 'retiradas') pintarPanel();
      else btnBandeja.title = C.retiradas.length + ' pantalla(s) retirada(s)';
    }).catch(function () {});
  }

  CB.alEstado.push(function (estado) {
    var borradores = borradoresDeRonda().length;
    btnRonda.hidden = !borradores;
    btnRonda.textContent = 'Enviar ronda · ' + borradores;
    btnRonda.setAttribute('aria-label', 'Enviar ronda: ' + borradores + (borradores === 1 ? ' borrador' : ' borradores') + ' sin enviar');
    var porVerificar = comentarios().filter(esperaAlBuilder).length;
    btnBandeja.textContent = 'Bandeja · ' + comentarios().filter(function (c) { return !esCerrado(c); }).length + (porVerificar ? ' (' + porVerificar + ' por revisar)' : '');
    if (!modalRonda.hidden && !borradores) cerrarRevision();
    S.tarjetas.forEach(function (f) { programarUbicar(f); });
    barrerRetiradas(estado);
    traerRetiradas(estado);
    var a = document.activeElement;
    if (a && a.tagName === 'TEXTAREA' && (panel.contains(a) || modalRonda.contains(a))) return pintarPines();   // no pisar lo que se escribe
    pintarPanel();
  });
})();
