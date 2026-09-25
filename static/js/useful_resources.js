function openResourceDetails(title, imageUrl, description, externalUrl) {
  try {
    const layer = document.getElementById('resource-detail');
    const titleEl = document.getElementById('detailTitle');
    const imgEl = document.getElementById('detailImage');
    const descEl = document.getElementById('detailDesc');
    const visitEl = document.getElementById('detailVisit');

    // If any critical DOM node is missing, fall back to normal navigation
    if (!layer || !titleEl || !descEl || !visitEl) return false;

    titleEl.textContent = title || '';
    if (imageUrl) { imgEl.src = imageUrl; imgEl.alt = title || ''; imgEl.style.display = ''; }
    else { if (imgEl) { imgEl.removeAttribute('src'); imgEl.style.display = 'none'; } }
    descEl.textContent = description || '';
    if (externalUrl) { visitEl.href = externalUrl; visitEl.style.display = ''; }
    else { visitEl.removeAttribute('href'); visitEl.style.display = 'none'; }

    layer.style.display = 'block';
    document.body.style.overflow = 'hidden';
    try { history.pushState({resourceDetail:true}, '', '#details'); } catch(_) {}
    window.addEventListener('popstate', handlePopStateOnce, { once: true });
    return true;
  } catch(e){ console.error(e); return false; }
}

function handlePopStateOnce(){ closeResourceDetail(); }

function closeResourceDetail(){
  const layer = document.getElementById('resource-detail');
  if (layer) layer.style.display = 'none';
  document.body.style.overflow = '';
  if (location.hash === '#details') {
    try { history.replaceState({}, '', location.pathname + location.search); } catch(_) {}
  }
}

function closeResourceModal(){
  const backdrop = document.getElementById('resource-modal-backdrop');
  const modal = document.getElementById('resource-modal');
  if (backdrop) backdrop.style.display = 'none';
  if (modal) modal.style.display = 'none';
  document.body.style.overflow = '';
  document.removeEventListener('keydown', escHandler);
}

function escHandler(e){ if (e.key === 'Escape') { closeResourceDetail(); closeResourceModal(); } }

function canOpenOverlay(){
  return !!(document.getElementById('resource-detail') &&
            document.getElementById('detailTitle') &&
            document.getElementById('detailDesc') &&
            document.getElementById('detailVisit'));
}

document.addEventListener('DOMContentLoaded', function(){
  document.querySelectorAll('.resource-details-btn').forEach(function(btn){
    btn.addEventListener('click', function(e){
      if (!canOpenOverlay()) return; // let browser follow link
      const ok = openResourceDetails(
        btn.getAttribute('data-title') || '',
        btn.getAttribute('data-image') || '',
        btn.getAttribute('data-description') || '',
        btn.getAttribute('data-url') || ''
      );
      if (ok) e.preventDefault(); // only intercept if overlay opened
    });
  });
  document.addEventListener('keydown', function(e){ if(e.key === 'Escape'){ closeResourceDetail(); } });
});

document.addEventListener('click', function(e){
  const btn = e.target.closest && e.target.closest('.resource-details-btn');
  if (!btn) return;
  if (!canOpenOverlay()) return; // let browser follow link
  const ok = openResourceDetails(
    btn.getAttribute('data-title') || '',
    btn.getAttribute('data-image') || '',
    btn.getAttribute('data-description') || '',
    btn.getAttribute('data-url') || ''
  );
  if (ok) e.preventDefault();
});

function copyWallet(id) {
  const el = document.getElementById(id);
  if (!el) return;
  const text = el.textContent;
  navigator.clipboard.writeText(text).then(function() {
    alert('Wallet address copied!');
  }, function() {
    alert('Failed to copy. Please copy manually.');
  });
}
