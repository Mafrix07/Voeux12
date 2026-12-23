/* Point d’entrée : choisit l’écran selon l’adresse.
     /                 accueil
     /#creer           création         /#offrir           création d’un cadeau
     /?c=JETON         invitation, coffre scellé ou révélation selon l’état
     /?c=JETON#ecrire  écriture     /?c=JETON#coffre  coffre */
import { announce, getCapsule } from "./api.js";
import { isSealed, remember } from "./store.js";
import { scene, seasonNow } from "./scene.js";
import { template } from "./ui.js";
import { initLanding, refreshLanding } from "./views/landing.js";
import { createView } from "./views/create.js";
import { writeView } from "./views/write.js";
import { vaultView } from "./views/vault.js";
import { revealView } from "./views/reveal.js";

const view = document.getElementById("view");
const themeColor = document.querySelector('meta[name="theme-color"]');
const homeTitle = "Vœux12, la capsule temporelle de ceux qui comptent";
const backdrop = scene();
document.getElementById("backdrop").append(backdrop);
let cleanup = null;
let visit = 0;

/** Affiche un écran. `night` : le bleu nuit de l’attente. */
export function show(root, { night = false, season, title = "", onLeave = null } = {}) {
  cleanup?.();
  cleanup = onLeave;
  view.replaceChildren(root);
  document.documentElement.classList.add("in-app");
  setNight(night, season);
  document.title = title ? `${title} | Vœux12` : homeTitle;
  scrollTo(0, 0);
  root.querySelector("h1[tabindex]")?.focus({ preventScroll: true });
}

/** Le paysage derrière la page : un ciel de jour en tête, ou la nuit tout entière. */
export function setNight(on, season = seasonNow()) {
  backdrop.setSeason(season, on);
  document.documentElement.classList.toggle("night", on);
  themeColor.content = on ? "#1A293A" : "#F9F8F6";
}

export function go(url) {
  history.pushState(null, "", url);
  return route();
}

function message(title, text, retry) {
  const t = template("t-message");
  t.text({ title, text });
  if (retry) {
    t.button("retry").hidden = false;
    t.button("retry").addEventListener("click", route);
  }
  show(t.root, { title });
}

export async function route() {
  const current = ++visit;
  const token = new URLSearchParams(location.search).get("c");
  if (["#creer", "#offrir"].includes(location.hash)) return createView({ gift: location.hash === "#offrir" });
  if (!token) {
    cleanup?.();
    cleanup = null;
    view.replaceChildren();
    document.documentElement.classList.remove("in-app");
    setNight(false);
    document.title = homeTitle;
    scrollTo(0, 0);
    return refreshLanding();
  }
  try {
    const capsule = await getCapsule(token);
    if (current !== visit) return undefined; // l’utilisateur est déjà ailleurs
    remember(capsule);
    if (capsule.is_unlocked) {
      announce(token);
      return await revealView(capsule);
    }
    if (location.hash === "#ecrire") return writeView(capsule, { start: "q1" });
    if (location.hash === "#coffre" || isSealed(token)) return vaultView(capsule);
    return writeView(capsule);
  } catch (error) {
    if (current !== visit) return undefined;
    if (error.status === 404) {
      return message("Nous ne retrouvons pas cette capsule.", "Le lien est peut-être incomplet. Demandez à la personne qui vous l’a envoyé de le copier à nouveau.");
    }
    return message("La capsule se fait attendre.", error.message, true);
  }
}

document.addEventListener("click", (event) => {
  const link = event.target.closest("a[data-link]");
  if (!link || event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  go(link.getAttribute("href"));
});
addEventListener("popstate", route);

initLanding();
route();

if ("serviceWorker" in navigator) {
  addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
}
