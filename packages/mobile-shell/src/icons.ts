const strokes = {
  search: '<circle cx="11" cy="11" r="6"/><path d="m16 16 4 4"/>',
  reset: '<path d="M4 10a8 8 0 1 1 2 8M4 4v6h6"/>',
  top: '<path d="m3 8 9-5 9 5-9 5-9-5Zm0 5 9 5 9-5M3 17l9 5 9-5"/>',
  back: '<path d="m10 5-7 7 7 7M3 12h17"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5ZM3 12l9 5 9-5M3 16l9 5 9-5"/>',
  building: '<path d="M5 21V5l11-2v18m0-12h3v12M3 21h18M9 8h3m-3 4h3m-3 4h3"/>',
  xray: '<path d="M3 7V4h3m12 0h3v3m0 10v3h-3M6 20H3v-3"/><path d="M3 12s3-5 9-5 9 5 9 5-3 5-9 5-9-5-9-5Z"/><circle cx="12" cy="12" r="2"/>',
  floors: '<path d="m4 8 8-4 8 4-8 4-8-4Zm0 5 8 4 8-4m-16 5 8 4 8-4"/>',
  orbit: '<circle cx="12" cy="11" r="5"/><path d="M7 9c-3 1-5 3-5 5 0 3 4 5 10 5s10-2 10-5c0-2-2-4-5-5m-8 7 3 3-3 3"/>',
  equipment: '<rect x="4" y="4" width="16" height="7" rx="2"/><rect x="4" y="13" width="16" height="7" rx="2"/><path d="M8 7.5h.01m0 9h.01m4-9h4m-4 9h4"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  next: '<path d="m9 5 7 7-7 7"/>',
  pin: '<path d="M19 10c0 5-7 11-7 11s-7-6-7-11a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2"/>',
}

export type IconName = keyof typeof strokes
export const icon = (name: IconName) => `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">${strokes[name]}</svg>`
export const knot = '<svg viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="m16 7-2.4-2.4a2.6 2.6 0 0 0-3.7 3.7L24 22.4a2.6 2.6 0 1 0 3.7-3.7L24.9 16M16 25l2.4 2.4a2.6 2.6 0 0 0 3.7-3.7L8 9.6a2.6 2.6 0 1 0-3.7 3.7L7.1 16"/><path d="m16 7 2.4-2.4a2.6 2.6 0 0 1 3.7 3.7L8 22.4a2.6 2.6 0 1 1-3.7-3.7L7.1 16M16 25l-2.4 2.4a2.6 2.6 0 0 1-3.7-3.7L24 9.6a2.6 2.6 0 1 1 3.7 3.7L24.9 16"/></svg>'
