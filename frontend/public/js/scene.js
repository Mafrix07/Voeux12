/* Le paysage de Vœux12 : une maison, un arbre, des collines, et l'année qui passe.
   Les couleurs vivent dans app.css (.hiver, .printemps, .ete, .automne, .nuit). */
import { calm, h } from "./ui.js";

export const SEASONS = ["hiver", "printemps", "ete", "automne"];
export const seasonNow = (date = new Date()) => SEASONS[Math.floor(((date.getMonth() + 1) % 12) / 3)];

// Ce qui bouge est à part : le navigateur déplace un calque sans redessiner le décor.
const LAND = `<div class="land"><svg viewBox="0 0 1200 500" aria-hidden="true">
  <g class="orb"><circle class="orb-glow" cx="860" cy="120" r="88"/><circle class="orb-disc" cx="860" cy="120" r="44"/></g>
  <path class="hill h1" d="M0 300C150 225 320 240 470 288S800 215 960 258 1120 250 1200 226V501H0Z"/>
  <g class="pines"><path d="M590 306l20-58 20 58zM624 300l14-40 14 40zM1010 318l20-58 20 58zM1046 322l15-42 15 42z"/></g>
  <path class="hill h2" d="M0 362C200 300 380 326 560 368S900 306 1200 346V501H0Z"/>
  <g class="house">
    <path class="chimney" d="M501 276h12v28h-12z"/>
    <path class="wall" d="M446 312h78v52h-78z"/><path class="roof" d="M434 316l51-42 51 42z"/>
    <path class="door" d="M492 336h15v28h-15z"/>
    <circle class="lamp" cx="467" cy="335" r="26"/><path class="window" d="M458 326h18v18h-18z"/>
  </g>
  <path class="hill h3" d="M0 432C220 384 420 400 640 434S1000 404 1200 422V501H0Z"/>
  <g class="tufts"><path d="M590 432q3-14 8-18-1 9 2 18zM604 434q5-11 11-13-4 7-4 14zM905 420q3-14 8-18-1 9 2 18zM330 408q3-13 8-16-1 8 2 16z"/></g>
</svg>
<svg class="tree" viewBox="0 0 1200 500" aria-hidden="true"><path class="trunk" d="M752 412c5-34 4-58-1-84l9-1c1 14 3 25 7 34l17-22 5 4-19 32c-1 15 0 27 4 37z"/>
    <g class="leaves"><circle cx="731" cy="318" r="31"/><circle cx="792" cy="322" r="30"/><circle cx="757" cy="284" r="37"/><circle cx="717" cy="294" r="21"/><circle cx="800" cy="292" r="24"/></g>
    <g class="leaves light"><circle cx="746" cy="276" r="17"/><circle cx="788" cy="308" r="13"/><circle cx="724" cy="310" r="12"/></g></svg>
<b class="smoke"></b><b class="smoke"></b><b class="smoke"></b></div>`;

/** Hors écran, le paysage se repose : ni batterie ni processeur gaspillés. */
const watcher = new IntersectionObserver((entries) => {
  for (const { target, isIntersecting } of entries) target.classList.toggle("asleep", !isIntersecting);
});

const between = (a, b) => a + Math.random() * (b - a);

/** Une lanterne par lettre, à l'initiale et à la couleur de la personne. */
export function lantern(name, tone) {
  const el = h("span", { className: `lantern t${tone % 5}`, textContent: [...name][0].toUpperCase() });
  el.setAttribute("aria-hidden", "true");
  el.style.setProperty("--late", `${-between(0, 6)}s`);
  return el;
}

export function scene({ season = seasonNow(), night = false, flakes = 14, lanterns = [] } = {}) {
  const root = h("div", { className: "scene" });
  root.setAttribute("aria-hidden", "true");
  root.innerHTML = LAND;
  const sky = h("div", { className: "stars" });
  const air = h("div", { className: "air" }); // neige, pétales, lucioles ou feuilles
  const put = (parent, values) => {
    const i = h("i");
    for (const [key, value] of Object.entries(values)) i.style.setProperty(key, value);
    parent.append(i);
  };
  for (let n = 0; n < 26; n++) put(sky, { "--x": `${between(1, 99)}%`, "--y": `${between(2, 62)}%`, "--size": `${between(1.5, 3.4)}px`, "--late": `${-between(0, 5)}s` });
  if (!calm()) {
    for (let n = 0; n < flakes; n++) {
      put(air, { "--x": `${between(0, 100)}%`, "--drift": `${between(-90, 90)}px`, "--size": `${between(5, 11)}px`, "--time": `${between(9, 17)}s`, "--late": `${-between(0, 17)}s` });
    }
  }
  root.prepend(sky);
  root.append(air);
  lanterns.forEach((name, i) => {
    const el = lantern(name, i);
    el.style.left = `${[14, 62, 40, 84, 27][i % 5]}%`;
    el.style.top = `${[24, 14, 34, 38, 9][i % 5]}%`;
    root.append(el);
  });
  // Changer de saison : l'ancien paysage s'efface au-dessus du nouveau. Un simple
  // fondu, bien plus léger que d'animer chaque couleur une à une.
  root.setSeason = (name, isNight = night) => {
    if (root.classList.contains(name) && root.classList.contains("nuit") === isNight) return;
    const old = root.querySelector(".land");
    if (root.isConnected && !calm()) {
      const ghost = h("div", { className: `ghost ${[...root.classList].filter((c) => c !== "scene").join(" ")}` });
      ghost.append(old.cloneNode(true));
      root.querySelector(".ghost")?.remove();
      old.after(ghost);
      ghost.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 1500, easing: "ease-in-out", fill: "forwards" })
        .finished.then(() => ghost.remove(), () => {});
    }
    root.classList.remove(...SEASONS);
    root.classList.add(name);
    root.classList.toggle("nuit", isNight);
  };
  root.setSeason(season);
  watcher.observe(root);
  return root;
}
