/* ══════════════════════════════════════
   DTC SmartBus — login.js
   Handles: portal selection, ripple,
   keyboard a11y, login form logic
══════════════════════════════════════ */

/* ── Portal Selection (index.html) ── */

function navigate(portal, e) {
  const card = e.currentTarget;

  // ripple effect
  const ripple = document.createElement('span');
  ripple.classList.add('ripple');
  const rect = card.getBoundingClientRect();
  ripple.style.left = (e.clientX - rect.left - 30) + 'px';
  ripple.style.top  = (e.clientY - rect.top  - 30) + 'px';
  card.appendChild(ripple);
  setTimeout(() => ripple.remove(), 600);

  // fade out then redirect
  card.style.transition = 'transform 0.15s, opacity 0.3s';
  card.style.opacity = '0.7';

  sessionStorage.setItem('dtcPortal', portal);

  setTimeout(() => {
    // ✅ FIXED: use Flask routes, not .html files
    window.location.href = portal === 'admin' ? '/admin/login' : '/user/login';
  }, 300);
}

// Keyboard accessibility for cards
document.querySelectorAll('.card').forEach(card => {
  card.setAttribute('tabindex', '0');
  card.setAttribute('role', 'button');
  card.addEventListener('keydown', e => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      card.click();
    }
  });
});


/* ── Login Page (login.html) ── */

(function initLoginPage() {
  const indicator = document.getElementById('portalIndicator');
  if (!indicator) return;

  const portal = sessionStorage.getItem('dtcPortal') || 'admin';
  const label  = document.getElementById('portalLabel');
  const icon   = document.getElementById('portalIcon');

  if (portal === 'user') {
    if (label) label.textContent = 'User Portal';
    if (icon)  icon.innerHTML = '<path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5a2.5 2.5 0 110-5 2.5 2.5 0 010 5z"/>';
  } else {
    if (label) label.textContent = 'Admin Portal';
  }
})();

/**
 * Toggle password visibility
 */
const togglePwBtn = document.getElementById('togglePw');
const passwordInput = document.getElementById('password');
const eyeIcon = document.getElementById('eyeIcon');

if (togglePwBtn && passwordInput) {
  togglePwBtn.addEventListener('click', () => {
    const isHidden = passwordInput.type === 'password';
    passwordInput.type = isHidden ? 'text' : 'password';
    if (eyeIcon) {
      eyeIcon.innerHTML = isHidden
        ? '<path d="M17.94 17.94A10.07 10.07 0 0112 20c-7 0-11-8-11-8a18.45 18.45 0 015.06-5.94M9.9 4.24A9.12 9.12 0 0112 4c7 0 11 8 11 8a18.5 18.5 0 01-2.16 3.19m-6.72-1.07a3 3 0 11-4.24-4.24M1 1l22 22"/>'
        : '<path d="M12 4.5C7 4.5 2.73 7.61 1 12c1.73 4.39 6 7.5 11 7.5s9.27-3.11 11-7.5c-1.73-4.39-6-7.5-11-7.5zM12 17c-2.76 0-5-2.24-5-5s2.24-5 5-5 5 2.24 5 5-2.24 5-5 5zm0-8c-1.66 0-3 1.34-3 3s1.34 3 3 3 3-1.34 3-3-1.34-3-3-3z"/>';
    }
  });
}

/**
 * Handle login form submission.
 * Sends credentials to Flask backend via POST.
 */
function handleLogin() {
  const usernameEl = document.getElementById('username');
  const passwordEl = document.getElementById('password');
  const errorMsg   = document.getElementById('errorMsg');
  const btnText    = document.getElementById('btnText');
  const btnLoader  = document.getElementById('btnLoader');
  const btnArrow   = document.getElementById('btnArrow');

  if (!usernameEl || !passwordEl) return;

  const username = usernameEl.value.trim();
  const password = passwordEl.value;
  const portal   = sessionStorage.getItem('dtcPortal') || 'admin';

  if (errorMsg) { errorMsg.classList.remove('show'); }

  if (!username || !password) {
    showError('Please fill in both fields.');
    return;
  }

  setLoading(true);

  // ✅ FIXED: POST to Flask instead of checking credentials in JS
  const endpoint = portal === 'admin' ? '/admin/login' : '/user/login';

  fetch(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: `username=${encodeURIComponent(username)}&password=${encodeURIComponent(password)}`
  })
  .then(res => {
    if (res.ok && res.redirected) {
      // Flask redirected us — follow it
      window.location.href = res.url;
    } else if (res.ok) {
      // ✅ FIXED: correct Flask routes
      window.location.href = portal === 'admin' ? '/admin' : '/cluster';
    } else {
      setLoading(false);
      showError('Invalid credentials. Please try again.');
    }
  })
  .catch(() => {
    setLoading(false);
    showError('Connection error. Please try again.');
  });

  function showError(msg) {
    if (!errorMsg) return;
    errorMsg.textContent = msg;
    errorMsg.classList.add('show');
  }

  function setLoading(loading) {
    if (btnText)   btnText.style.display   = loading ? 'none'         : 'inline';
    if (btnLoader) btnLoader.style.display = loading ? 'inline-block' : 'none';
    if (btnArrow)  btnArrow.style.display  = loading ? 'none'         : 'inline';
  }
}

// Allow Enter key to submit login form
if (document.getElementById('loginBox')) {
  document.addEventListener('keydown', e => {
    if (e.key === 'Enter') handleLogin();
  });
}