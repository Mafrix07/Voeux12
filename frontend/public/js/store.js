/* Mémoire de cet appareil : les capsules connues et les brouillons.
   Le brouillon vit dans sessionStorage et disparaît une fois la lettre scellée. */
const KEY = "voeux12:capsules";

function read(storage, key, fallback) {
  try { return JSON.parse(storage.getItem(key)) ?? fallback; } catch { return fallback; }
}
function write(storage, key, value) {
  try { storage.setItem(key, JSON.stringify(value)); } catch { /* navigation privée : tant pis */ }
}

export const capsules = () => read(localStorage, KEY, []);
export const isSealed = (token) => capsules().some((c) => c.token === token && c.sealed);

export function remember({ token, title, unlock_at }, extra = {}) {
  const all = capsules();
  const known = all.find((c) => c.token === token) || {};
  write(localStorage, KEY, [
    { ...known, token, title, unlock_at, ...extra },
    ...all.filter((c) => c.token !== token),
  ].slice(0, 50));
}

export const getDraft = (token) => read(sessionStorage, `voeux12:draft:${token}`, {});
export const setDraft = (token, draft) => write(sessionStorage, `voeux12:draft:${token}`, draft);
export function clearDraft(token) {
  try { sessionStorage.removeItem(`voeux12:draft:${token}`); } catch { /* rien à effacer */ }
}

export const getMe = () => read(localStorage, "voeux12:me", {});
export const setMe = (me) => write(localStorage, "voeux12:me", me);
