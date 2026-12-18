// Reference index behaviour: a disclosure on narrow screens, and a filter over
// the symbol list. The index renders and links work without this file.
(function () {
  var panel = document.getElementById("reference-index");
  var filter = document.getElementById("reference-filter");
  if (!panel || !filter) return;

  // The index is a disclosure on narrow screens and always open beside the
  // content on wide ones.
  var wide = window.matchMedia("(min-width: 900px)");
  var sync = function () {
    if (wide.matches) panel.open = true;
  };
  sync();
  wide.addEventListener("change", sync);

  filter.addEventListener("input", function () {
    var term = filter.value.trim().toLowerCase();
    panel.querySelectorAll(".ref-nav__group").forEach(function (group) {
      var matches = 0;
      group.querySelectorAll("ul a").forEach(function (link) {
        var hit = !term || link.textContent.toLowerCase().includes(term);
        link.parentElement.hidden = !hit;
        if (hit) matches++;
      });
      group.hidden = matches === 0;
    });
  });
})();
