import { render, texts, buildEvents, DUR } from './film.js';
const g = document.getElementById('c').getContext('2d');
await Promise.all(['500', '800'].map(w => document.fonts.load(`${w} 40px Archivo`)));
window.DUR = DUR; window.EV = buildEvents();
window.render = t => render(g, t);
window.TEXTS = t => { render(g, t); return texts(); };
window.READY = true;
