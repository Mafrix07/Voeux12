import { createCapsule } from "../api.js";
import { getMe, remember, setMe } from "../store.js";
import { checkFields, forWhom, isToday, openingMoment, shareBlock, showError, template } from "../ui.js";
import { show } from "../app.js";

const OPENING_TIME = "09:00"; // une heure douce, dans le fuseau de la personne qui crée
const MINUTE = 60000;
const LEAD = 2 * MINUTE; // le même délai minimum que le serveur

const pad = (n) => String(n).padStart(2, "0");
const toInput = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

function shifted({ years = 0, days = 0 }) {
  const now = new Date();
  const date = new Date(now.getFullYear() + years, now.getMonth(), now.getDate() + days);
  // Le 29 février n’existe pas l’année suivante : on garde le 28.
  if (years && date.getMonth() !== now.getMonth()) date.setDate(0);
  return toInput(date);
}

function openingAt(day, hour) {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(y, m - 1, d, ...hour.split(":").map(Number));
}

const MAX_RECIPIENTS = 5;
const WORDS = {
  group: {
    hints: ["Promo 2026", "Les 5 inséparables", "Nos 1 an"],
    label: "Un mot pour les accueillir",
    help: "Ils le liront avant d’écrire. Dites-leur pourquoi vous avez pensé à eux.",
  },
  gift: {
    hints: ["Pour tes 30 ans", "Merci, Maman", "Le jour de ton diplôme"],
    label: "Un mot pour ceux qui écriront avec vous",
    help: "Utile si vous préparez la surprise à plusieurs. Sinon, laissez vide.",
  },
};

export function createView({ gift = false } = {}) {
  const t = template("t-create");
  const form = t.one("form");
  const { title, intro, date, time, creator_name: name, creator_email: email, website } = form.elements;
  const error = t.one(".error");
  const me = getMe();
  name.value = me.name || "";
  email.value = me.email || "";
  title.value = history.state?.title || "";
  date.min = shifted({});
  date.max = shifted({ years: 10 });
  date.value = shifted({ years: 1 });
  time.value = OPENING_TIME;

  const opening = () => openingAt(date.value, time.value);
  const tooSoon = () => Boolean(date.value && time.value) && opening() < Date.now() + LEAD;
  function describeOpening() {
    const late = tooSoon();
    time.setCustomValidity(late ? "Cette heure est déjà passée, ou presque. Choisissez-en une un peu plus tard." : "");
    t.one("#s-date").textContent = !date.value || !time.value ? ""
      : late ? time.validationMessage
        : `La capsule s’ouvrira ${openingMoment(opening())}.${isToday(opening()) ? " Les lettres devront être écrites avant." : ""}`;
  }
  describeOpening();
  time.addEventListener("input", describeOpening);
  date.addEventListener("input", () => {
    // Aujourd’hui, 9 h est souvent passé : on propose un quart d’heure plus tard.
    if (tooSoon()) {
      const soon = new Date(Date.now() + 15 * MINUTE);
      if (isToday(soon) && isToday(opening())) time.value = `${pad(soon.getHours())}:${pad(soon.getMinutes())}`;
    }
    describeOpening();
  });
  t.all(".hint").forEach((hint) => hint.addEventListener("click", () => {
    title.value = hint.textContent;
    title.focus();
  }));

  // --- À ouvrir ensemble, ou à offrir ---
  const people = t.slot("recipients");
  const rows = () => [...people.children];
  const isGift = () => form.elements.kind.value === "gift";
  function refresh() {
    const words = WORDS[isGift() ? "gift" : "group"];
    t.when("recipients").hidden = !isGift();
    if (isGift() && !rows().length) addPerson();
    t.all(".hint").forEach((hint, i) => { hint.textContent = words.hints[i]; });
    t.text({ "intro-label": words.label, "intro-help": words.help });
    t.button("add").hidden = rows().length >= MAX_RECIPIENTS;
    rows().forEach((row) => { row.querySelector("[data-b=remove]").hidden = rows().length < 2; });
  }
  function addPerson() {
    const person = template("t-recipient");
    person.button("remove").addEventListener("click", () => {
      person.root.remove();
      refresh();
      t.button("add").focus();
    });
    people.append(person.root);
    return person.root;
  }
  t.button("add").addEventListener("click", () => {
    const row = addPerson();
    refresh();
    row.querySelector("input").focus();
  });
  form.elements.kind.forEach((radio) => radio.addEventListener("change", refresh));
  form.elements.kind.value = gift ? "gift" : "group";
  refresh();

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    describeOpening(); // le temps a passé depuis la saisie
    if (!checkFields([...(isGift() ? people.querySelectorAll("input") : []), title, date, time, name, email], error)) return;
    const button = t.one("[type=submit]");
    button.disabled = true;
    button.textContent = "On prépare la capsule…";
    try {
      const capsule = await createCapsule({
        title: title.value, intro: intro.value, unlock_at: opening().toISOString(),
        time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone || "", // pour les dates des e-mails
        creator_name: name.value, creator_email: email.value,
        recipients: isGift() ? rows().map((row) => {
          const [who, where] = row.querySelectorAll("input");
          return { name: who.value, email: where.value };
        }) : [],
        website: website.value,
      });
      setMe({ name: name.value.trim(), email: email.value.trim() });
      remember(capsule);
      created(capsule);
    } catch (problem) {
      showError(error, problem.message);
      button.disabled = false;
      button.textContent = "Créer la capsule";
    }
  });
  show(t.root, { season: "printemps", title: "Créer une capsule" });
}

function created(capsule) {
  const t = template("t-created");
  const url = `/?c=${capsule.token}`;
  const who = forWhom(capsule);
  t.text({ title: capsule.title, opening: openingMoment(capsule.unlock_at), who });
  t.when(who ? "group" : "gift").hidden = true;
  if (who) t.text({ ready: "est prête.", "will-get": capsule.recipients.length > 1 ? "recevront" : "recevra" });
  t.slot("share").append(shareBlock(capsule));
  t.link("write").href = `${url}#ecrire`;
  t.link("vault").href = `${url}#coffre`;
  // Recharger la page ramène à la capsule, pas à un formulaire vide.
  history.replaceState(null, "", `${url}#coffre`);
  show(t.root, { season: "ete", title: capsule.title });
}
