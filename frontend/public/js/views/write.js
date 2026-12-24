import { sendLetter } from "../api.js";
import { envelope, sealEnvelope } from "../envelope.js";
import { audioPlayer } from "../letter.js";
import { canRecord, compressPhoto, recordVoice } from "../media.js";
import { clearDraft, getDraft, getMe, remember, setDraft, setMe } from "../store.js";
import { animate, checkFields, forWhom, formatDate, formatHour, formatTime, h, isToday, openingMoment, plural, showError, template, whenOpens } from "../ui.js";
import { lantern } from "../scene.js";
import { go, setNight, show } from "../app.js";

const MAX_ANSWER = 10000; // le même nombre que sur le serveur
const STEPS = ["invite", "q1", "q2", "q3", "media", "sign"];
// L'année passe derrière la page pendant qu'on écrit.
const SKY = { invite: "ete", q1: "automne", q2: "ete", q3: "printemps", media: "automne", sign: "hiver" };

export function writeView(capsule, { start = "invite" } = {}) {
  const t = template("t-write");
  const form = t.one("form");
  const error = t.one(".error");
  const { q1, q2, q3, name, email, website } = form.elements;
  const answers = [q1, q2, q3];
  const media = { photo: null, audio: null };
  const urls = new Set();
  const preview = (blob) => {
    const url = URL.createObjectURL(blob);
    urls.add(url);
    return url;
  };
  const opens = whenOpens(capsule.unlock_at);
  const sealLabel = `Sceller ma lettre ${opens.startsWith("dans") ? `pour ${opens}`
    : isToday(capsule.unlock_at) ? `jusqu’à ${formatHour(capsule.unlock_at)}` : `jusqu’au ${formatDate(capsule.unlock_at)}`}`;
  let step = start;
  let recording = null;
  let busy = false;

  t.text({ creator: capsule.creator_name, title: capsule.title, intro: capsule.intro, opening: openingMoment(capsule.unlock_at) });
  const who = forWhom(capsule);
  t.text({
    welcome: who ? `${capsule.creator_name} prépare une surprise pour ${who}.` : `${capsule.creator_name} a pensé à vous.`,
    "for-whom": who ? `pour ${who}, ` : "",
  });
  if (who) {
    t.text({
      "q1-ask": `Ce que je n’ai jamais pris le temps de dire à ${who}`,
      "q1-help": "Un merci, un pardon, une admiration jamais avouée. C’est le moment, personne ne lira avant.",
      "q2-ask": `Un souvenir avec ${who} que je garde précieusement`,
      "q2-help": "Un lieu, une odeur, une phrase. Les petits détails sont ceux qui touchent le plus.",
      "q3-ask": "Mes vœux pour le jour où ces mots seront lus",
      "q3-help": "Imaginez ce jour-là. Que voudriez-vous lui souhaiter ?",
    });
  }
  t.when("intro").hidden = !capsule.intro;
  t.link("vault").href = `/?c=${capsule.token}#coffre`;

  // Le brouillon survit à un rechargement ou à un appel reçu en pleine phrase.
  const me = getMe();
  const draft = getDraft(capsule.token);
  // Un texte collé trop long n’est jamais coupé en silence : on le dit, et on attend.
  const excess = (field) => field.value.length - MAX_ANSWER;
  const tooLong = (field) => `Cette réponse dépasse la place prévue de ${plural(excess(field), "caractère", "caractères")}. Raccourcissez-la un peu.`;
  answers.forEach((field) => {
    field.value = draft[field.name] || "";
    const room = h("p", { className: "help", hidden: true });
    room.setAttribute("aria-live", "polite");
    field.after(room);
    const measure = () => {
      const left = -excess(field);
      room.hidden = left > 500;
      room.textContent = left < 0 ? `${plural(-left, "caractère", "caractères")} de trop.` : `Il vous reste ${plural(left, "caractère", "caractères")}.`;
    };
    measure();
    field.addEventListener("input", () => {
      measure();
      showError(error, "");
      setDraft(capsule.token, Object.fromEntries(answers.map((f) => [f.name, f.value])));
    });
  });
  name.value = me.name || "";
  email.value = me.email || "";

  function render(focus = true) {
    t.all(".step").forEach((el) => { el.hidden = el.dataset.step !== step; });
    t.one(".step-nav").hidden = step === "invite";
    showError(error, "");
    label();
    setNight(false, SKY[step]);
    if (!focus) return;
    scrollTo(0, 0);
    const current = t.one(`.step[data-step="${step}"]`);
    current.querySelector("textarea, h1, h2").focus({ preventScroll: true });
  }
  function label() {
    const field = form.elements[step];
    t.button("go").textContent = step === "sign" ? sealLabel
      : answers.includes(field) && !field.value.trim() ? "Passer cette question"
        : step === "media" && !media.photo && !media.audio ? "Continuer sans souvenir"
          : "Continuer";
  }
  form.addEventListener("input", label);
  const move = (by) => {
    recording?.stop();
    step = STEPS[STEPS.indexOf(step) + by];
    render();
  };
  t.button("next").addEventListener("click", () => move(1));
  t.button("back").addEventListener("click", () => move(-1));

  // --- Photo ---
  const photoInput = t.button("photo");
  function setPhoto(blob) {
    media.photo = blob;
    t.slot("photo").replaceChildren(...(blob
      ? [h("img", { src: preview(blob), alt: "Aperçu de votre photo", className: "thumb" })] : []));
    t.text({ "photo-label": blob ? "Changer de photo" : "Choisir une photo" });
    t.button("photo-del").hidden = !blob;
    label();
  }
  photoInput.addEventListener("change", async () => {
    const [file] = photoInput.files;
    photoInput.value = "";
    if (!file) return;
    showError(error, "");
    t.text({ "photo-label": "On allège votre photo…" });
    try {
      setPhoto(await compressPhoto(file));
    } catch (problem) {
      setPhoto(media.photo);
      showError(error, problem.message);
    }
  });
  t.button("photo-del").addEventListener("click", () => setPhoto(null));

  // --- Voix ---
  const rec = t.button("rec");
  function setAudio(audio) {
    media.audio = audio;
    t.slot("audio").replaceChildren(...(audio ? [audioPlayer(preview(audio.blob), audio.duration)] : []));
    rec.hidden = Boolean(audio);
    t.button("audio-del").hidden = !audio;
    label();
  }
  t.one('[data-m="audio"]').hidden = !canRecord();
  rec.addEventListener("click", async () => {
    if (recording) return recording.stop();
    showError(error, "");
    rec.disabled = true;
    try {
      recording = await recordVoice((s) => { rec.textContent = `Arrêter, ${formatTime(s)} sur 1:00`; });
      rec.disabled = false;
      rec.classList.add("live");
      setAudio(await recording.result);
    } catch (problem) {
      showError(error, problem.message);
    } finally {
      recording = null;
      rec.disabled = false;
      rec.classList.remove("live");
      rec.textContent = "Enregistrer ma voix";
    }
    return undefined;
  });
  t.button("audio-del").addEventListener("click", () => setAudio(null));

  // --- Continuer ou sceller ---
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy) return;
    if (step === "invite") { move(1); return; }
    const long = answers.find((f) => excess(f) > 0);
    if (long && (long.name === step || step === "sign")) {
      step = long.name;
      render();
      showError(error, tooLong(long));
      return;
    }
    if (step !== "sign") {
      // Laisser l’enregistrement en cours se terminer avant de tourner la page.
      if (recording) {
        const { stop, result } = recording;
        stop();
        await result.catch(() => {});
      }
      if (step === "q3" && !answers.some((f) => f.value.trim())) {
        showError(error, "Votre lettre est encore vide. Répondez à une question au moins, même en quelques mots.");
        return;
      }
      move(1);
      return;
    }
    if (!checkFields([name, email], error)) return;
    if (!answers.some((f) => f.value.trim())) {
      showError(error, "Votre lettre est encore vide. Revenez en arrière pour répondre à une question au moins.");
      return;
    }
    const data = new FormData();
    for (const field of [...answers, name, email, website]) data.append(field.name, field.value);
    if (media.photo) data.append("photo", media.photo, "photo.jpg");
    if (media.audio) {
      data.append("audio", media.audio.blob, "voix");
      data.append("audio_duration", media.audio.duration);
    }
    const button = t.button("go");
    busy = button.disabled = true;
    button.textContent = "On plie votre lettre…";
    try {
      const { name: signed } = await sendLetter(capsule.token, data);
      setMe({ name: name.value.trim(), email: email.value.trim() });
      clearDraft(capsule.token);
      remember(capsule, { sealed: true });
      sealing(capsule, signed);
    } catch (problem) {
      busy = button.disabled = false;
      label();
      showError(error, problem.message);
    }
  });

  show(t.root, {
    title: capsule.title,
    onLeave() {
      recording?.stop();
      urls.forEach((url) => URL.revokeObjectURL(url));
    },
  });
  render(step !== "invite");
}

