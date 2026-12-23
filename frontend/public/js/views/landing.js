import { SEASONS, scene, seasonNow } from "../scene.js";
import { capsules } from "../store.js";
import { calm, h, openingMoment } from "../ui.js";

const $ = (id) => document.getElementById(id);

/** L'année défile une fois sous la lettre, puis s'arrête à la saison du jour.
    Toucher une saison reprend la main. */
function landscape() {
  const land = scene({ flakes: 20 });
  const buttons = [...document.querySelectorAll("[data-season]")];
  $("hero").prepend(land);
  let current = SEASONS.indexOf(seasonNow());
  const turn = (to) => {
    current = to % 4;
    land.setSeason(SEASONS[current]);
    buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.season === SEASONS[current])));
  };
  turn(current);
  let left = 4;
  const year = calm() ? 0 : setInterval(() => {
    if (land.classList.contains("asleep") || document.hidden) return;
    turn(current + 1);
    if (--left === 0) clearInterval(year);
  }, 4500);
  buttons.forEach((b) => b.addEventListener("click", () => {
    clearInterval(year);
    turn(SEASONS.indexOf(b.dataset.season));
  }));
  document.querySelectorAll("[data-scene]").forEach((el) => {
    const night = "night" in el.dataset;
    el.append(scene({ season: el.dataset.scene, night, flakes: 6, lanterns: night ? ["Inès", "Karim", "Jeanne"] : [] }));
  });
  $("closing").prepend(scene({ night: true, flakes: 10, lanterns: ["Inès", "Karim", "Jeanne", "Malo", "Vous"] }));
}

function install() {
  if (matchMedia("(display-mode: standalone)").matches || navigator.standalone) return;
  let prompt;
  addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    prompt = event;
    $("install").hidden = false;
  });
  $("install-btn").addEventListener("click", async () => {
    await prompt?.prompt();
    $("install").hidden = true;
  });
  addEventListener("appinstalled", () => { $("install").hidden = true; });
  if (navigator.standalone === false) { // Safari sur iPhone et iPad
    $("install-text").textContent = "Gardez Vœux12 tout près : touchez Partager, puis « Sur l’écran d’accueil ».";
    $("install-btn").hidden = true;
    $("install").hidden = false;
  }
}

export function refreshLanding() {
  const list = capsules();
  $("mine").hidden = !list.length;
  $("mine-list").replaceChildren(...list.map((c) => {
    const open = new Date(c.unlock_at) <= new Date();
    const link = h("a", { href: `/?c=${encodeURIComponent(c.token)}` },
      h("strong", { textContent: c.title }),
      h("span", { textContent: open ? "Elle est ouverte" : `S’ouvre ${openingMoment(c.unlock_at)}` }));
    link.dataset.link = "";
    return h("li", {}, link);
  }));
}

export function initLanding() {
  landscape();
  install();
}
