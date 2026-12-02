// Small page helpers that replace inline event handlers, so the Content-Security-Policy can
// refuse every inline script that doesn't carry the page's nonce.
//   <form data-confirm="Delete this?">   asks before submitting
//   <button data-print>                  prints the page
//   <a data-reload>                      reloads the page
document.addEventListener('submit', e => {
    const msg = e.target.getAttribute && e.target.getAttribute('data-confirm');
    if (msg && !window.confirm(msg)) { e.preventDefault(); e.stopImmediatePropagation(); }
}, true);
document.addEventListener('click', e => {
    if (e.target.closest('[data-print]')) { e.preventDefault(); window.print(); return; }
    if (e.target.closest('[data-reload]')) { e.preventDefault(); location.reload(); }
});
