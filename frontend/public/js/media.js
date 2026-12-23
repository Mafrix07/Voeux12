/* Photo allégée et voix enregistrée, sur l’appareil, avant tout envoi. */
const MAX_SIDE = 1600;
const TARGET_BYTES = 450 * 1024;
export const MAX_SECONDS = 60;

async function decode(file) {
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      img.src = url;
      await img.decode();
      return img;
    } finally {
      URL.revokeObjectURL(url);
    }
  }
}

/** Réduit une photo à 1600 px et environ 450 Ko, assez pour un réseau 3G. */
export async function compressPhoto(file) {
  let source;
  try {
    source = await decode(file);
  } catch {
    throw new Error("Cette image n’a pas pu être lue. Essayez une photo JPEG ou PNG.");
  }
  const width = source.naturalWidth || source.width;
  const height = source.naturalHeight || source.height;
  let blob;
  for (const [side, quality] of [[MAX_SIDE, 0.8], [MAX_SIDE, 0.65], [1200, 0.6], [900, 0.55]]) {
    const scale = Math.min(1, side / Math.max(width, height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff"; // un PNG transparent deviendrait noir en JPEG
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(source, 0, 0, canvas.width, canvas.height);
    blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
    if (blob && blob.size <= TARGET_BYTES) break;
  }
  source.close?.();
  if (!blob) throw new Error("Cette photo est trop grande pour cet appareil. Essayez-en une autre.");
  return blob;
}

export const canRecord = () => Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);

/** Démarre l’enregistrement. `onTick(secondes)` à chaque instant ; la promesse
    `result` se résout à l’arrêt, au plus tard à 60 secondes. */
export async function recordVoice(onTick) {
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    throw new Error("Le micro n’est pas accessible. Autorisez-le dans les réglages du navigateur, puis réessayez.");
  }
  // MP4/AAC d’abord : c’est le format lu par tous les téléphones.
  const mimeType = ["audio/mp4;codecs=mp4a.40.2", "audio/webm;codecs=opus", "audio/mp4", "audio/ogg"]
    .find((type) => MediaRecorder.isTypeSupported(type));
  const recorder = new MediaRecorder(stream, { ...(mimeType && { mimeType }), audioBitsPerSecond: 48000 });
  const chunks = [];
  const started = performance.now();
  const elapsed = () => (performance.now() - started) / 1000;
  const stop = () => { if (recorder.state !== "inactive") recorder.stop(); };
  const timer = setInterval(() => {
    onTick(Math.min(elapsed(), MAX_SECONDS));
    if (elapsed() >= MAX_SECONDS) stop();
  }, 200);
  const result = new Promise((resolve, reject) => {
    recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
    recorder.onerror = () => reject(new Error("L’enregistrement s’est interrompu. Réessayez."));
    recorder.onstop = () => {
      clearInterval(timer);
      stream.getTracks().forEach((track) => track.stop());
      const duration = Math.min(MAX_SECONDS, Math.max(1, Math.round(elapsed())));
      const blob = new Blob(chunks, { type: recorder.mimeType });
      if (blob.size) resolve({ blob, duration });
      else reject(new Error("Rien n’a été enregistré. Réessayez."));
    };
  });
  recorder.start();
  return { stop, result };
}
