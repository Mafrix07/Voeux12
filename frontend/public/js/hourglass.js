/* Le sablier du logo, vivant : le sable descend au rythme de l’année et
   l’anneau compte douze parts, qui se dorent une à une. */
const GLASS = "M625 569.5C625 560.3 624.6 556 623.4 552.9C621.4 548.1 615 543 610.8 543C608 543 608 543 608 549.3C608 554.4 608.3 555.7 610 556.8C611.6 557.8 612 559.1 612 563.5L612 569L505.5 569L399 569L399 575.5L399 582L512 582L625 582L625 569.5ZM429.8 529.2C432.9 494.8 442 477.6 472.6 448.3C491.3 430.4 493.7 427.3 495.6 419.3C498.8 405.6 496.2 401.2 470.5 375.5C448.2 353.2 443.6 347.1 437.6 332C432.5 319 429 301.4 429 288.2L429 284L512 284L595 284L595 287C595 294.3 592.7 310.2 590.4 318.9C584.6 341 575.3 354.9 550 379.1C528.3 399.8 524.3 407.4 528.3 420C529.5 423.5 529.8 423.9 529.9 421.9C530.1 416.6 534.9 409.2 541.6 404C554 394.2 581.3 366.1 587.5 356.7C600.4 337.1 605.4 319.8 607.2 290C608.1 272.9 608.5 270.3 610.1 269.2C611.6 268.2 612 266.6 612 262.4L612 257L512 257L412 257L412 262.4C412 266.6 412.4 268.2 413.8 269.2C415.4 270.3 415.8 272.6 416.4 286.2C418.4 332.4 427.6 351.9 463.7 387.1C490.8 413.3 490.8 412.7 463.8 438.9C429.2 472.6 419.6 491.9 416.5 533.2L415.9 541.9L420.2 542.3C422.6 542.5 425.4 542.7 426.5 542.8C428.4 543 428.7 542.1 429.8 529.2Z";
const GOLD = "M412 563.7C412 560.8 412.5 557.9 413.2 557.2C414.1 556.3 437.3 556 511.4 556L608.3 556L607.7 539.2C606 494.6 596.3 474 560.2 438.9C539.6 418.8 538.6 417.2 541.3 408.1L542.8 403L539 406C532.2 411.4 528.4 421.8 531.1 427.3C531.7 428.5 540.9 438.1 551.5 448.5C577.2 473.9 584.9 485.7 591 509.7C593 517.4 595.5 540.4 594.5 542C594.1 542.6 560.6 542.9 502.7 542.8C400.8 542.6 408.1 542.1 402.3 549.7C399.9 552.8 399.4 554.4 399.1 561.2L398.8 569L405.4 569L412 569L412 563.7ZM416 277.2C416 271.6 415.7 270.3 414 269.2C412.4 268.2 412 266.9 412 262.5L412 257L512 257L612 257L612 262.5C612 266.9 611.6 268.2 610 269.2C608.3 270.3 608 271.6 608 277.3L608 284L610.8 283.4C622.2 280.6 625 275.4 625 256.9L625 244L512 244L399 244L399 257.1C399 271.1 399.9 274.7 404.5 279C406.5 280.9 412.9 283.8 415.2 284C415.7 284 416 281 416 277.2Z";
// Intérieur des deux ampoules, dans les mêmes coordonnées que le logo.
const TOP = "M435 290H589C586 335 566 356 545 376 527 393 517 399 517 415H507C507 399 497 393 479 376 458 356 438 335 435 290Z";
const BOTTOM = "M507 415H517V440C517 462 524 468 545 482 570 498 583 512 588 536H436C441 512 454 498 479 482 500 468 507 462 507 440Z";

/** Douze arcs autour d’un centre ; `done` en est le nombre écoulé (0 à 12). */
function arcs(cx, cy, r, width, done) {
  const point = (a) => `${(cx + r * Math.sin(a)).toFixed(1)} ${(cy - r * Math.cos(a)).toFixed(1)}`;
  const step = Math.PI / 6;
  const gap = 0.055;
  let out = "";
  for (let i = 0; i < 12; i++) {
    const from = i * step + gap;
    const full = step - 2 * gap;
    const arc = (length) => `M${point(from)}A${r} ${r} 0 0 1 ${point(from + length)}`;
    const part = Math.min(Math.max(done - i, 0), 1);
    out += `<path class="arc" stroke-width="${width}" d="${arc(full)}"/>`;
    if (part > 0.02) out += `<path class="arc done" stroke-width="${width}" d="${arc(full * part)}"/>`;
  }
  return out;
}

function svg(viewBox, className, content) {
  const box = document.createElement("div");
  box.innerHTML = `<svg class="${className}" viewBox="${viewBox}" aria-hidden="true">${content}</svg>`;
  return box.firstElementChild;
}

/** `progress` va de 0 (tout juste scellé) à 1 (ouvert). */
export function hourglass(progress) {
  const p = Math.min(Math.max(progress, 0), 1);
  const topLevel = 306 + 94 * Math.pow(p, 1.6); // le haut, plus large, baisse d’abord lentement
  const bottomLevel = 531 - 74 * Math.pow(p, 0.8);
  const id = `hg${Math.random().toString(36).slice(2)}`;
  const bend = 5;
  return svg("246 149 532 532", "hourglass", `
    <defs>
      <clipPath id="${id}t"><path d="M420 ${topLevel - bend}Q466 ${topLevel - 2 * bend} 512 ${topLevel}T604 ${topLevel - bend}V430H420Z"/></clipPath>
      <clipPath id="${id}b"><path d="M420 545V${bottomLevel + 22}Q470 ${bottomLevel + 18} 512 ${bottomLevel}Q554 ${bottomLevel + 18} 604 ${bottomLevel + 22}V545Z"/></clipPath>
    </defs>
    ${arcs(512, 413, 245, 20, p * 12)}
    <path class="sand" clip-path="url(#${id}t)" d="${TOP}"/>
    <path class="sand" clip-path="url(#${id}b)" d="${BOTTOM}"/>
    ${p < 1 ? `<path class="stream" d="M512 408V531"/>` : ""}
    <path class="frame" fill-rule="evenodd" d="${GLASS}"/>
    <path class="sand" fill-rule="evenodd" d="${GOLD}"/>`);
}
