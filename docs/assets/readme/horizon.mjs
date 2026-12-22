// The Horizon colours of every README picture, once. Same values as docs/figures/palette.py.
export const HORIZON = {
  ground: '#0B1220', panel: '#141E33', raised: '#1D2944', result: '#24305C', warning: '#3A2D17', line: '#2C3A57',
  ink: '#FFFFFF', soft: '#D0DCF2', quiet: '#B3C0DA', gold: '#FFDF99',
  edge: '#638FDC', blue: '#7AB4FF', bad: '#F4B9B2', good: '#15352A', unsure: '#2A2750',
};
const H = HORIZON;
// A figure palette: `accent` is a heading or the one important word, `on` is "a check acts here" (blue, never gold), `line` carries arrows and borders.
export const PALETTE = {
  paper: H.ground, ink: H.ink, soft: H.quiet, line: H.edge, accent: H.gold, on: H.blue, grey: H.quiet,
  chip: H.ground, hollow: H.quiet, alert: H.bad, group: [H.good, H.unsure, H.panel],
  fill: { you: H.panel, prompt: H.panel, session: H.panel, context: H.panel, loop: H.result, model: H.panel, subagents: H.panel, gate: H.raised, tools: H.panel, external: H.panel, commit: H.raised, push: H.raised, ci: H.raised, main: H.raised },
};
