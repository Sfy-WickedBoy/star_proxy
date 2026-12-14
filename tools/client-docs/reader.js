(() => {
  const pages = [...document.querySelectorAll('.docs-page')];
  const byId = new Map(pages.map(page => [page.id, page]));
  const sidebar = document.getElementById('sidebar');
  const menu = document.getElementById('menu');
  const toc = document.getElementById('toc');
  const outline = toc.parentElement;
  const compact = window.matchMedia?.('(max-width: 1080px)');
  const search = document.getElementById('search');
  const results = document.getElementById('search-results');
  const navigation = document.getElementById('navigation');
  const status = document.getElementById('search-status');
  const links = new Map([...navigation.querySelectorAll('.page-link')].map(link => [link.dataset.page, link]));
  const main = document.getElementById('main');
  let active;
  let toastTimer;
  let headings = [];
  let currentSection;

  function markSection(index) {
    const link = toc.children[index];
    if (currentSection === link) return;
    currentSection?.removeAttribute('aria-current');
    currentSection = link;
    if (!link) return;
    link.setAttribute('aria-current', 'location');
    if (outline.open && !compact?.matches) {
      const top = link.offsetTop;
      const bottom = top + link.offsetHeight;
      if (top < toc.scrollTop) toc.scrollTop = top;
      else if (bottom > toc.scrollTop + toc.clientHeight) toc.scrollTop = bottom - toc.clientHeight;
    }
  }

  function trackSection() {
    if (!headings.length) return;
    // Match the CSS anchor offsets, including the sticky endpoint bar on API pages.
    const root = document.documentElement;
    const edge = parseFloat(getComputedStyle(root).scrollPaddingTop)
      + parseFloat(getComputedStyle(headings[0]).scrollMarginTop) + 2;
    const atEnd = window.scrollY > 0 && window.scrollY + window.innerHeight >= root.scrollHeight - 1;
    const index = atEnd ? headings.length - 1 : headings.findLastIndex(h => h.getBoundingClientRect().top <= edge);
    markSection(Math.max(0, index));
  }

  function showPage(page) {
    if (active) {
      active.hidden = true;
      links.get(active.id)?.removeAttribute('aria-current');
    } else {
      // All articles stay readable when this standalone file is opened without JS.
      pages.forEach(item => { item.hidden = item !== page; });
    }
    page.hidden = false;
    active = page;
    const current = links.get(page.id);
    current?.setAttribute('aria-current', 'page');
    let folder = current?.closest('details');
    while (folder) {
      folder.open = true;
      folder = folder.parentElement?.closest('details');
    }
    current?.scrollIntoView({ block: 'nearest', behavior: 'instant' });
    document.title = `${page.dataset.label} · 星辰平台 API 文档`;
    toc.replaceChildren();
    toc.scrollTop = 0;
    headings = [...page.querySelectorAll('h2, h3')];
    outline.hidden = !headings.length;
    headings.forEach(heading => {
      const link = document.createElement('a');
      link.href = `#${heading.id}`;
      link.textContent = heading.textContent;
      if (heading.tagName === 'H3') link.className = 'sub';
      toc.append(link);
    });
  }

  function navigate() {
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); } catch { id = ''; }
    const target = document.getElementById(id);
    const page = byId.get(id) || target?.closest('.docs-page') || pages[0];
    const changed = active !== page;
    if (changed) showPage(page);
    if (compact?.matches) outline.open = false;
    markSection(Math.max(0, headings.indexOf(target)));
    if (sidebar.classList.contains('open')) main.focus({ preventScroll: true });
    sidebar.classList.remove('open');
    menu.setAttribute('aria-expanded', 'false');
    // Animate in-page links only. A page change must never scroll through unrelated content.
    const behavior = changed ? 'instant' : 'auto';
    if (target !== page && page.contains(target)) target.scrollIntoView({ block: 'start', behavior });
    else window.scrollTo({ top: 0, behavior });
  }

  outline.open = !compact?.matches;
  compact?.addEventListener('change', () => { outline.open = !compact.matches; });
  window.addEventListener('hashchange', navigate);
  window.addEventListener('scroll', trackSection, { passive: true });
  window.addEventListener('resize', trackSection);
  navigate();

  const index = pages.flatMap(page => {
    const entries = [];
    let current;
    for (const element of page.children) {
      if (/^H[123]$/.test(element.tagName)) {
        current = { id: element.id, page: page.dataset.label, title: element.textContent, body: '' };
        entries.push(current);
      } else if (current) current.body += ' ' + element.textContent;
    }
    for (const entry of entries) {
      entry.searchText = (entry.title + ' ' + entry.body).toLocaleLowerCase();
    }
    return entries;
  });
  search.addEventListener('input', () => {
    const terms = search.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    results.replaceChildren();
    sidebar.scrollTop = 0;
    navigation.hidden = !!terms.length;
    results.hidden = !terms.length;
    if (!terms.length) { status.textContent = ''; return; }
    const matches = index.filter(item => terms.every(term => item.searchText.includes(term)));
    status.textContent = matches.length ? `找到 ${matches.length} 处，显示前 ${Math.min(matches.length, 25)} 处` : '没有匹配结果，请换一个关键词';
    matches.slice(0, 25).forEach(item => {
      const link = document.createElement('a');
      link.href = `#${item.id}`;
      const title = document.createElement('b');
      title.textContent = item.title;
      const description = document.createElement('small');
      const query = terms[0];
      const offset = Math.max(0, item.body.toLocaleLowerCase().indexOf(query) - 20);
      description.textContent = `${item.page} · ${item.body.slice(offset, offset + 90)}`;
      link.append(title, description);
      results.append(link);
    });
  });
  function toast(message) {
    const element = document.getElementById('toast');
    element.textContent = message;
    element.classList.add('visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => element.classList.remove('visible'), 2200);
  }
  document.addEventListener('click', async event => {
    const link = event.target.closest('a[href^="#"]');
    if (link && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
      if (link.classList.contains('skip-link')) {
        event.preventDefault();
        main.focus({ preventScroll: true });
        window.scrollTo({ top: 0 });
      } else if (link.hash === location.hash) {
        // Re-selecting the current entry does not fire hashchange.
        event.preventDefault();
        navigate();
      }
      return;
    }
    const tab = event.target.closest('.code-tab');
    if (tab) {
      const block = tab.closest('.code-block');
      block.querySelectorAll('pre').forEach(pre => { pre.hidden = pre.dataset.language !== tab.dataset.language; });
      block.querySelectorAll('.code-tab').forEach(item => {
        item.setAttribute('aria-selected', String(item === tab));
        item.tabIndex = item === tab ? 0 : -1;
      });
      return;
    }
    const button = event.target.closest('.copy-code, .copy-path');
    if (!button) return;
    const value = button.dataset.path || button.closest('.code-block').querySelector('pre:not([hidden]) code').textContent;
    try {
      try { await navigator.clipboard.writeText(value); }
      catch {
        // Local file and sandboxed console readers may not have Clipboard API permission.
        const textarea = document.createElement('textarea');
        textarea.value = value;
        textarea.style.cssText = 'position:fixed;left:-9999px;top:0';
        document.body.append(textarea);
        try {
          textarea.select();
          if (!document.execCommand('copy')) throw new Error('copy denied');
        } finally { textarea.remove(); button.focus(); }
      }
      toast(button.dataset.path ? '接口路径已复制' : '代码已复制');
    } catch { toast('复制失败，请选中代码后手动复制'); }
  });
  menu.addEventListener('click', () => {
    const open = sidebar.classList.toggle('open');
    menu.setAttribute('aria-expanded', String(open));
    if (open) search.focus();
  });
  document.getElementById('print').addEventListener('click', () => window.print());
  document.addEventListener('keydown', event => {
    if (document.activeElement.classList.contains('code-tab') && ['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
      event.preventDefault();
      const tabs = [...document.activeElement.closest('.code-tabs').querySelectorAll('.code-tab')];
      const index = tabs.indexOf(document.activeElement);
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
      tabs[next].click();
      tabs[next].focus();
      return;
    }
    if ((event.key === '/' || (event.key.toLowerCase() === 'k' && (event.ctrlKey || event.metaKey))) && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
      event.preventDefault();
      sidebar.classList.add('open');
      menu.setAttribute('aria-expanded', 'true');
      search.focus();
    }
    if (event.key === 'Escape') {
      search.value = '';
      search.dispatchEvent(new Event('input'));
      if (sidebar.classList.contains('open')) menu.focus();
      sidebar.classList.remove('open');
      menu.setAttribute('aria-expanded', 'false');
    }
  });
})();
