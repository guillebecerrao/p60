/* Plato Listo: lo mínimo para que la maqueta se comporte.
   - Casos de borde por URL: `?estado=<nombre>` muestra los bloques `data-si="<nombre>"` y oculta los demás.
     Sin parámetro, el estado es `normal`. Así el tablero reproduce cada caso sin tipear nada.
   - Contador de cantidad en el detalle del plato. */
(function () {
  'use strict';
  var estado = new URLSearchParams(location.search).get('estado') || 'normal';
  document.documentElement.setAttribute('data-estado', estado);
  Array.prototype.forEach.call(document.querySelectorAll('[data-si]'), function (el) {
    el.hidden = el.getAttribute('data-si').split(' ').indexOf(estado) < 0;
  });

  Array.prototype.forEach.call(document.querySelectorAll('.contador'), function (c) {
    var salida = c.querySelector('output');
    c.addEventListener('click', function (e) {
      var paso = Number(e.target.getAttribute('data-paso'));
      if (!paso) return;
      salida.textContent = String(Math.max(1, Number(salida.textContent) + paso));
    });
  });
})();
