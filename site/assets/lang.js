/*
 * Language choice for the Goldfish OS website.
 *
 * - An English page forwards to its German counterpart when the visitor
 *   chose German earlier, or, if no choice was made yet, when the browser's
 *   preferred language is German. The counterpart is the relative URL in the
 *   data-de-href attribute of <html>, or "de/" if there is none (/ -> /de/).
 * - German pages never forward, so a redirect loop cannot happen.
 * - Clicking a link with a data-set-lang attribute stores the choice.
 *
 * All URLs are relative, so the site works under any path, for example
 * https://<owner>.github.io/<repository>/ or a custom domain.
 */
(function () {
  "use strict";

  var KEY = "goldfish-lang";

  function readChoice() {
    try {
      return window.localStorage.getItem(KEY);
    } catch (e) {
      return null; // storage disabled: behave like a first visit
    }
  }

  function storeChoice(lang) {
    try {
      window.localStorage.setItem(KEY, lang);
    } catch (e) {
      /* storage disabled: the link still works, the choice is not kept */
    }
  }

  var page = document.documentElement.getAttribute("data-page-lang");

  if (page === "en") {
    var choice = readChoice();
    var browser = (navigator.languages && navigator.languages[0]) || navigator.language || "";
    var wantsGerman = choice ? choice === "de" : /^de(-|$)/i.test(browser);
    if (wantsGerman) {
      var target = document.documentElement.getAttribute("data-de-href") || "de/";
      window.location.replace(target + window.location.hash);
      return;
    }
  }

  document.addEventListener("click", function (event) {
    var link = event.target.closest ? event.target.closest("a[data-set-lang]") : null;
    if (link) {
      storeChoice(link.getAttribute("data-set-lang"));
    }
  });
})();
