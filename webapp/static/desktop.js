'use strict';

// In the desktop app the window cannot download files the way a browser does, so the
// server saves them straight into the Downloads folder. In a browser nothing changes.
// The footer also says which version of the app is installed.
window.isDesktop = false;
fetch('/api/info').then((r) => r.json()).then((info) => {
  window.isDesktop = !!info.desktop;
  const name = document.querySelector('.site-footer-name');
  if (info.version && name) name.textContent = `docx2moodle ${info.version}`;
}).catch(() => {});

function desktopToast(message, kind = 'info', ms = 6000) {
  let wrap = document.getElementById('toasts');
  if (!wrap) {
    wrap = document.createElement('div');
    wrap.id = 'toasts';
    wrap.className = 'toast-wrap';
    wrap.setAttribute('role', 'status');
    document.body.append(wrap);
  }
  const el = document.createElement('div');
  el.className = `toast toast-${kind}`;
  el.textContent = message;
  wrap.append(el);
  setTimeout(() => el.remove(), ms);
}

// POSTs to a save endpoint; returns the response so the caller can read problems (422).
async function saveToDownloads(url) {
  return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
}

document.addEventListener('click', async (e) => {
  const link = e.target.closest && e.target.closest('a[href="/sample-quiz.docx"]');
  if (!link || !window.isDesktop) return;
  e.preventDefault();
  try {
    const res = await saveToDownloads('/api/sample/save');
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Could not save the sample file.');
    desktopToast(`Saved ${data.name} to your Downloads folder.`);
  } catch (err) {
    desktopToast(err.message || 'Could not save the sample file.', 'error');
  }
});
