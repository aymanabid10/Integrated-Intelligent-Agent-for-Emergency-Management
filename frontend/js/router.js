import { setState, getState } from './store.js';

const ROUTES = ['floor','graph','reasoning','learning','search','plan','adaptation'];
const TITLES = {
  floor: 'Emergency Floor',
  graph: 'Knowledge Graph',
  reasoning: 'Reasoning Lab',
  learning: 'Learning Lab',
  search: 'Search Arena',
  plan: 'Plan Timeline',
  adaptation: 'Adaptation Loop',
};

export function parseRoute() {
  const hash = location.hash.replace(/^#\/?/, '');
  const [path] = hash.split('?');
  return ROUTES.includes(path) ? path : 'floor';
}
export function routeTitle(route) { return TITLES[route] || 'Dashboard'; }
export function navigate(route) { location.hash = `#/${route}`; }

export function initRouter() {
  const apply = () => {
    const route = parseRoute();
    setState({ route });
    document.body.dataset.route = route;
    document.title = `${routeTitle(route)} — Triage Board`;
    const t = document.getElementById('page-title');
    if (t) t.textContent = routeTitle(route);
    for (const a of document.querySelectorAll('.rail-link[data-route]')) {
      const active = a.dataset.route === route;
      a.classList.toggle('active', active);
      if (active) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    }
  };
  window.addEventListener('hashchange', apply);
  if (!location.hash) location.hash = '#/floor';
  apply();
  return apply;
}
