// The night sky behind a shown figure: dark at the top, a little lighter below, a few stars and, where there is room under the last line, a small sunrise.
import { HORIZON as H, SKY } from './horizon.mjs';

export const DAWN = 64;
const MIDDLE = 0.55;
const hex = (n) => Math.round(n).toString(16).padStart(2, '0');
const mix = (a, b, t) => `#${[1, 3, 5].map((i) => hex(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t)).join('')}`;
// The sky's colour at height y, for a label that has to cut a line without showing a patch.
export const skyAt = (y, height) => (y / height < MIDDLE ? mix(SKY.top, SKY.middle, y / height / MIDDLE) : mix(SKY.middle, SKY.low, (y / height - MIDDLE) / (1 - MIDDLE)));
export const skyCss = `isolation:isolate;background:linear-gradient(180deg,${SKY.top} 0,${SKY.middle} ${MIDDLE * 100}%,${SKY.low} 100%)`;

const stop = (at, c, o = 1) => `<stop offset="${at}" stop-color="${c}" stop-opacity="${o}"/>`;
const svg = (at, w, h, body) => `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" style="position:absolute;left:0;${at}:0;z-index:-1">${body}</svg>`;
// Stars stay at the edges and along the top, where no words are.
const STARS = [[1, 12], [14, 4], [37, 9], [58, 3], [73, 14], [88, 6], [98, 18], [1.2, 160], [98.8, 230], [1, 420], [99, 520], [96, 44], [66, 40]];
const stars = (w) => `<g opacity=".55">${STARS.map(([x, y], i) => `<circle cx="${((x * w) / 100).toFixed(1)}" cy="${y}" r=".9" fill="${i % 2 ? SKY.star : H.ink}"/>`).join('')}</g>`;
const sunrise = (w) => {
  const half = w / 2, rim = DAWN - 16;
  const radial = (id, rx, ry, stops) => `<radialGradient id="${id}" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="1" gradientTransform="translate(${half} ${rim}) scale(${rx} ${ry})">${stops}</radialGradient>`;
  const [core, warm, ember] = SKY.sun;
  return `<defs>${radial('dawn-sun', w * 0.35, 46, stop(0.04, core) + stop(0.16, warm) + stop(0.4, ember, 0.4) + stop(0.78, ember, 0))}${radial('dawn-earth', w * 0.51, 30, SKY.earth.map((c, i) => stop([0, 0.1, 0.27, 0.52, 1][i], c)).join(''))}<filter id="dawn-glow" x="-5%" y="-30%" width="110%" height="160%"><feGaussianBlur stdDeviation="4"/></filter></defs>
<rect width="${w}" height="${DAWN}" fill="url(#dawn-sun)"/><ellipse cx="${half}" cy="${rim + 62}" rx="${w * 0.85}" ry="64" fill="${SKY.rim}" filter="url(#dawn-glow)" opacity=".9"/><ellipse cx="${half}" cy="${rim + 64}" rx="${w * 0.85}" ry="64" fill="url(#dawn-earth)" stroke="${H.ink}" stroke-width="1.4"/>`;
};
export const skyArt = ({ w = 880, dawn = true } = {}) => svg('top', w, 560, stars(w)) + (dawn ? svg('bottom', w, DAWN, sunrise(w)) : '');
