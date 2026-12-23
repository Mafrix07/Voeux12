import { hourglass } from "../hourglass.js";
import { lantern } from "../scene.js";
import { isSealed } from "../store.js";
import { avatar, calm, forWhom, formatDate, h, openingMoment, plural, shareBlock, template } from "../ui.js";
import { route, show } from "../app.js";

const MINUTE = 60000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** Un temps qui respire : des jours d’abord, des secondes seulement à la fin. */
function remaining(ms) {
  const days = Math.floor(ms / DAY);
  const hours = Math.floor((ms % DAY) / HOUR);
  const minutes = Math.floor((ms % HOUR) / MINUTE);
  const H = plural(hours, "heure", "heures");
  const M = plural(minutes, "minute", "minutes");
  if (days) return [plural(days, "jour", "jours"), hours ? `Et ${H}, ${M}.` : `Et ${M}.`];
  if (hours) return [H, `Et ${M}.`];
  if (minutes) return [M, "Vous y êtes presque."];
  return [plural(Math.max(0, Math.ceil(ms / 1000)), "seconde", "secondes"), "Retenez votre souffle."];
}

function presence(n, who) {
  if (!n) return "Il faut bien quelqu’un pour écrire la première lettre.";
  if (who) return n === 1 ? `Une lettre attend déjà ${who}.` : `${n} lettres attendent déjà ${who}.`;
  return n === 1 ? "Un proche a déjà confié un bout de son année."
    : `${n} proches ont déjà confié un bout de leur année.`;
}

function whispers({ members, creator_name: creator }) {
  const n = members.length;
  const count = n === 0 ? "La première lettre sera peut-être la vôtre."
    : n === 1 ? "Un cœur a déjà scellé son année."
      : `${n} cœurs ont déjà scellé leur année.`;
  return [
    "Le temps s’arrête ici. Il n’y a rien à faire d’autre que vivre.",
    count,
    "Ce que vous avez écrit ne vieillit pas. Vous, un peu.",
    n > 1 ? "Vous attendez ensemble, chacun de votre côté." : `${creator} attend ce jour avec impatience.`,
  ];
}

export function vaultView(capsule) {
  const t = template("t-vault");
  const { members } = capsule;
  const who = forWhom(capsule);
  const start = new Date(capsule.created_at).getTime();
  const end = new Date(capsule.unlock_at).getTime();
  // L’heure du serveur fait foi, même si le téléphone est mal réglé.
  const offset = new Date(capsule.server_now).getTime() - Date.now();

  t.text({
    title: capsule.title, intro: capsule.intro, creator: capsule.creator_name, opening: openingMoment(capsule.unlock_at),
    "members-title": presence(members.length, who),
    ...(who && { who, before: "avant l’ouverture." }),
  });
  t.when("gift").hidden = !who;
  t.when("intro").hidden = !capsule.intro;
  t.when("join").hidden = isSealed(capsule.token);
  t.link("write").href = `/?c=${capsule.token}#ecrire`;
  t.slot("members").replaceChildren(...members.map((m, i) => {
    const seal = h("span", { className: "badge" });
    seal.innerHTML = '<svg viewBox="0 0 100 100" aria-hidden="true"><use href="#wax"/></svg>';
    seal.append("Scellé");
    return h("li", {}, avatar(m.name, i),
      h("span", { className: "who" }, h("strong", { textContent: m.name }),
        h("time", { dateTime: m.sealed_at, textContent: `le ${formatDate(m.sealed_at)}` })), seal);
  }));
  // Dix lanternes au plus autour du sablier, la liste montre tout le monde.
  t.slot("lanterns").append(...members.slice(-10).map((m, i, shown) => lantern(m.name, members.length - shown.length + i)));
  t.slot("share").append(shareBlock(capsule));

  let shown = "";
  function tick() {
    const now = Date.now() + offset;
    if (now >= end) {
      clearInterval(clock);
      setTimeout(route, 800);
      return;
    }
    const [big, small] = remaining(end - now);
    if (big + small === shown) return;
    shown = big + small;
    t.text({ big, small });
    t.slot("glass").replaceChildren(hourglass((now - start) / (end - start)));
  }
  const clock = setInterval(tick, 1000);
  tick();

  // Les phrases défilent une fois, puis le silence revient.
  const phrases = whispers(capsule);
  const line = t.one('[data-t="whisper"]');
  let index = 0;
  line.textContent = phrases[0];
  const whisper = calm() ? 0 : setInterval(() => {
    line.classList.add("away");
    setTimeout(() => {
      line.textContent = phrases[++index];
      line.classList.remove("away");
    }, 700);
    if (index + 2 >= phrases.length) clearInterval(whisper);
  }, 7000);

  show(t.root, {
    night: true,
    title: capsule.title,
    onLeave() {
      clearInterval(clock);
      clearInterval(whisper);
    },
  });
}
