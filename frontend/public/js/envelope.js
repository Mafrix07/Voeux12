/* L’enveloppe et son sceau de cire. Une seule mise en scène pour l’accueil,
   le scellement et la révélation. */
import { animate, calm, h, wait } from "./ui.js";

function shape(className, viewBox, content) {
  const box = document.createElement("span");
  box.className = className;
  box.innerHTML = `<svg viewBox="${viewBox}" aria-hidden="true">${content}</svg>`;
  return box;
}

export function envelope({ label = "", tag = "button", tone = 3 } = {}) {
  const half = (side) => shape(`wax-half ${side}`, "0 0 100 100", '<use href="#wax"/>');
  const parts = {
    flap: shape("env-flap", "0 0 300 130", '<path d="M3 0H297Q300 0 298 3L160 121Q150 129 140 121L2 3Q0 0 3 0Z"/>'),
    letter: h("span", { className: "env-letter" }),
    left: half("left"),
    right: half("right"),
  };
  const seal = h("span", { className: "env-seal" }, h("span", { className: "ink" }), parts.left, parts.right);
  const root = h(tag, { className: `envelope t${tone % 5}` },
    h("span", { className: "env-back" }), parts.letter,
    shape("env-front", "0 0 300 200", '<path d="M0 0V194Q0 200 6 200H294Q300 200 300 194V0L160 106Q150 114 140 106Z"/><path class="crease" d="M4 197L122 102M296 197L178 102"/>'),
    parts.flap, seal);
  if (tag === "button") {
    root.type = "button";
    root.setAttribute("aria-label", label);
  }
  return { root, seal, ...parts };
}

/** Le sceau cède en deux, le rabat se lève, la lettre sort. */
export async function openEnvelope(env) {
  env.root.disabled = true;
  env.root.classList.add("opening");
  animate(env.left, [{}, { transform: "translate(-46%, 34%) rotate(-28deg)", opacity: 0 }], 620);
  await animate(env.right, [{}, { transform: "translate(46%, 40%) rotate(24deg)", opacity: 0 }], 620);
  await animate(env.flap, [{ transform: "rotateX(0)" }, { transform: "rotateX(90deg)" }], 230, { easing: "ease-in" });
  env.root.classList.add("open");
  await animate(env.flap, [{ transform: "rotateX(90deg)" }, { transform: "rotateX(180deg)" }], 260, { easing: "ease-out" });
  await animate(env.letter, [{ transform: "translateY(0)" }, { transform: "translateY(-58%)" }], 620);
  await wait(120);
}

/** La lettre se plie, glisse dans l’enveloppe, et la cire est pressée : deux secondes. */
export async function sealEnvelope(env, fold) {
  const [up, down] = [fold.querySelector(".up"), fold.querySelector(".down")];
  env.root.classList.add("open");
  env.flap.style.transform = "rotateX(180deg)";
  env.seal.style.opacity = 0;
  env.letter.style.opacity = 0;
  await animate(fold, [{ opacity: 0, transform: "translateY(20px)" }, { opacity: 1, transform: "none" }], 220);
  await wait(120);
  await animate(down, [{ transform: "rotateX(0)" }, { transform: "rotateX(178deg)" }], 280);
  await animate(up, [{ transform: "rotateX(0)" }, { transform: "rotateX(-178deg)" }], 280);
  await animate(env.root, [{ opacity: 0 }, { opacity: 1 }], 160);
  env.letter.style.opacity = 1;
  animate(fold, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(70px)" }], 240);
  await animate(env.letter, [{ transform: "translateY(-58%)" }, { transform: "translateY(0)" }], 300);
  await animate(env.flap, [{ transform: "rotateX(180deg)" }, { transform: "rotateX(90deg)" }], 130, { easing: "ease-in" });
  env.root.classList.remove("open");
  await animate(env.flap, [{ transform: "rotateX(90deg)" }, { transform: "rotateX(0)" }], 150, { easing: "ease-out" });
  await animate(env.seal, [
    { opacity: 0, transform: "scale(1.9)" },
    { opacity: 1, transform: "scale(.93)", offset: 0.7 },
    { opacity: 1, transform: "scale(1)" },
  ], 360, { easing: "ease-in" });
  navigator.vibrate?.(30);
  env.root.classList.add("pressed"); // l'encre se diffuse autour du sceau
  goldDust(env.root);
  await wait(350);
}

/** Une poussière d'or, rare et lente, qui retombe une seule fois. */
function goldDust(root) {
  if (calm()) return;
  const dust = h("span", { className: "dust" });
  const between = (a, b) => a + Math.random() * (b - a);
  for (let i = 0; i < 26; i++) {
    const mote = h("i");
    const size = between(2, 5);
    for (const [key, value] of Object.entries({
      "--x": `${between(-190, 190)}px`, "--up": `${between(-150, -30)}px`, "--down": `${between(60, 230)}px`,
      "--size": `${size}px`, "--time": `${between(2.2, 4.2)}s`, "--late": `${between(0, 0.5)}s`,
    })) mote.style.setProperty(key, value);
    dust.append(mote);
  }
  root.append(dust);
  setTimeout(() => dust.remove(), 5000);
}
