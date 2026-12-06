// The tab icon with a small coloured dot that shows the state of a check:
// green = queued or running, blue = done, red = failed, no dot = idle.
// faviconDot is a pure function (tested offline in scripts/check_display.mjs).
// showFaviconDot draws the dot; if anything fails it leaves the plain icon and
// never throws.

const PLAIN_ICON = '/favicon-32.png';   // used only if a link has no href
const DRAW_ICON = '/favicon-64.png';    // a sharper copy to draw on the canvas
const SIZE = 64;                        // the canvas size in pixels
const COLORS = { green: '#22c55e', blue: '#2563eb', red: '#dc2626' };

let iconImage = null;    // the icon, once it has loaded
let loading = false;     // true while it loads (it is loaded only once)
let wanted = null;       // the last dot asked for (drawn when the icon arrives)

// The page's job state -> the dot colour, or null for no dot.
export function faviconDot(status) {
  if (status === 'queued' || status === 'running') return 'green';
  if (status === 'done') return 'blue';
  if (status === 'failed') return 'red';
  return null;   // idle (or anything unknown): no dot
}

// Set every icon link (index.html has one for 32 and one for 48 pixels; the
// browser picks one): to the drawn icon, or (url null) back to its own file.
function setIconLinks(url) {
  document.querySelectorAll('link[rel="icon"]').forEach((link) => {
    if (!link.dataset.plain) link.dataset.plain = link.getAttribute('href') || PLAIN_ICON;
    link.href = url || link.dataset.plain;
  });
}

// Draw the icon plus the dot on a canvas and use it as the tab icon.
function draw(color) {
  if (!color || !iconImage) {
    setIconLinks(null);   // the plain icon
    return;
  }
  const canvas = document.createElement('canvas');
  canvas.width = SIZE;
  canvas.height = SIZE;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.drawImage(iconImage, 0, 0, SIZE, SIZE);
  // A filled circle in the bottom-right corner, about 38% of the icon wide,
  // with a white ring (about 6% of the icon) so it shows on dark and light tabs.
  const radius = (SIZE * 0.38) / 2;
  const ring = SIZE * 0.06;
  const centre = SIZE - radius - ring / 2;
  ctx.beginPath();
  ctx.arc(centre, centre, radius, 0, 2 * Math.PI);
  ctx.fillStyle = COLORS[color];
  ctx.fill();
  ctx.lineWidth = ring;
  ctx.strokeStyle = '#ffffff';
  ctx.stroke();
  setIconLinks(canvas.toDataURL('image/png'));
}

// Show a dot ('green', 'blue', 'red') or none (null) on the tab icon.
export function showFaviconDot(color) {
  try {
    wanted = color;
    if (iconImage || !color) {
      draw(color);
      return;
    }
    if (loading || typeof Image === 'undefined') return;
    loading = true;
    const image = new Image();
    image.onload = () => {
      iconImage = image;
      try { draw(wanted); } catch { /* keep the plain icon */ }
    };
    image.onerror = () => { loading = false; };   // keep the plain icon
    image.src = DRAW_ICON;
  } catch {
    // canvas or document missing: keep the plain icon
  }
}
