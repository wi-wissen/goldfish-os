/*
 * The editor of one configuration file on its documentation page
 * (site/config/<file>/, written by build/site-docs.py): the element
 * <div class="gf-editor" data-editor="TOPIC"> gets the form of TOPIC.json
 * (GoldfishEditor, config-editor.js), a button to open a file and a drop
 * zone; the example (pre[data-example]) and the default list
 * (pre[data-default], apps.json) each get a button that edits them in the
 * form. The page's language is the editor's. Loads nothing, sends nothing.
 */
(function () {
  "use strict";

  var host = document.querySelector("[data-editor]");
  if (!host || typeof GoldfishEditor === "undefined") {
    return;
  }
  var E = GoldfishEditor, el = E.el;
  var topic = host.getAttribute("data-editor");
  var lang = document.documentElement.lang === "de" ? "de" : "en";
  var T = E.T[lang];

  var picker = el("input", { type: "file", cls: "visually-hidden", accept: ".json,.txt,application/json" });
  var report = el("div", { cls: "report", "aria-live": "polite" });
  var sections = el("div");
  host.replaceChildren(
    el("div", { cls: "toolbar", kids: [
      el("label", { cls: "ge-button", kids: [el("span", { text: T.openOne }), picker] }),
      el("span", { cls: "grow", text: T.dropHintOne })] }),
    report, sections);

  var editor = E.create({ host: sections, reportHost: report, topics: [topic], lang: lang, heading: false });

  picker.addEventListener("change", function () {
    editor.open(picker.files);
    picker.value = "";
  });

  var drop = el("div", { cls: "ge-drop", kids: [el("span", { text: T.dropNow })] });
  drop.hidden = true;
  document.body.appendChild(drop);
  E.dropTarget(drop, editor.open);

  document.querySelectorAll('pre[data-example="' + topic + '.json"], pre[data-default="' + topic + '.json"]')
    .forEach(function (pre) {
      var isDefault = pre.hasAttribute("data-default");
      var load = el("button", { type: "button", cls: "primary", text: isDefault ? T.editDefault : T.editExample, on: {
        click: function () {
          editor.openText(topic, topic + ".json (" + (isDefault ? T.defaultList : T.example) + ")", pre.textContent);
          host.scrollIntoView({ block: "start" });
          var first = sections.querySelector("input, textarea");
          if (first) {
            first.focus({ preventScroll: true });
          }
        }
      } });
      pre.insertAdjacentElement("afterend", el("div", { cls: "gf-editor ge-load", kids: [load] }));
    });
})();
