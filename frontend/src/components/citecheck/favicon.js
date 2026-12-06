// The tab icon with a small coloured dot that shows the state of a check:
// amber = queued or running, blue = done, red = failed, no dot = idle.
// faviconDot is a pure function (tested offline in scripts/check_display.mjs).
// showFaviconDot draws the dot; if anything fails it leaves the plain icon and
// never throws.

const ICON_URL = '/favicon-32.png';     // made from the team picture, 32x32 (public/)
const SIZE = 32;                        // the canvas size in pixels
const COLORS = { amber: '#f59e0b', blue: '#2563eb', red: '#dc2626' };

let iconImage = null;    // the icon, once it has loaded
let loading = false;     // true while it loads (it is loaded only once)
let wanted = null;       // the last dot asked for (drawn when the icon arrives)

// The page's job state -> the dot colour, or null for no dot.
export function faviconDot(status) {
  if (status === 'queued' || status === 'running') return 'amber';
  if (status === 'done') return 'blue';
  if (status === 'failed') return 'red';
  return null;   // idle (or anything unknown): no dot
}

// Draw the icon plus the dot on a canvas and use it as the tab icon.
function draw(color) {
  const link = document.querySelector('link[rel="icon"]');
  if (!link) return;
  if (!color || !iconImage) {
    link.href = ICON_URL;   // the plain icon
    return;
  }
  const canvas = document.createElement('canvas');
  canvas.width = SIZE;
  canvas.height = SIZE;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.drawImage(iconImage, 0, 0, SIZE, SIZE);
  // A filled circle in the bottom-right corner, about 35% of the icon wide,
  // with a thin white ring so it shows on dark and on light tabs.
  const radius = (SIZE * 0.35) / 2;
  const ring = 2;
  const centre = SIZE - radius - ring;
  ctx.beginPath();
  ctx.arc(centre, centre, radius, 0, 2 * Math.PI);
  ctx.fillStyle = COLORS[color];
  ctx.fill();
  ctx.lineWidth = ring;
  ctx.strokeStyle = '#ffffff';
  ctx.stroke();
  link.href = canvas.toDataURL('image/png');
}

// Show a dot ('amber', 'blue', 'red') or none (null) on the tab icon.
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
    image.src = ICON_URL;
  } catch {
    // canvas or document missing: keep the plain icon
  }
}
