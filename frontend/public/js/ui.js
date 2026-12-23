/* Petits outils d’interface. Tout texte venu des utilisateurs passe par
   textContent : rien n’est jamais interprété comme du HTML. */
export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
export const wait = (ms) => new Promise((resolve) => setTimeout(resolve, calm() ? 0 : ms));

export function h(tag, props = {}, ...children) {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...children.filter((c) => c != null));
  return el;
}

/** Clone un <template> et renvoie de quoi le remplir. */
export function template(id) {
  const root = document.getElementById(id).content.firstElementChild.cloneNode(true);
  const one = (selector) => root.querySelector(selector);
  return {
    root,
    one,
    all: (selector) => [...root.querySelectorAll(selector)],
    text(values) {
      for (const [key, value] of Object.entries(values)) {
        root.querySelectorAll(`[data-t="${key}"]`).forEach((el) => { el.textContent = value; });
      }
    },
    slot: (name) => one(`[data-slot="${name}"]`),
    button: (name) => one(`[data-b="${name}"]`),
    link: (name) => one(`[data-a="${name}"]`),
    when: (name) => one(`[data-w="${name}"]`),
  };
}

/** Anime puis fige l’état final. Sans mouvement si la personne le préfère. */
export async function animate(el, frames, duration, options = {}) {
  const animation = el.animate(frames, {
    duration: calm() ? 1 : duration, easing: "cubic-bezier(.3,.1,.2,1)", fill: "forwards", ...options,
  });
  await animation.finished.catch(() => {});
}

const dateFormat = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long", year: "numeric" });
export const formatDate = (value) => dateFormat.format(new Date(value)).replace(/^1 /, "1er ");
/** « 9 h » ou « 14 h 35 » */
export function formatHour(value) {
  const d = new Date(value);
  return `${d.getHours()} h${d.getMinutes() ? ` ${String(d.getMinutes()).padStart(2, "0")}` : ""}`;
}
export const formatMoment = (value) => `${formatDate(value)} à ${formatHour(value)}`;
export const isToday = (value) => new Date(value).toDateString() === new Date().toDateString();
/** « aujourd’hui à 14 h 35 » ou « le 23 décembre 2026 à 9 h » */
export const openingMoment = (value) => (isToday(value) ? `aujourd’hui à ${formatHour(value)}` : `le ${formatMoment(value)}`);
/** « dans 12 mois » quand c'est bien un an, sinon le moment exact. */
export function whenOpens(value) {
  const days = (new Date(value) - Date.now()) / 86400000;
  return Math.abs(days - 365) < 5 ? "dans 12 mois" : openingMoment(value);
}
export const formatTime = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
export const plural = (n, one, many) => `${n} ${n > 1 ? many : one}`;

const names = new Intl.ListFormat("fr", { type: "conjunction" });
/** « Maman et Papa » pour une capsule offerte, une chaîne vide sinon. */
export const forWhom = (capsule) => names.format(capsule.recipients || []);

/** Pastille d’initiales ; la teinte suit l'ordre d'arrivée dans la capsule. */
export function avatar(name, index) {
  const initials = name.split(/[\s-]+/).filter(Boolean).slice(0, 2).map((w) => [...w][0]).join("");
  const el = h("span", { className: `avatar a${index % 5}`, textContent: initials.toUpperCase() });
  el.setAttribute("aria-hidden", "true");
  return el;
}

let toastTimer;
export function toast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("on"), 3500);
}

export function showError(el, message) {
  el.textContent = message;
  el.hidden = !message;
}

/** Signale le premier champ invalide avec une phrase utile. */
export function checkFields(fields, errorEl) {
  for (const field of fields) {
    const empty = field.required && !field.value.trim();
    field.removeAttribute("aria-invalid");
    if (!empty && field.checkValidity()) continue;
    field.setAttribute("aria-invalid", "true");
    field.addEventListener("input", () => {
      field.removeAttribute("aria-invalid");
      showError(errorEl, "");
    }, { once: true });
    const message = empty ? field.dataset.missing
      : field.validity.customError ? field.validationMessage
      : field.type === "email" ? "Cet e-mail semble incomplet. Vérifiez-le, c’est là que nous vous préviendrons."
        : field.type === "date" ? "Choisissez aujourd’hui ou un jour à venir, d’ici dix ans au plus."
          : "Quelque chose cloche ici. Pouvez-vous vérifier ?";
    showError(errorEl, message);
    field.focus();
    return false;
  }
  showError(errorEl, "");
  return true;
}

/** Bloc de partage : lien, copie, partage natif, WhatsApp, SMS. */
export function shareBlock(capsule) {
  const t = template("t-share");
  const url = `${location.origin}/?c=${capsule.token}`;
  const who = forWhom(capsule);
  const text = who ? `On prépare une surprise pour ${who} : des lettres scellées, qui s’ouvriront ${openingMoment(capsule.unlock_at)}. Tu veux écrire la tienne ?` : `J’ai pensé à toi pour « ${capsule.title} ». Chacun écrit une lettre, et on les ouvre tous ensemble ${openingMoment(capsule.unlock_at)}.`;
  const input = t.one("input");
  input.value = url;
  input.addEventListener("focus", () => input.select());
  t.button("copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(url);
      toast("Lien copié.");
    } catch {
      input.focus();
      toast("Le lien est sélectionné, copiez-le à la main.");
    }
  });
  if (navigator.share) {
    t.button("native").hidden = false;
    t.button("native").addEventListener("click", () => {
      navigator.share({ title: capsule.title, text, url }).catch(() => {});
    });
  }
  t.link("whatsapp").href = `https://wa.me/?text=${encodeURIComponent(`${text}\n${url}`)}`;
  // Le message part de la propre boîte de la personne : ses proches la reconnaissent.
  t.link("mail").href = `mailto:?subject=${encodeURIComponent(who ? `Une surprise pour ${who}` : `Une capsule pour nous : ${capsule.title}`)}&body=${encodeURIComponent(`${text}\n\n${url}`)}`;
  t.link("sms").href = `sms:?&body=${encodeURIComponent(`${text}\n${url}`)}`;
  return t.root;
}
