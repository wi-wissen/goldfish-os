/*
 * Screenshot strip of the Goldfish OS website. No dependencies.
 *
 * An element with a data-strip attribute holds a list (.strip-track) that
 * scrolls sideways; without JavaScript it simply scrolls. This script adds
 * two buttons that move one view to the left or right, and a counter of the
 * pictures in view, into the element's .strip-nav. The pictures themselves
 * open in the picture viewer (assets/lightbox.js).
 */
(function () {
  "use strict";

  var german = (document.documentElement.lang || "").slice(0, 2) === "de";
  var text = german
    ? { prev: "Vorherige Bilder", next: "Weitere Bilder", of: "von" }
    : { prev: "Previous pictures", next: "More pictures", of: "of" };
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");

  // Icons as inline SVG, drawn symmetric around the centre of a 24 x 24 box,
  // so they sit in the middle of the round buttons whatever the font.
  var ICONS = {
    prev: "M15.25 5.5 8.75 12l6.5 6.5",
    next: "M8.75 5.5 15.25 12l-6.5 6.5",
    close: "M6.5 6.5l11 11M17.5 6.5l-11 11"
  };
  function icon(name) {
    var ns = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    var path = document.createElementNS(ns, "path");
    path.setAttribute("d", ICONS[name]);
    svg.appendChild(path);
    return svg;
  }

  Array.prototype.forEach.call(document.querySelectorAll("[data-strip]"), function (strip, n) {
    var track = strip.querySelector(".strip-track");
    var nav = strip.querySelector(".strip-nav");
    if (!track || !nav) {
      return;
    }
    var items = track.children;
    if (!track.id) {
      track.id = "strip-track-" + n;
    }

    function button(cls, label, name) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = cls;
      b.setAttribute("aria-label", label);
      b.setAttribute("aria-controls", track.id);
      b.appendChild(icon(name));
      return b;
    }

    var count = document.createElement("span");
    count.className = "strip-count";
    var prev = button("strip-prev", text.prev, "prev");
    var next = button("strip-next", text.next, "next");
    nav.appendChild(count);
    nav.appendChild(prev);
    nav.appendChild(next);
    nav.hidden = false;

    // One step is the width of the view, so the next pictures snap in.
    function move(direction) {
      track.scrollBy({
        left: direction * track.clientWidth,
        behavior: reduceMotion && reduceMotion.matches ? "auto" : "smooth"
      });
    }
    prev.addEventListener("click", function () {
      move(-1);
    });
    next.addEventListener("click", function () {
      move(1);
    });

    function update() {
      var left = track.scrollLeft;
      var atStart = left <= 2;
      var atEnd = left + track.clientWidth >= track.scrollWidth - 2;
      // Keep the keyboard focus when a button switches off at either end.
      if (atStart && document.activeElement === prev) {
        next.focus();
      } else if (atEnd && document.activeElement === next) {
        prev.focus();
      }
      prev.disabled = atStart;
      next.disabled = atEnd;

      var view = track.getBoundingClientRect();
      var first = 0;
      var last = 0;
      for (var i = 0; i < items.length; i++) {
        var r = items[i].getBoundingClientRect();
        var visible = r.right > view.left + r.width / 2 && r.left < view.right - r.width / 2;
        if (visible) {
          if (!first) {
            first = i + 1;
          }
          last = i + 1;
        }
      }
      if (first) {
        count.textContent = (first === last ? first : first + "–" + last) + " " + text.of + " " + items.length;
      }
    }

    var pending = false;
    function schedule() {
      if (!pending) {
        pending = true;
        window.requestAnimationFrame(function () {
          pending = false;
          update();
        });
      }
    }
    track.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    update();
  });
})();
