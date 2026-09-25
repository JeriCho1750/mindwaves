(function () {
  function safeJsonParse(value, fallback) {
    try {
      return JSON.parse(value);
    } catch (e) {
      return fallback;
    }
  }

  function el(tag, attrs) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (k === 'class') node.className = attrs[k];
        else if (k === 'text') node.textContent = attrs[k];
        else node.setAttribute(k, attrs[k]);
      });
    }
    for (var i = 2; i < arguments.length; i++) {
      var child = arguments[i];
      if (child == null) continue;
      node.appendChild(child);
    }
    return node;
  }

  function buildFaqEditor(textarea) {
    var initial = safeJsonParse(textarea.value || '[]', []);
    if (!Array.isArray(initial)) initial = [];

    textarea.style.display = 'none';

    var root = el('div', { class: 'mw-faq-editor' });
    var header = el('div', { class: 'mw-faq-editor__header' },
      el('div', { class: 'mw-faq-editor__title', text: 'FAQ' }),
      el('button', { type: 'button', class: 'mw-faq-editor__add button', text: 'Add question' })
    );

    var hint = el('div', { class: 'mw-faq-editor__hint' });
    hint.textContent = 'Add Q/A items here. They will be saved into the hidden JSON field.';

    var list = el('div', { class: 'mw-faq-editor__list' });

    function syncToTextarea() {
      var items = [];
      var rows = list.querySelectorAll('.mw-faq-item');
      for (var i = 0; i < rows.length; i++) {
        var q = (rows[i].querySelector('[data-role="q"]').value || '').trim();
        var a = (rows[i].querySelector('[data-role="a"]').value || '').trim();
        if (!q && !a) continue;
        items.push({ q: q, a: a });
      }
      textarea.value = JSON.stringify(items, null, 2);
    }

    function moveItem(row, dir) {
      if (!row) return;
      if (dir < 0) {
        var prev = row.previousElementSibling;
        if (prev) list.insertBefore(row, prev);
      } else {
        var next = row.nextElementSibling;
        if (next) list.insertBefore(next, row);
      }
      syncToTextarea();
    }

    function addItem(q, a) {
      var row = el('div', { class: 'mw-faq-item' });

      var qLabel = el('label', { class: 'mw-faq-item__label', text: 'Question' });
      var qInput = el('input', { type: 'text', class: 'vTextField mw-faq-item__input', 'data-role': 'q' });
      qInput.value = q || '';

      var aLabel = el('label', { class: 'mw-faq-item__label', text: 'Answer' });
      var aInput = el('textarea', { class: 'vLargeTextField mw-faq-item__textarea', rows: '3', 'data-role': 'a' });
      aInput.value = a || '';

      var actions = el('div', { class: 'mw-faq-item__actions' });
      var upBtn = el('button', { type: 'button', class: 'button mw-faq-item__btn', text: 'Up' });
      var downBtn = el('button', { type: 'button', class: 'button mw-faq-item__btn', text: 'Down' });
      var removeBtn = el('button', { type: 'button', class: 'button mw-faq-item__btn mw-faq-item__btn--danger', text: 'Remove' });

      upBtn.addEventListener('click', function () { moveItem(row, -1); });
      downBtn.addEventListener('click', function () { moveItem(row, 1); });
      removeBtn.addEventListener('click', function () {
        row.remove();
        syncToTextarea();
      });

      actions.appendChild(upBtn);
      actions.appendChild(downBtn);
      actions.appendChild(removeBtn);

      qInput.addEventListener('input', syncToTextarea);
      aInput.addEventListener('input', syncToTextarea);

      row.appendChild(qLabel);
      row.appendChild(qInput);
      row.appendChild(aLabel);
      row.appendChild(aInput);
      row.appendChild(actions);

      list.appendChild(row);
      syncToTextarea();
    }

    header.querySelector('.mw-faq-editor__add').addEventListener('click', function () {
      addItem('', '');
    });

    root.appendChild(header);
    root.appendChild(hint);
    root.appendChild(list);

    textarea.parentNode.insertBefore(root, textarea.nextSibling);

    initial.forEach(function (it) {
      if (!it || typeof it !== 'object') return;
      addItem(it.q || '', it.a || '');
    });

    if (!initial.length) syncToTextarea();
  }

  function init() {
    var faqEl = document.getElementById('id_faq');
    if (!faqEl) return;
    if (faqEl.dataset.mwFaqInit === '1') return;
    faqEl.dataset.mwFaqInit = '1';
    buildFaqEditor(faqEl);
  }

  function showModal(title, bodyHtml) {
    if (document.getElementById('mw-modal')) return;

    var overlay = el('div', { class: 'mw-modal__overlay', id: 'mw-modal' });
    overlay.style.position = 'fixed';
    overlay.style.inset = '0';
    overlay.style.background = 'rgba(0,0,0,0.55)';
    overlay.style.zIndex = '9999';

    var box = el('div', { class: 'mw-modal__box' });
    box.style.position = 'absolute';
    box.style.top = '12%';
    box.style.left = '50%';
    box.style.transform = 'translateX(-50%)';
    box.style.maxWidth = '720px';
    box.style.width = '92%';
    box.style.background = '#fff';
    box.style.borderRadius = '10px';
    box.style.padding = '18px 18px 14px';
    box.style.boxShadow = '0 10px 40px rgba(0,0,0,0.3)';

    var h = el('div', { class: 'mw-modal__title', text: title || 'Notice' });
    h.style.fontSize = '18px';
    h.style.fontWeight = '700';
    h.style.marginBottom = '10px';

    var body = el('div', { class: 'mw-modal__body' });
    body.innerHTML = bodyHtml || '';
    body.style.fontSize = '14px';
    body.style.lineHeight = '1.4';
    body.style.marginBottom = '12px';

    var actions = el('div', { class: 'mw-modal__actions' });
    actions.style.display = 'flex';
    actions.style.justifyContent = 'flex-end';
    actions.style.gap = '8px';

    var closeBtn = el('button', { type: 'button', class: 'button', text: 'Close' });
    closeBtn.addEventListener('click', function () {
      overlay.remove();
      try {
        var u = new URL(window.location.href);
        u.searchParams.delete('mw_tr_status');
        u.searchParams.delete('mw_tr_log');
        window.history.replaceState({}, document.title, u.toString());
      } catch (e) {}
    });

    overlay.addEventListener('click', function (e) {
      if (e.target === overlay) closeBtn.click();
    });

    actions.appendChild(closeBtn);
    box.appendChild(h);
    box.appendChild(body);
    box.appendChild(actions);
    overlay.appendChild(box);
    document.body.appendChild(overlay);
  }

  function initTranslationStatusModal() {
    var url;
    try {
      url = new URL(window.location.href);
    } catch (e) {
      return;
    }

    var statusKey = (url.searchParams.get('mw_tr_status') || '').trim();
    if (!statusKey) return;

    var logName = (url.searchParams.get('mw_tr_log') || '').trim();
    var endpoint = new URL('translation_task_status/', window.location.href);
    endpoint.searchParams.set('key', statusKey);

    var attempts = 0;
    var maxAttempts = 60;

    function poll() {
      attempts += 1;
      fetch(endpoint.toString(), { credentials: 'same-origin' })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (!data || typeof data !== 'object') return;
          if (data.status === 'error' && data.error === 'deepl_quota_exceeded') {
            var detail = (data.detail || '').toString();
            var extra = '';
            if (logName) {
              extra = '<div style="margin-top:10px;"><b>Log file:</b> /tmp/' + logName + '</div>' +
                '<div style="margin-top:6px;">Run:</div>' +
                '<pre style="background:#f6f6f6;padding:10px;border-radius:8px;overflow:auto;">docker compose exec web tail -n 200 /tmp/' + logName + '</pre>';
            }
            var isAllKeys = detail.toLowerCase().indexOf('all_keys_exhausted') !== -1;
            showModal(
              isAllKeys ? 'Translation stopped: all DeepL keys exhausted' : 'Translation stopped: DeepL quota exceeded',
              '<div><b>Reason:</b> ' + (detail || (isAllKeys ? 'All keys exhausted' : 'Quota Exceeded')) + '</div>' +
              '<div style="margin-top:8px;">The translation run was stopped early to avoid wasting time and requests.</div>' +
              extra
            );
            return;
          }
          if (data.status === 'completed') {
            return;
          }
          if (attempts < maxAttempts) {
            setTimeout(poll, 2000);
          }
        })
        .catch(function () {
          if (attempts < maxAttempts) setTimeout(poll, 2500);
        });
    }

    poll();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
    document.addEventListener('DOMContentLoaded', initTranslationStatusModal);
  } else {
    init();
    initTranslationStatusModal();
  }
})();
