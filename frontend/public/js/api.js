/* Appels au serveur. Toute erreur devient un ApiError avec une phrase lisible. */
export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.status = status;
  }
}

function firstMessage(body) {
  if (typeof body === "string") return body;
  if (Array.isArray(body)) return firstMessage(body[0]);
  if (body && typeof body === "object") return firstMessage(Object.values(body)[0]);
  return "";
}

async function call(path, { timeout = 20000, ...options } = {}) {
  let response;
  try {
    response = await fetch(`/api/capsules/${path}`, { ...options, signal: AbortSignal.timeout(timeout) });
  } catch {
    throw new ApiError("Le réseau nous a lâchés en route. Rien n’est perdu, réessayez quand il revient.");
  }
  const body = await response.json().catch(() => null);
  if (response.ok) return body;
  if (response.status === 429) {
    throw new ApiError("Beaucoup de monde écrit depuis cette connexion. Laissez passer quelques minutes, puis réessayez.", 429);
  }
  const known = response.status < 500 && firstMessage(body);
  throw new ApiError(known || "Nous avons eu un moment d’absence. Réessayez dans un instant.", response.status);
}

const at = (token) => encodeURIComponent(token);

export const createCapsule = (data) => call("", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
});
export const getCapsule = (token) => call(`${at(token)}/`);
export const getReveal = (token) => call(`${at(token)}/reveal/`);
// Fait partir les e-mails d’ouverture. Sans attendre la réponse : la lecture passe avant.
export const announce = (token) => {
  fetch(`/api/capsules/${at(token)}/announce/`, { method: "POST", keepalive: true }).catch(() => {});
};
// Une photo sur un réseau lent peut prendre du temps : on patiente deux minutes.
export const sendLetter = (token, form) => call(`${at(token)}/contributions/`, {
  method: "POST", body: form, timeout: 120000,
});
