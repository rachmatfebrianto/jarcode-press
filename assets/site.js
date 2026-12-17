// Copy the original code, not the control label.
const icon =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg>';
for (const pre of document.querySelectorAll('pre')) {
  const wrap = document.createElement('div');
  wrap.className = 'code-wrap';
  pre.before(wrap);
  wrap.append(pre);
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'copy-code';
  b.setAttribute('aria-label', 'Copy code');
  b.title = 'Copy code';
  b.innerHTML = icon;
  wrap.append(b);
  b.addEventListener('click', async () => {
    const value = (pre.querySelector('code') || pre).textContent;
    try {
      if (!navigator.clipboard?.writeText) throw Error();
      await navigator.clipboard.writeText(value);
      b.textContent = 'Copied';
    } catch {
      const ta = document.createElement('textarea');
      ta.value = value;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.append(ta);
      ta.select();
      let ok = false;
      try {
        ok = document.execCommand('copy');
      } catch {}
      ta.remove();
      b.focus();
      b.textContent = ok ? 'Copied' : 'Select code to copy';
    }
    setTimeout(() => {
      b.innerHTML = icon;
    }, 1800);
  });
}
// Keep anchor targets clear of the sticky masthead.
const masthead = document.querySelector('header');
function offset() {
  document.documentElement.style.setProperty('--nav-offset', `${masthead.offsetHeight + 12}px`);
}
if (masthead) {
  offset();
  window.addEventListener('resize', offset);
  if (window.ResizeObserver) new ResizeObserver(offset).observe(masthead);
}

