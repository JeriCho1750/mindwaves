// Minimal staff-only inline editing
(function(){
  if (!window.MW_INLINE) return;
  var state = { on: false };

  function $(sel, root){ return (root||document).querySelector(sel); }
  function $all(sel, root){ return Array.prototype.slice.call((root||document).querySelectorAll(sel)); }

  function toast(msg, kind){
    var t = document.createElement('div');
    t.className = 'mw-toast' + (kind ? ' '+kind : '');
    t.textContent = msg;
    document.body.appendChild(t);
    setTimeout(function(){ t.remove(); }, 2200);
  }

  // ===== CKEditor modal =====
  var richModal, richTA, richEditor, richSaveBtn, richCloseBtn, richCancelBtn, richTarget = null;
  function ensureRichElements(){
    if (richModal) return true;
    richModal = document.getElementById('mw-rich-modal');
    richTA = document.getElementById('mw-rich-textarea');
    richSaveBtn = document.getElementById('mw-rich-save');
    richCloseBtn = document.getElementById('mw-rich-close');
    richCancelBtn = document.getElementById('mw-rich-cancel');
    return !!(richModal && richTA && richSaveBtn && richCloseBtn && richCancelBtn);
  }
  function openRichEditor(el, model, field){
    if (!ensureRichElements()) return beginEditFallback(el, model, field);
    richTarget = { el: el, model: model, field: field, original: el.innerHTML };
    // Create editor if not yet
    if (!richEditor) {
      ClassicEditor.create(richTA).then(function(ed){
        richEditor = ed;
      }).then(function(){
        showRich(el.innerHTML);
      }).catch(function(){ showRich(el.innerHTML); });
    } else {
      showRich(el.innerHTML);
    }
  }
  function showRich(html){
    if (richEditor) { try { richEditor.setData(html); } catch(e) { richTA.value = html; } }
    else { richTA.value = html; }
    richModal.style.display = 'flex';
    bindRichButtons();
  }
  function bindRichButtons(){
    if (!richSaveBtn.__mwBound){
      richSaveBtn.__mwBound = true;
      richSaveBtn.addEventListener('click', function(){
        var html = richEditor ? richEditor.getData() : richTA.value;
        var el = richTarget.el, model = richTarget.model, field = richTarget.field;
        var data = collectPayload(el, model, field, html);
        fetch(apiUrl(), { method:'POST', headers:{'X-CSRFToken': csrf()}, body:data, credentials:'same-origin' })
          .then(function(r){ return r.json().then(function(j){ return {ok:r.ok, j:j}; }); })
          .then(function(res){
            if (!res.ok || !res.j.success) { toast(res.j && res.j.error ? res.j.error : 'Save failed', 'err'); return; }
            el.innerHTML = html; toast('Saved'); closeRich();
          })
          .catch(function(){ toast('Network error', 'err'); });
      });
    }
    if (!richCloseBtn.__mwBound){ richCloseBtn.__mwBound = true; richCloseBtn.addEventListener('click', closeRich); }
    if (!richCancelBtn.__mwBound){ richCancelBtn.__mwBound = true; richCancelBtn.addEventListener('click', function(){
      if (richTarget) richTarget.el.innerHTML = richTarget.original; closeRich();
    }); }
  }
  function closeRich(){
    if (richModal) richModal.style.display = 'none';
    richTarget = null;
  }
  function beginEditFallback(el){
    // Fallback to simple contenteditable when CKEditor not available
    var model = el.getAttribute('data-mw-model');
    var field = el.getAttribute('data-mw-field');
    var originalHTML = el.innerHTML;
    el.setAttribute('contenteditable', 'true');
    el.focus();
    var bar = document.createElement('div');
    bar.className = 'mw-action'; bar.style.right = '-10px'; bar.style.top = '-10px'; bar.textContent = '✓';
    var cancel = document.createElement('button'); cancel.type='button'; cancel.className='mw-action'; cancel.style.right='22px'; cancel.style.top='-10px'; cancel.textContent='↺';
    cancel.addEventListener('click', function(){ el.innerHTML = originalHTML; finish.call(el); });
    bar.addEventListener('click', function(){ saveText(el, model, field, originalHTML); });
    var old = el.querySelector(':scope > .mw-action'); if (old) old.remove();
    el.appendChild(bar); el.appendChild(cancel);
  }

  function bindCategoryGroups(){
    $all('.mw-cat-group').forEach(function(group){
      if (group.__mwBound) return; group.__mwBound = true;
      group.addEventListener('change', function(){
        var model = group.getAttribute('data-mw-model');
        var id = group.getAttribute('data-mw-id');
        var field = group.getAttribute('data-mw-cat-group') || 'categories';
        var selected = $all('input[type="checkbox"]:checked', group).map(function(cb){ return cb.value; });
        // Update adjacent text view if present
        var display = group.closest('.video-admin-panel') && group.closest('.video-admin-panel').querySelector('[data-mw-model="'+model+'"][data-mw-id="'+id+'"][data-mw-field="'+field+'"]');
        if (display) display.textContent = selected.join(', ');
        var data = collectPayload(group, model, field, selected.join(', '));
        fetch(apiUrl(), { method:'POST', headers:{'X-CSRFToken': csrf()}, body:data, credentials:'same-origin' })
          .then(function(r){ return r.json().then(function(j){ return {ok:r.ok, j:j}; }); })
          .then(function(res){ if (!res.ok || !res.j.success) toast(res.j && res.j.error ? res.j.error : 'Save failed', 'err'); else toast('Saved'); })
          .catch(function(){ toast('Network error', 'err'); });
      });
    });
  }

  function apiUrl(){ return window.MW_INLINE.api(); }
  function csrf(){ return window.MW_INLINE.csrftoken || ''; }
  function lang(){ return (window.MW_INLINE.lang || 'en').slice(0,2); }

  function buildToggle(){
    var host = document.getElementById('mw-inline-toggle');
    if (!host) return;
    var btn = document.createElement('button');
    btn.className = 'mw-btn';
    btn.type = 'button';
    btn.textContent = 'Edit mode';
    btn.addEventListener('click', function(){ setMode(!state.on); });
    host.appendChild(btn);
    // restore last state for convenience
    try { if (localStorage.getItem('mw_edit_on') === '1') setMode(true); } catch(e){}
    function setMode(on){
      state.on = on; btn.classList.toggle('on', !!on); btn.textContent = on ? 'Editing…' : 'Edit mode';
      localStorage.setItem('mw_edit_on', on ? '1' : '0');
      if (on) enable(); else disable();
    }
    state._setMode = setMode;
  }

  function enable(){
    $all('[data-mw-model]').forEach(function(el){
      el.classList.add('mw-editable');
      addAction(el);
    });
    bindCategoryGroups();
  }
  function disable(){
    $all('.mw-editable').forEach(function(el){
      el.classList.remove('mw-editable');
      var a = el.querySelector(':scope > .mw-action'); if (a) a.remove();
      el.removeAttribute('contenteditable');
    });
  }

  function addAction(el){
    // Avoid duplicates
    if (el.querySelector(':scope > .mw-action')) return;
    var act = document.createElement('button');
    act.type = 'button';
    act.className = 'mw-action';
    // 🖉
    act.textContent = '✎';
    act.title = 'Edit';
    act.addEventListener('click', function(e){ e.preventDefault(); beginEdit(el); });
    el.style.position = el.style.position || 'relative';
    el.appendChild(act);
  }

  function beginEdit(el){
    var model = el.getAttribute('data-mw-model');
    var field = el.getAttribute('data-mw-field');
    if (!model || !field) return;

    // Special case: categories editor via prompt (comma-separated slugs)
    if (model === 'video' && field === 'categories') {
      var current = el.textContent.trim();
      var next = window.prompt('Enter category slugs (comma-separated):', current);
      if (next == null) return; // canceled
      el.classList.add('mw-saving');
      var data = collectPayload(el, model, field, next);
      fetch(apiUrl(), { method:'POST', headers: { 'X-CSRFToken': csrf() }, body: data, credentials: 'same-origin' })
        .then(function(r){ return r.json().then(function(j){ return {ok:r.ok, j:j}; }); })
        .then(function(res){
          el.classList.remove('mw-saving');
          if (!res.ok || !res.j.success) { toast(res.j && res.j.error ? res.j.error : 'Save failed', 'err'); return; }
          var slugs = (res.j.data && res.j.data.categories) || [];
          el.textContent = slugs.join(', ');
          toast('Saved');
        })
        .catch(function(){ el.classList.remove('mw-saving'); toast('Network error', 'err'); });
      return;
    }

    // Rich text via CKEditor modal
    if (el.getAttribute('data-mw-rich') === '1' && window.ClassicEditor) {
      openRichEditor(el, model, field);
      return;
    }

    if (isFileField(model, field)) {
      openFilePicker(el, model, field);
      return;
    }

    // contenteditable simple editor; for long HTML (article content) allow multiline
    var originalHTML = el.innerHTML;
    el.setAttribute('contenteditable', 'true');
    el.focus();

    // build mini toolbar
    var bar = document.createElement('div');
    bar.className = 'mw-action';
    bar.style.right = '-10px';
    bar.style.top = '-10px';
    bar.textContent = '✓';
    bar.title = 'Save';
    var cancel = document.createElement('button');
    cancel.type = 'button'; cancel.className = 'mw-action'; cancel.style.right = '22px'; cancel.style.top = '-10px'; cancel.textContent = '↺'; cancel.title='Cancel';
    cancel.addEventListener('click', function(){ el.innerHTML = originalHTML; finish(); });
    bar.addEventListener('click', function(){ saveText(el, model, field, originalHTML); });

    // replace pencil
    var old = el.querySelector(':scope > .mw-action'); if (old) old.remove();
    el.appendChild(bar); el.appendChild(cancel);
  }

  function isFileField(model, field){
    if (model === 'articlepost' && field === 'cover_image') return true;
    if (model === 'usefulresource' && field === 'image') return true;
    if (model === 'video' && field === 'thumbnail') return true;
    return false;
  }

  function openFilePicker(el, model, field){
    var input = document.createElement('input');
    input.type = 'file';
    input.accept = 'image/*';
    input.addEventListener('change', function(){
      if (!input.files || !input.files[0]) return;
      uploadFile(el, model, field, input.files[0]);
    });
    input.click();
  }

  function finish(){
    // restore pencil
    $all('.mw-action', this).forEach(function(a){ a.remove(); });
    addAction(this);
  }

  function collectPayload(el, model, field, value){
    var data = new FormData();
    data.append('model', model);
    data.append('field', field);
    var key = el.getAttribute('data-mw-key');
    var id = el.getAttribute('data-mw-id');
    if (key) data.append('key', key);
    if (id) data.append('object_id', id);
    var l = lang();
    if (l && l !== 'en') data.append('lang', l);
    if (typeof value === 'string') data.append('value', value);
    return data;
  }

  function saveText(el, model, field, originalHTML){
    var html = el.innerHTML;
    el.classList.add('mw-saving');
    var data = collectPayload(el, model, field, html);
    fetch(apiUrl(), {
      method: 'POST',
      headers: { 'X-CSRFToken': csrf() },
      body: data,
      credentials: 'same-origin'
    }).then(function(r){ return r.json().then(function(j){ return {ok:r.ok, j:j}; }); })
      .then(function(res){
        el.classList.remove('mw-saving');
        // remove toolbar and restore pencil
        $all(':scope > .mw-action', el).forEach(function(a){ a.remove(); });
        addAction(el);
        el.removeAttribute('contenteditable');
        if (!res.ok || !res.j.success) {
          el.innerHTML = originalHTML;
          toast(res.j && res.j.error ? res.j.error : 'Save failed', 'err');
        } else {
          // Reflect URL changes in Visit buttons
          if (model === 'usefulresource' && field === 'url') {
            var id = el.getAttribute('data-mw-id');
            var raw = el.textContent.trim();
            $all('[data-mw-bind-url="usefulresource:'+id+'"]').forEach(function(a){ a.setAttribute('href', raw); });
          }
          toast('Saved');
        }
      }).catch(function(){
        el.classList.remove('mw-saving');
        el.innerHTML = originalHTML;
        toast('Network error', 'err');
      });
  }

  function uploadFile(el, model, field, file){
    el.classList.add('mw-saving');
    var data = collectPayload(el, model, field);
    data.append('file', file);
    fetch(apiUrl(), {
      method: 'POST',
      headers: { 'X-CSRFToken': csrf() },
      body: data,
      credentials: 'same-origin'
    }).then(function(r){ return r.json().then(function(j){ return {ok:r.ok, j:j}; }); })
      .then(function(res){
        el.classList.remove('mw-saving');
        if (!res.ok || !res.j.success) {
          toast(res.j && res.j.error ? res.j.error : 'Upload failed', 'err');
        } else {
          var url = res.j && res.j.data && res.j.data.url;
          if (url && el.tagName === 'IMG') el.setAttribute('src', url);
          toast('Uploaded');
        }
      }).catch(function(){
        el.classList.remove('mw-saving');
        toast('Network error', 'err');
      });
  }

  // Boot
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', buildToggle);
  else buildToggle();
})();
