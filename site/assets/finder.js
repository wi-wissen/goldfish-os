/*
 * The finder "What do you have, what do you want?" on the start page of the
 * Goldfish OS website. No dependencies, no requests.
 *
 * Without JavaScript the page lists all nine answers, each with the situation
 * it is written for. This script hides the list behind two groups of radio
 * buttons and shows the one answer that fits both choices. A status line for
 * screen readers names the answer that is shown.
 *
 * Loaded in the head without defer: it marks the page at once (class "js" on
 * <html>), so the full list does not flash before the script runs.
 */
(function () {
  "use strict";

  document.documentElement.classList.add("js");

  var german = (document.documentElement.lang || "").slice(0, 2) === "de";
  var text = german
    ? {
        none: "Wähle oben je eine Antwort. Dann steht hier, wie es geht.",
        one: "Noch eine Antwort, dann steht hier, wie es geht.",
        shown: "Antwort: "
      }
    : {
        none: "Choose one answer for each question. Then this shows how it works.",
        one: "One more answer, then this shows how it works.",
        shown: "Answer: "
      };

  function start() {
    var form = document.getElementById("finder-form");
    var box = document.getElementById("answers");
    var status = document.getElementById("finder-status");
    if (!form || !box) {
      return;
    }
    var empty = box.querySelector(".answer-empty");
    var answers = box.querySelectorAll(".answer");

    function value(name) {
      var checked = form.querySelector('input[name="' + name + '"]:checked');
      return checked ? checked.value : "";
    }

    function update(announce) {
      var have = value("have");
      var want = value("want");
      var shownTitle = "";
      Array.prototype.forEach.call(answers, function (answer) {
        var shown = !!have && !!want &&
          answer.getAttribute("data-have") === have &&
          answer.getAttribute("data-want") === want;
        answer.classList.toggle("is-shown", shown);
        if (shown) {
          shownTitle = answer.querySelector("h3").textContent;
        }
      });
      empty.hidden = !!shownTitle;
      empty.textContent = have || want ? text.one : text.none;
      if (announce && status) {
        status.textContent = shownTitle ? text.shown + shownTitle : empty.textContent;
      }
    }

    form.addEventListener("change", function () {
      update(true);
    });
    form.addEventListener("submit", function (event) {
      event.preventDefault();
    });
    update(false);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
