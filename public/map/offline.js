// MapLibre 5 parses sprite URLs with new URL(url) before transformRequest.
// Resolve only against this page's origin so the JSON stays host-independent.
export async function loadDaylightStyle() {
  const response = await fetch('/map/style.daylight.json');
  if (!response.ok) throw new Error('Daylight style: HTTP ' + response.status);
  const style = await response.json();
  const sprite = new URL(style.sprite, location.origin);
  if (sprite.origin !== location.origin) throw new Error('Expected a same-origin sprite');
  style.sprite = sprite.href;
  return style;
}