// Article sidebar controls and active heading tracking.
const articleToc = document.querySelector('.article-sidebar details.toc');
if (articleToc) {
  const narrow = window.matchMedia('(max-width: 700px)');
  const sidebar = articleToc.closest('.article-sidebar');
  const panel = sidebar.parentElement;
  const layout = panel.closest('.article-layout');
  const toggle = panel.querySelector('.article-sidebar-toggle');
  const divider = panel.querySelector('.article-sidebar-divider');
  const lessons = articleToc.querySelector('.series-lessons');
  const currentLesson = lessons?.querySelector('a[aria-current="page"]');
  const entries = Array.from(articleToc.querySelectorAll('.page-toc a[href^="#"]'), (link) => ({
    link,
    heading: document.getElementById(decodeURIComponent(link.hash.slice(1))),
  })).filter((entry) => entry.heading);
  let active = null;
  let queued = false;
  let reveal = true;
  let alignLesson = !window.location.hash && window.scrollY === 0;
  const storageKey = 'jarcode-article-sidebar';
  const minWidth = 160;
  let preference = {};
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey));
    if (saved && typeof saved === 'object' && !Array.isArray(saved)) preference = saved;
  } catch {}
  let width = Number.isFinite(preference.width) ? preference.width : null;
  let drag = null;

  function savePreference() {
    try {
      localStorage.setItem(storageKey, JSON.stringify(preference));
    } catch {}
  }

  function maxWidth() {
    return Math.min(440, Math.floor(layout.clientWidth * 0.4));
  }

  function syncWidth() {
    if (narrow.matches || sidebar.hidden) return;
    const max = maxWidth();
    if (width !== null) {
      const size = Math.max(minWidth, Math.min(max, Math.round(width)));
      layout.style.setProperty('--article-sidebar-width', `${size}px`);
    }
    const current = Math.round(panel.getBoundingClientRect().width);
    divider.setAttribute('aria-valuemin', minWidth);
    divider.setAttribute('aria-valuemax', max);
    divider.setAttribute('aria-valuenow', current);
    divider.setAttribute('aria-valuetext', `${current} pixels`);
    scheduleReveal();
  }

  function showSidebar(show) {
    sidebar.hidden = !show;
    divider.hidden = !show || narrow.matches;
    layout.classList.toggle('sidebar-hidden', !show);
    const label = show ? 'Hide navigation' : 'Show navigation';
    toggle.setAttribute('aria-expanded', String(show));
    toggle.setAttribute('aria-label', label);
    toggle.title = label;
    toggle.querySelector('span').textContent = label;
    syncWidth();
    scheduleReveal();
  }

  const syncVisibility = () => {
    const hidden = typeof preference.hidden === 'boolean' ? preference.hidden : narrow.matches;
    showSidebar(!hidden);
  };
  toggle.hidden = false;
  syncVisibility();
  narrow.addEventListener('change', syncVisibility);
  toggle.addEventListener('click', () => {
    const show = sidebar.hidden;
    if (show) articleToc.open = true;
    preference.hidden = !show;
    showSidebar(show);
    savePreference();
  });
  articleToc.addEventListener('click', (event) => {
    if (narrow.matches && event.target.closest('.page-toc a')) showSidebar(false);
  });
  for (const button of articleToc.querySelectorAll('.toc-branch-toggle')) {
    const branch = document.getElementById(button.getAttribute('aria-controls'));
    button.hidden = false;
    button.addEventListener('click', () => {
      branch.hidden = !branch.hidden;
      button.setAttribute('aria-expanded', String(!branch.hidden));
      if (!branch.hidden && branch.classList.contains('page-toc')) {
        alignLesson = true;
        scheduleReveal();
      }
    });
  }

  function applyWidth(size) {
    width = Math.max(minWidth, Math.min(maxWidth(), Math.round(size)));
    syncWidth();
  }

  function saveWidth() {
    preference.width = width;
    savePreference();
  }

  divider.addEventListener('pointerdown', (event) => {
    if (event.button !== 0 || drag) return;
    drag = { id: event.pointerId, x: event.clientX, width: panel.getBoundingClientRect().width };
    divider.setPointerCapture(event.pointerId);
    divider.focus({ preventScroll: true });
    event.preventDefault();
  });
  divider.addEventListener('pointermove', (event) => {
    if (event.pointerId !== drag?.id || divider.hidden) return;
    applyWidth(drag.width + event.clientX - drag.x);
    drag.changed = true;
  });
  divider.addEventListener('lostpointercapture', (event) => {
    if (event.pointerId !== drag?.id) return;
    if (drag.changed) saveWidth();
    drag = null;
  });
  divider.addEventListener('keydown', (event) => {
    const current = panel.getBoundingClientRect().width;
    const widths = { ArrowLeft: current - 16, ArrowRight: current + 16, Home: minWidth, End: maxWidth() };
    const size = widths[event.key];
    if (!Number.isFinite(size)) return;
    event.preventDefault();
    applyWidth(size);
    saveWidth();
  });

  function updateSection() {
    queued = false;
    const threshold = (masthead?.getBoundingClientRect().bottom || 0) + 36;
    let next = null;
    for (const entry of entries) {
      if (entry.heading.getBoundingClientRect().top > threshold) break;
      next = entry;
    }
    if (
      window.scrollY > 0 &&
      window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 3
    ) {
      next = entries.at(-1) || null;
    }
    if (next !== active) {
      active?.link.removeAttribute('aria-current');
      active = next;
      active?.link.setAttribute('aria-current', 'location');
      reveal = true;
    }
    if (!reveal || sidebar.hidden || !articleToc.open) return;
    reveal = false;
    const pane = narrow.matches ? lessons : sidebar;
    if (alignLesson && pane && currentLesson) {
      alignLesson = false;
      const viewport = pane.getBoundingClientRect();
      const offset = currentLesson.getBoundingClientRect().top - viewport.top;
      if (offset < 0 || offset > viewport.height / 3) pane.scrollTop += offset - 8;
      return;
    }
    let link = active?.link || currentLesson;
    for (let branch = link?.closest('ul[hidden]'); branch; branch = link.closest('ul[hidden]')) {
      link = branch.previousElementSibling;
    }
    if (!pane || !link) return;
    const item = link.getBoundingClientRect();
    const viewport = pane.getBoundingClientRect();
    if (item.bottom > viewport.bottom) pane.scrollTop += item.bottom - viewport.bottom + 8;
    else if (item.top < viewport.top) pane.scrollTop -= viewport.top - item.top + 8;
  }

  function schedule() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(updateSection);
  }
  function scheduleReveal() {
    reveal = true;
    schedule();
  }
  window.addEventListener('scroll', schedule, { passive: true });
  window.addEventListener('resize', () => {
    syncWidth();
    scheduleReveal();
  });
  articleToc.addEventListener('toggle', scheduleReveal);
  schedule();
}

// Swap the Home feed when the reader selects a category.
const recentSection = document.querySelector('.home-recent');
const recentFilter = recentSection?.querySelector('.recent-filter select');
if (recentFilter) {
  const list = recentSection.querySelector('.recent-post-list');
  const status = recentSection.querySelector('[role="status"]');
  const feeds = new Map(
    Array.from(recentSection.querySelectorAll('template[data-recent-category]'), (template) => [
      template.dataset.recentCategory,
      template.content,
    ])
  );
  recentFilter.closest('label').hidden = false;
  function renderRecentPosts() {
    const category = recentFilter.value;
    if (category === list.dataset.category) return;
    list.replaceChildren(feeds.get(category).cloneNode(true));
    list.dataset.category = category;
    const count = list.querySelectorAll('.recent-entry').length;
    status.textContent = `${count} ${count === 1 ? 'post' : 'posts'} shown.`;
    window.jarcodeTheme.links();
  }
  recentFilter.addEventListener('change', renderRecentPosts);
  window.addEventListener('pageshow', renderRecentPosts);
}

