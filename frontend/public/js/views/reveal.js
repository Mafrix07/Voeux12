import { getReveal } from "../api.js";
import { envelope, openEnvelope } from "../envelope.js";
import { letter } from "../letter.js";
import { SEASONS, lantern } from "../scene.js";
import { animate, avatar, forWhom, formatDate, h, plural, template } from "../ui.js";
import { route, setNight, show } from "../app.js";

function newCapsuleButton(capsule) {
  const button = h("button", { type: "button", className: "btn", textContent: "Ouvrir une nouvelle capsule pour les 12 prochains mois" });
  button.addEventListener("click", () => {
    history.pushState({ title: capsule.title }, "", "/#creer");
    route();
  });
  return button;
}

export async function revealView({ token }) {
  const capsule = await getReveal(token);
  const letters = capsule.contributions;
  const who = forWhom(capsule);
  const t = template("t-reveal");
  const stage = t.slot("stage");
  const nav = t.one(".reveal-nav");
  const opened = new Set();
  let index = 0;

  function place(...nodes) {
    document.querySelectorAll("audio").forEach((audio) => audio.pause());
    stage.replaceChildren(...nodes);
    scrollTo(0, 0);
    stage.querySelector("[tabindex='-1']")?.focus({ preventScroll: true });
    animate(stage, [{ opacity: 0 }, { opacity: 1 }], 450);
  }

  function threshold() {
    setNight(true);
    if (!letters.length) {
      place(h("div", { className: "threshold" },
        h("h1", { textContent: `« ${capsule.title} » s’est ouverte, mais personne n’y avait écrit.`, tabIndex: -1 }),
        h("p", { className: "lead", textContent: "Ce n’est que partie remise. Une nouvelle année peut commencer aujourd’hui." }),
        newCapsuleButton(capsule)));
      return;
    }
    const days = (new Date(capsule.unlock_at) - new Date(capsule.created_at)) / 86400000;
    const greeting = who ? `Pour ${who}, avec tout ce qu’on n’avait jamais dit.` : Math.abs(days - 365) < 20
      ? "Votre voix d’il y a un an vous attend." : "Votre voix d’alors vous attend.";
    const start = h("button", { type: "button", className: "btn", textContent: letters.length > 1 ? "Découvrir les lettres" : "Découvrir la lettre" });
    start.addEventListener("click", table);
    place(h("div", { className: "threshold" },
      h("div", { className: "lantern-row" }, ...letters.slice(0, 7).map((data, i) => lantern(data.name, i))),
      h("h1", { textContent: greeting, tabIndex: -1 }),
      h("p", { className: "lead", textContent: who
        ? `Le ${formatDate(capsule.created_at)}, ${capsule.creator_name} préparait cette surprise. ${letters.length > 1 ? `${letters.length} lettres ont` : "Une lettre a"} attendu ce jour. Installez-vous bien.`
        : `Le ${formatDate(capsule.created_at)}, « ${capsule.title} » commençait. ${letters.length > 1 ? `${letters.length} lettres ont` : "Une lettre a"} attendu ce jour avec vous. Installez-vous bien.` }),
      start));
  }

  /** Une enveloppe fermée et son invitation : tout le bloc se touche. */
  function tile(i) {
    const { name } = letters[i];
    const env = envelope({ tag: "span", tone: i });
    const button = h("button", { type: "button", className: "tile" }, env.root,
      h("span", { className: "tile-name" }, avatar(name, i),
        h("span", { textContent: opened.has(i) ? `Relire la lettre de ${name}` : `Décacheter la lettre de ${name}` })));
    button.classList.toggle("read", opened.has(i));
    button.addEventListener("click", async () => {
      if (!opened.has(i)) {
        stage.inert = true; // une seule lettre à la fois
        await openEnvelope(env);
        stage.inert = false;
        if (!button.isConnected) return;
      }
      read(i);
    });
    return button;
  }

  function table() {
    nav.hidden = true;
    setNight(true);
    const left = letters.length - opened.size;
    place(h("div", { className: "threshold" },
      h("h1", { textContent: left ? "Quelle lettre ouvrir en premier ?" : "Toutes les lettres sont ouvertes.", tabIndex: -1 }),
      h("div", { className: `tiles${letters.length === 1 ? " single" : ""}` }, ...letters.map((_, i) => tile(i)))));
    if (opened.size && left) stage.querySelector("h1").textContent = "Et maintenant, laquelle ?";
  }

  /** La prochaine lettre encore fermée, en faisant le tour ; -1 s'il n'en reste pas. */
  function nextSealed() {
    for (let k = 1; k <= letters.length; k++) {
      const i = (index + k) % letters.length;
      if (!opened.has(i)) return i;
    }
    return -1;
  }

  function advance() {
    const i = nextSealed();
    if (i < 0) return ending();
    nav.hidden = true;
    setNight(true);
    return place(h("div", { className: "threshold" },
      h("h1", { textContent: letters[i].name, tabIndex: -1 }), h("div", { className: "tiles single" }, tile(i))));
  }

  function read(i) {
    index = i;
    opened.add(i);
    setNight(false, SEASONS[(i + 1) % 4]);
    place(letter(letters[i], { index: i, gift: Boolean(who) }));
    nav.hidden = false;
    t.text({ pos: `${opened.size} sur ${letters.length}` });
    t.button("next").textContent = nextSealed() < 0 ? "Refermer la capsule" : "Lettre suivante";
  }

  function ending() {
    nav.hidden = true;
    setNight(false);
    const again = h("button", { type: "button", className: "text-link", textContent: "Relire toutes les lettres" });
    const all = h("div", { className: "all-letters" });
    again.addEventListener("click", () => {
      again.remove();
      all.append(...letters.map((data, i) => letter(data, { level: "h2", index: i, gift: Boolean(who) })));
      all.querySelector("h2").focus();
    });
    place(h("div", { className: "ending" },
      h("h1", { textContent: "Et dans un an, qui serez-vous ?", tabIndex: -1 }),
      h("p", { className: "lead", textContent: `Vous venez de lire ${plural(letters.length, "lettre", "lettres")}. Appelez quelqu’un, dites-lui ce qui vous a touché. Puis, quand vous serez prêts, recommencez.` }),
      h("p", { className: "actions" }, newCapsuleButton(capsule), again)), all);
  }

  t.button("next").addEventListener("click", advance);
  t.button("table").style.visibility = letters.length > 1 ? "" : "hidden";
  t.button("table").addEventListener("click", table);

  // Sur téléphone, on tourne les pages du doigt.
  let touch = null;
  stage.addEventListener("touchstart", (e) => {
    touch = e.target.closest("input, button") ? null : e.touches[0];
  }, { passive: true });
  stage.addEventListener("touchend", (e) => {
    if (!touch || nav.hidden) return;
    const dx = e.changedTouches[0].clientX - touch.clientX;
    const dy = e.changedTouches[0].clientY - touch.clientY;
    if (Math.abs(dx) < 70 || Math.abs(dx) < 2 * Math.abs(dy)) return;
    if (dx < 0) advance();
    else table();
  }, { passive: true });

  show(t.root, { night: true, title: capsule.title });
  threshold();
}
