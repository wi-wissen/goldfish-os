/*
 * Small picture viewer for the Goldfish OS website. No dependencies.
 *
 * Every link with a data-zoom attribute points to a larger picture. Without
 * JavaScript (or without <dialog> support) the link simply opens the picture.
 * With JavaScript the picture opens in a modal dialog:
 * - Escape, the close button or a click next to the picture closes it,
 * - the arrow keys, Home and End, a swipe on a touch screen and the two
 *   buttons move through the pictures of the same group (links with the same
 *   data-zoom value); after the last comes the first again,
 * - on closing, focus goes to the link of the picture shown last.
 * The caption is taken from the link's <figure>. A data-srcset attribute on
 * the link offers the picture in several sizes; the large pictures load only
 * when the dialog shows them (and their neighbours, once it is open). Until a
 * large picture has arrived, its thumbnail stands in at the final size, so
 * the picture always belongs to the caption shown below it.
 */
(function () {
  "use strict";

  if (typeof window.HTMLDialogElement !== "function") {
    return; // old browser: the links open the pictures directly
  }

  var links = Array.prototype.slice.call(document.querySelectorAll("a[data-zoom]"));
  if (!links.length) {
    return;
  }

  var german = (document.documentElement.lang || "").slice(0, 2) === "de";
  var text = german
    ? { dialog: "Bild in groß", close: "Schließen", prev: "Vorheriges Bild", next: "Nächstes Bild", of: "von" }
    : { dialog: "Enlarged picture", close: "Close", prev: "Previous picture", next: "Next picture", of: "of" };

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

  function el(tag, cls, attrs) {
    var node = document.createElement(tag);
    if (cls) {
      node.className = cls;
    }
    for (var key in attrs || {}) {
      node.setAttribute(key, attrs[key]);
    }
    return node;
  }

  var dialog = el("dialog", "lightbox", { "aria-label": text.dialog });
  var closeButton = el("button", "lightbox-close", { type: "button", "aria-label": text.close });
  closeButton.appendChild(icon("close"));
  var prevButton = el("button", "lightbox-prev", { type: "button", "aria-label": text.prev });
  prevButton.appendChild(icon("prev"));
  var nextButton = el("button", "lightbox-next", { type: "button", "aria-label": text.next });
  nextButton.appendChild(icon("next"));
  var figure = el("figure", "lightbox-figure");
  var image = el("img", "", { alt: "" });
  var caption = el("figcaption", "");
  var counter = el("span", "lightbox-count");

  figure.appendChild(image);
  figure.appendChild(caption);
  dialog.appendChild(closeButton);
  dialog.appendChild(figure);
  dialog.appendChild(prevButton);
  dialog.appendChild(nextButton);
  document.body.appendChild(dialog);

  var group = [];
  var index = 0;
  var SIZES = "(max-width: 100rem) 100vw, 100rem";

  function setSource(img, link) {
    var srcset = link.getAttribute("data-srcset");
    if (srcset) {
      img.sizes = SIZES;
      img.srcset = srcset;
    } else {
      img.removeAttribute("srcset");
    }
    img.src = link.getAttribute("href");
  }

  // Fetches the neighbouring pictures so that stepping through is quick.
  function preload(i) {
    var link = group[(i + group.length) % group.length];
    setSource(new Image(), link);
  }

  function captionOf(link) {
    var fig = link.closest("figure");
    var cap = fig ? fig.querySelector("figcaption") : null;
    return cap ? cap.textContent.replace(/\s+/g, " ").trim() : "";
  }

  // Sizes a picture to the space in the dialog, keeping its aspect ratio.
  // The placeholder and the large picture get the same size, so the swap
  // from one to the other does not move anything.
  function fit(img) {
    var style = window.getComputedStyle(dialog);
    var rem = parseFloat(window.getComputedStyle(document.documentElement).fontSize) || 16;
    var width = Math.min(
      dialog.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight),
      100 * rem,
      img.maxWidth,
      Math.max(dialog.clientHeight - 9 * rem, 6 * rem) * img.ratio
    );
    img.style.width = Math.round(width) + "px";
    img.style.height = Math.round(width / img.ratio) + "px";
  }

  function display(img) {
    fit(img);
    figure.replaceChild(img, image);
    image = img;
  }

  // Each step gets a number; a large picture that finishes loading after the
  // viewer has moved on (or was closed) is dropped.
  var step = 0;

  function show(i) {
    var current = ++step;
    index = (i + group.length) % group.length;
    var link = group[index];
    var thumb = link.querySelector("img");
    var alt = thumb ? thumb.getAttribute("alt") || "" : "";
    var ratio = 16 / 9;
    if (thumb && thumb.naturalWidth) {
      ratio = thumb.naturalWidth / thumb.naturalHeight;
    } else if (thumb && thumb.width && thumb.height) {
      ratio = thumb.width / thumb.height;
    }
    // With a srcset the large picture is drawn as wide as there is room;
    // without one, at most at its own width.
    var maxWidth = Infinity;
    var thumbSrc = thumb ? thumb.currentSrc || thumb.src : "";
    if (!link.getAttribute("data-srcset") && thumbSrc === link.href && thumb.naturalWidth) {
      maxWidth = thumb.naturalWidth;
    }

    // The large picture, from the cache if a neighbour preload fetched it.
    var large = new Image();
    large.alt = alt;
    large.ratio = ratio;
    large.maxWidth = maxWidth;
    setSource(large, link);

    if (large.complete && large.naturalWidth) {
      display(large);
    } else {
      // Until it has arrived, the thumbnail of the same picture stands in,
      // scaled to the final size: picture and caption always match.
      var placeholder = el("img", "", { alt: alt });
      placeholder.ratio = ratio;
      placeholder.maxWidth = maxWidth;
      if (thumbSrc) {
        placeholder.src = thumbSrc;
      }
      display(placeholder);
      var swap = function () {
        if (current === step && large.naturalWidth) {
          display(large);
        }
      };
      // Wait for the load event first: decode() alone can give up early when
      // the browser restarts the request, and then the swap would never come.
      large.addEventListener("load", function () {
        if (large.decode) {
          large.decode().then(swap, swap);
        } else {
          swap();
        }
      });
    }

    caption.textContent = captionOf(link);
    if (group.length > 1) {
      counter.textContent = " (" + (index + 1) + " " + text.of + " " + group.length + ")";
      caption.appendChild(counter);
      preload(index + 1);
      preload(index - 1);
    }
  }

  function open(link) {
    var name = link.getAttribute("data-zoom");
    group = links.filter(function (l) {
      return l.getAttribute("data-zoom") === name;
    });
    var single = group.length < 2;
    prevButton.hidden = single;
    nextButton.hidden = single;
    dialog.showModal(); // first, so that show() can measure the dialog
    show(group.indexOf(link));
    closeButton.focus();
  }

  links.forEach(function (link) {
    link.addEventListener("click", function (event) {
      if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
        return; // let the browser open a new tab or window
      }
      event.preventDefault();
      open(link);
    });
  });

  closeButton.addEventListener("click", function () {
    dialog.close();
  });
  prevButton.addEventListener("click", function () {
    show(index - 1);
  });
  nextButton.addEventListener("click", function () {
    show(index + 1);
  });

  // A click on the backdrop (the dialog itself, not its content) closes it.
  dialog.addEventListener("click", function (event) {
    if (event.target === dialog) {
      dialog.close();
    }
  });

  dialog.addEventListener("keydown", function (event) {
    if (group.length < 2) {
      return;
    }
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      show(index - 1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      show(index + 1);
    } else if (event.key === "Home") {
      event.preventDefault();
      show(0);
    } else if (event.key === "End") {
      event.preventDefault();
      show(group.length - 1);
    }
  });

  // A sideways swipe with one finger moves to the next or previous picture.
  var touchX = null;
  var touchY = 0;
  dialog.addEventListener("touchstart", function (event) {
    touchX = event.touches.length === 1 ? event.touches[0].clientX : null;
    touchY = touchX === null ? 0 : event.touches[0].clientY;
  }, { passive: true });
  dialog.addEventListener("touchend", function (event) {
    if (touchX === null || group.length < 2 || event.changedTouches.length !== 1) {
      return;
    }
    var dx = event.changedTouches[0].clientX - touchX;
    var dy = event.changedTouches[0].clientY - touchY;
    touchX = null;
    if (Math.abs(dx) > 50 && Math.abs(dx) > 1.5 * Math.abs(dy)) {
      show(dx < 0 ? index + 1 : index - 1);
    }
  }, { passive: true });

  window.addEventListener("resize", function () {
    if (dialog.open) {
      fit(image);
    }
  });

  dialog.addEventListener("close", function () {
    step++; // drops a large picture that is still loading
    image.removeAttribute("srcset");
    image.removeAttribute("src");
    if (group[index]) {
      group[index].focus();
    }
  });
})();