// Filter the Articles catalog by content type and category.
const catalogFilters = document.querySelector('.catalog-filters');
if (catalogFilters) {
  const catalog = catalogFilters.closest('.article-index');
  const contentType = catalogFilters.querySelector('select[name="type"]');
  const category = catalogFilters.querySelector('select[name="category"]');
  const sections = catalog.querySelectorAll('[data-catalog-type]');
  const empty = catalog.querySelector('.catalog-empty');
  const status = catalog.querySelector('.catalog-filter-status');
  catalogFilters.hidden = false;

  function filterCatalog(announce = false) {
    let count = 0;
    for (const section of sections) {
      const matchesType = !contentType?.value || section.dataset.catalogType === contentType.value;
      let visible = 0;
      for (const row of section.querySelectorAll('[data-category]')) {
        row.hidden = !matchesType || Boolean(category?.value && row.dataset.category !== category.value);
        if (!row.hidden) visible++;
      }
      section.hidden = visible === 0;
      count += visible;
    }
    empty.hidden = count > 0;
    if (announce) status.textContent = `${count} ${count === 1 ? 'entry' : 'entries'} shown.`;
  }

  catalogFilters.addEventListener('change', () => filterCatalog(true));
  window.addEventListener('pageshow', () => filterCatalog());
  filterCatalog();
}

// Theme follows the operating system until explicitly selected; saved locally.
(() => {
  const root = document.documentElement,
    b = document.querySelector('.theme-toggle'),
    media = matchMedia('(prefers-color-scheme: dark)');
  if (!b) return;
  const icons = {
    light:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></svg>',
    dark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M20.5 15A9 9 0 0 1 9 3.5 9 9 0 1 0 20.5 15Z"/></svg>',
  };
  function render() {
    const dark = root.dataset.theme === 'dark';
    b.innerHTML =
      icons[dark ? 'light' : 'dark'] + '<span class="theme-label">' + (dark ? 'Light' : 'Dark') + '</span>';
    b.setAttribute('aria-label', dark ? 'Switch to light mode' : 'Switch to dark mode');
    b.setAttribute('aria-pressed', String(dark));
    b.title = b.getAttribute('aria-label');
  }
  render();
  b.addEventListener('click', () => {
    window.jarcodeTheme.set(root.dataset.theme === 'dark' ? 'light' : 'dark');
    render();
  });
  const sync = () => {
    window.jarcodeTheme.apply();
    window.jarcodeTheme.links();
    render();
  };
  window.jarcodeTheme.links();
  media.addEventListener('change', sync);
  window.addEventListener('storage', (e) => {
    if (e.key === 'jarcode-theme' || e.key === null) sync();
  });
  window.addEventListener('pageshow', sync);
})();

// Reading progress measures the article, excluding site footer and sidebar.
(() => {
  const article = document.querySelector('article.article'),
    bar = document.querySelector('.reading-progress');
  if (!article || !bar) return;
  let queued = false;
  function update() {
    queued = false;
    const rect = article.getBoundingClientRect(),
      top = masthead?.getBoundingClientRect().bottom || 0,
      available = window.innerHeight - top;
    const range = rect.height - available;
    const raw = range <= 0 ? (rect.bottom <= window.innerHeight ? 1 : 0) : (top - rect.top) / range;
    const value = Math.min(1, Math.max(0, raw));
    bar.firstElementChild.style.transform = `scaleX(${value})`;
    bar.setAttribute('aria-valuenow', String(Math.round(value * 100)));
  }
  function schedule() {
    if (!queued) {
      queued = true;
      requestAnimationFrame(update);
    }
  }
  window.addEventListener('scroll', schedule, { passive: true });
  window.addEventListener('resize', schedule);
  if (window.ResizeObserver) {
    const observer = new ResizeObserver(schedule);
    observer.observe(article);
    if (masthead) observer.observe(masthead);
  }
  schedule();
})();

for (const year of document.querySelectorAll('[data-copyright-year]'))
  year.textContent = String(new Date().getFullYear());
