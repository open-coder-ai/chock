// The covers (1280x440) and social pictures (1280x640) eight READMEs show. Words are from each repository's own README.
import { readFileSync } from 'node:fs';
import { HORIZON as H, SKY, CARD as C } from './horizon.mjs';

const W = 1280;
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const logo = (rel) => readFileSync(new URL(rel, import.meta.url), 'utf8').replace(/<!--[\s\S]*?-->/g, '').replace(/<rect width="512" height="512"[^>]*\/>/, '').replace(/#D9B45C/g, H.gold);

// Each repository's own logo, redrawn in the accent; context-report has none, so a check; the other chock repositories carry the chock mark.
const art = (body) => `<svg viewBox="0 0 512 512" aria-hidden="true">${body}</svg>`;
const CHECK = art(`<path d="M128 268l82 82 174-182" fill="none" stroke="${H.gold}" stroke-width="46" stroke-linecap="round" stroke-linejoin="round"/>`);
const SIGNS = {
  chock: logo('../logo.svg'),
  'context-report': CHECK,
  agentseam: logo('./signs/agentseam.svg'),
  'chock-catalog': logo('./signs/chock-catalog.svg'),
  'open-coder-ai': logo('./signs/open-coder-ai.svg'),
};
const sign = (repo) => `<span style="flex:none;width:52px;height:52px;border-radius:13px;background:${C.ink};border:1.5px solid ${H.gold};display:flex;overflow:hidden">${(SIGNS[repo] || SIGNS.chock).replace('<svg ', '<svg width="100%" height="100%" ')}</span>`;

const STARS = [[51, 54], [115, 121], [166, 23], [243, 94], [333, 38], [397, 132], [486, 12], [563, 74], [678, 29], [742, 108], [26, 210], [614, 176], [717, 232], [666, 300], [13, 316], [1254, 302], [1242, 214]];
// The sky: night from the top down, stars, one sunrise on the edge of the earth.
export const sky = (h) => {
  const y = h - 42, grad = (id, cx, cy, rx, ry, stops) => `<radialGradient id="${id}" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="1" gradientTransform="translate(${cx} ${cy}) scale(${rx} ${ry})">${stops.map(([at, c, o = 1]) => `<stop offset="${at}" stop-color="${c}" stop-opacity="${o}"/>`).join('')}</radialGradient>`;
  const [core, warm, ember] = SKY.sun, [e0, e1, e2, e3, e4] = SKY.earth;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${h}" style="position:absolute;left:0;top:0"><defs>
${grad('night', W / 2, h, W * 0.82, h * 0.6, [[0, SKY.low], [0.66, SKY.middle], [1, SKY.top]])}
${grad('sun', W / 2, y, 448, 70, [[0.04, core], [0.16, warm], [0.4, ember, 0.4], [0.78, ember, 0]])}
${grad('earth', W / 2, y, 653, 38, [[0, e0], [0.1, e1], [0.27, e2], [0.52, e3], [1, e4]])}
<filter id="glow" x="-5%" y="-30%" width="110%" height="160%"><feGaussianBlur stdDeviation="5"/></filter></defs>
<rect width="${W}" height="${h}" fill="url(#night)"/><g opacity=".55">${STARS.map(([x, sy], i) => `<circle cx="${x}" cy="${sy}" r="1.2" fill="${i % 2 ? SKY.star : H.ink}"/>`).join('')}</g>
<rect width="${W}" height="${h}" fill="url(#sun)"/><ellipse cx="${W / 2}" cy="${h + 46}" rx="1088" ry="90" fill="${SKY.rim}" filter="url(#glow)" opacity=".9"/><ellipse cx="${W / 2}" cy="${h + 48}" rx="1088" ry="90" fill="url(#earth)" stroke="${H.ink}" stroke-width="1.6"/></svg>`;
};

const mono = 'font-family:\'JetBrains Mono\',ui-monospace,monospace';
const block = (label, body, fill, ink) => `<div style="background:${fill};border-radius:14px;padding:12px 18px;display:flex;flex-direction:column;gap:6px"><span style="font-size:15px;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:${ink}">${esc(label)}</span>${body}</div>`;
const code = (rows) => `<span style="${mono};font-size:17px;line-height:1.5;color:${C.ink};white-space:pre-wrap">${rows.map(esc).join('<br>')}</span>`;
const example = (title, blocks, foot) => ({ title, html: `${blocks.join('')}<div style="font-size:16px;color:${C.muted}">${esc(foot)}</div>` });

const BIG = {
  chock: {
    line: 'A policy compiler for coding agents', head: ['Blocks wrong moves', 'before they land.'],
    text: 'Write a policy once. Chock compiles it into a git hook, a CI gate or the agent\'s own hook.',
    card: example('A commit, refused', [block('The agent ran', code(['git commit -m "add config"']), C.said, C.muted), block('Chock said', code(['Potential secret detected in this', 'change.', '- config.py: content pattern']), C.refused, C.refusedInk)], 'Policy scan-secrets, a check with no model.'),
  },
  'chock-catalog': {
    line: 'The policy catalog for chock', head: ['Policies as plain files,', 'each one labelled.'],
    text: 'Each label says what a policy can do: enforce at commit, check in the agent, or advise.',
    card: example('Three policies, three labels', [block('Enforced at commit', code(['scan-secrets']), C.shown, C.shownInk), block('In the agent, best-effort', code(['block-curl-pipe-sh']), C.said, C.code), block('Advisory', code(['context-hygiene']), C.said, C.muted)], 'From registry.yaml.'),
  },
  agentseam: {
    line: 'A Python library and CLI', head: ['Write a guard once.', 'Wire it into your agent.'],
    text: 'One event and one decision over every agent\'s hooks, and a matrix of what each can really do.',
    left: 716, card: example('One guard', [block('my_handler.py', code(['def handler(event):', '    if (event.event == "pre_tool"', '            and "AKIA" in', '            (event.content or "")):', '        return Decision.deny(', '            "no AWS keys in memory files")', '    return Decision.allow()']), C.said, C.muted)], 'agentseam install wires it in.'),
  },
  'context-report': {
    line: 'A check for agent plugins', head: ['Does your agent plugin', 'really work?'],
    text: 'It finds what is broken and tells you the fix, for Claude Code, Codex, Copilot and Cursor.',
    card: example('context-report check', [block('Problem', code(['`PostToolUze` is not a claude_code', 'event, so its hooks never run']), C.refused, C.refusedInk), block('Fix', code(['did you mean `PostToolUse`?']), C.shown, C.shownInk)], 'From the example in the README.'),
  },
};
const SMALL = {
  'chock-example': 'A repository with Chock already adopted, one policy per layer, ready to read.',
  'chock-quickstart': 'What chock init writes into an empty repository, with no policies installed yet.',
  'chock-threat-intel': 'A weekly, human-reviewed ledger of agentic\u2011AI threats, scored against the Chock catalog.',
  'open-coder-ai': 'Open-source tools for working safely with AI coding agents.',
};

const name = (repo, size) => `<div style="display:flex;align-items:center;gap:16px">${sign(repo)}<span style="font-size:${size}px;font-weight:700;color:${H.ink}">${repo}</span></div>`;
const big = (repo, h) => {
  const s = BIG[repo], top = (h - 440) / 2;
  return `<div style="position:absolute;left:64px;top:${top + 34}px;width:660px">${name(repo, 30)}
<div style="margin-top:26px;${mono};font-size:19px;color:${H.gold}">${esc(s.line)}</div>
<h1 style="margin:16px 0 0;font-size:52px;line-height:1.12;letter-spacing:-.025em;color:${H.ink}">${esc(s.head[0])}<br><span style="color:${H.gold}">${esc(s.head[1])}</span></h1>
<p style="margin:16px 0 0;max-width:600px;font-size:22px;line-height:1.45;color:${H.soft}">${esc(s.text)}</p></div>
<div data-card style="position:absolute;left:${s.left || 750}px;top:${top + 28}px;width:${1232 - (s.left || 750)}px;background:${C.paper};border-radius:19px;box-shadow:0 10px 28px rgba(0,8,23,.45);padding:18px 24px;display:flex;flex-direction:column;gap:10px">
<div style="font-size:23px;font-weight:700;color:${C.ink}">${esc(s.card.title)}</div>${s.card.html}</div>`;
};
const small = (repo, h) => `<div style="position:absolute;left:64px;right:64px;top:${(h - 440) / 2 + 96}px;display:flex;flex-direction:column;align-items:center;gap:30px;text-align:center">${name(repo, 48)}
<p style="margin:0;max-width:900px;text-wrap:balance;font-size:27px;line-height:1.45;color:${H.soft}">${esc(SMALL[repo])}</p></div>`;

const draw = (repo, h) => `<div class="cover" style="position:relative;width:${W}px;height:${h}px;overflow:hidden">${sky(h)}${BIG[repo] ? big(repo, h) : small(repo, h)}</div>`;
const file = (repo) => (repo === 'open-coder-ai' ? 'org' : repo);
const all = (kind, h, page) => Object.fromEntries([...Object.keys(BIG), ...Object.keys(SMALL)].map((repo) => [`${kind}-${file(repo)}`, page(draw(repo, h))]));
export const covers = (page) => all('cover', 440, page);
export const socials = (page) => all('social', 640, page);