/** Le moment du sceau. */
async function sealing(capsule, name) {
  const t = template("t-sealing");
  const env = envelope({ tag: "div", tone: capsule.members.length });
  const text = t.one(".sealed-text");
  const who = forWhom(capsule);
  const when = whenOpens(capsule.unlock_at);
  t.text({
    farewell: who
      ? `${who} ${capsule.recipients.length > 1 ? "découvriront" : "découvrira"} vos mots ${when}. Gardez bien le secret, ${name}.`
      : `Rendez-vous ${when}, ${name}. D’ici là, vivez.`,
  });
  t.slot("env").append(env.root);
  env.root.style.opacity = 0;
  text.style.visibility = "hidden";
  t.button("done").addEventListener("click", () => go(`/?c=${capsule.token}#coffre`));
  show(t.root, { night: true, title: "Lettre scellée" });
  await sealEnvelope(env, t.one(".fold"));
  // La lettre devient une lanterne de plus dans le ciel de la capsule.
  const light = lantern(name, capsule.members.length);
  env.root.append(light);
  animate(light, [{ opacity: 0, translate: "0 5rem", scale: ".4" }, { opacity: 1, translate: "0 0", scale: "1" }], 2200);
  text.style.visibility = "";
  t.one("h1").focus({ preventScroll: true });
  animate(text, [{ opacity: 0, transform: "translateY(12px)" }, { opacity: 1, transform: "none" }], 700);
}
