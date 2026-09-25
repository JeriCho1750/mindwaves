(function () {
  function slugify(text) {
    return String(text || '')
      .toLowerCase()
      .trim()
      .replace(/['"`]/g, '')
      .replace(/[^a-z0-9\s-]/g, '')
      .replace(/\s+/g, '-')
      .replace(/-+/g, '-');
  }

  function ensureUniqueId(base, used) {
    var id = base;
    var i = 2;
    while (used.has(id)) {
      id = base + '-' + i;
      i += 1;
    }
    used.add(id);
    return id;
  }

  function buildToc() {
    var contentRoot = document.querySelector('.article-content');
    var tocRoot = document.getElementById('mw-toc');
    if (!contentRoot || !tocRoot) return;

    var list = tocRoot.querySelector('.toc-list');
    if (!list) return;

    var headings = Array.prototype.slice.call(contentRoot.querySelectorAll('h2, h3'));
    if (!headings.length) return;

    var usedIds = new Set();
    Array.prototype.forEach.call(document.querySelectorAll('[id]'), function (el) {
      usedIds.add(el.id);
    });

    var items = [];

    headings.forEach(function (h) {
      var level = h.tagName === 'H3' ? 3 : 2;
      var text = (h.textContent || '').trim();
      if (!text) return;

      var existing = h.getAttribute('id');
      var id = existing && existing.trim() ? existing.trim() : null;
      if (!id) {
        id = ensureUniqueId(slugify(text) || 'section', usedIds);
        h.setAttribute('id', id);
      } else {
        id = ensureUniqueId(id, usedIds);
        if (id !== existing) h.setAttribute('id', id);
      }

      items.push({ id: id, text: text, level: level });
    });

    if (items.length < 2) return;

    list.innerHTML = '';

    items.forEach(function (it) {
      var li = document.createElement('li');
      if (it.level === 3) li.style.marginLeft = '14px';

      var a = document.createElement('a');
      a.href = '#' + it.id;
      a.textContent = it.text;

      li.appendChild(a);
      list.appendChild(li);
    });

    tocRoot.hidden = false;
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', buildToc);
  } else {
    buildToc();
  }
})();
