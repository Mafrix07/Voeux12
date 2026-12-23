/* Une lettre ouverte : trois réponses, une photo, une voix. */
import { avatar, formatDate, formatTime, h } from "./ui.js";

const QUESTIONS = [
  ["q1", "Mon plus grand défi, ou ma plus grande peur"],
  ["q2", "Ce dont j’étais le plus fier"],
  ["q3", "Un mot pour nous"],
];

const GIFT_QUESTIONS = [
  ["q1", "Ce que je n’avais jamais pris le temps de dire"],
  ["q2", "Un souvenir que je garde précieusement"],
  ["q3", "Mes vœux pour ce jour"],
];

export function audioPlayer(src, duration) {
  const audio = h("audio", { src, preload: "none" });
  const time = h("span", { className: "player-time", textContent: formatTime(duration || 0) });
  const bar = h("input", { type: "range", min: 0, max: 1000, value: 0, className: "player-bar" });
  bar.setAttribute("aria-label", "Position dans la note vocale");
  const button = h("button", { type: "button", className: "player-btn" });
  // Un enregistrement de navigateur n’indique pas toujours sa durée : on garde la nôtre.
  const total = () => (Number.isFinite(audio.duration) && audio.duration) || duration || 1;
  const refresh = () => {
    button.classList.toggle("playing", !audio.paused);
    button.setAttribute("aria-label", audio.paused ? "Écouter la note vocale" : "Mettre en pause");
  };
  button.addEventListener("click", () => {
    if (!audio.paused) return audio.pause();
    document.querySelectorAll("audio").forEach((other) => other.pause());
    return audio.play().catch(() => { time.textContent = "Lecture impossible ici"; });
  });
  audio.addEventListener("play", refresh);
  audio.addEventListener("pause", refresh);
  audio.addEventListener("timeupdate", () => {
    bar.value = Math.min(1000, (audio.currentTime / total()) * 1000);
    time.textContent = formatTime(audio.currentTime);
  });
  audio.addEventListener("ended", () => {
    bar.value = 0;
    time.textContent = formatTime(total());
  });
  bar.addEventListener("input", () => { audio.currentTime = (bar.value / 1000) * total(); });
  refresh();
  return h("div", { className: "player" }, button, bar, time, audio);
}

export function letter(data, { level = "h1", index = 0, gift = false } = {}) {
  const article = h("article", { className: `letter t${index % 5}` },
    h("header", {}, avatar(data.name, index), h("div", {},
      h(level, { textContent: data.name, tabIndex: -1 }),
      h("p", { className: "letter-date", textContent: `Lettre scellée le ${formatDate(data.sealed_at)}` }))));
  const photo = data.media.find((m) => m.kind === "photo");
  const audio = data.media.find((m) => m.kind === "audio");
  if (photo) {
    article.append(h("figure", { className: "print" },
      h("img", { src: photo.url, alt: `Photo glissée par ${data.name} dans sa lettre`, loading: "lazy" })));
  }
  for (const [key, title] of gift ? GIFT_QUESTIONS : QUESTIONS) {
    if (!data[key]) continue;
    article.append(h("section", {},
      h(level === "h1" ? "h2" : "h3", { textContent: title }),
      h("p", { className: "hand", textContent: data[key] })));
  }
  if (audio) {
    article.append(h("div", { className: "voice" },
      h("p", { textContent: `La voix de ${data.name}, ce jour-là` }), audioPlayer(audio.url, audio.duration)));
  }
  return article;
}
