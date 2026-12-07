import { esc } from '../core/dom.js';
let region;
export function initToasts() { region = document.getElementById('toast-region'); }
export function toast(title, message='', kind='info', timeout=4200) {
  if (!region) region = document.getElementById('toast-region');
  const el = document.createElement('div');
  el.className = `toast ${kind === 'error' ? 'error' : kind === 'warn' ? 'warn' : ''}`;
  el.innerHTML = `<div class="toast-title">${esc(title)}</div>${message ? `<div class="toast-msg">${esc(message)}</div>` : ''}`;
  region.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity 180ms'; setTimeout(() => el.remove(), 200); }, timeout);
}
