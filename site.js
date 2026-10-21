/* HydraComix — navbar behaviour (language menu + mobile menu).
   Page text is generated per language by build.py from the translations workbook;
   this file only handles interaction. */

function closeLangMenu() {
  document.querySelector('.lang-dropdown')?.classList.remove('open');
  document.querySelector('.lang-btn')?.setAttribute('aria-expanded', 'false');
}

function toggleLangMenu() {
  const dropdown = document.querySelector('.lang-dropdown');
  const button = document.querySelector('.lang-btn');
  if (!dropdown || !button) return;
  const isOpen = dropdown.classList.toggle('open');
  button.setAttribute('aria-expanded', String(isOpen));
  if (isOpen) {
    dropdown.querySelector('.lang-option:not([disabled])')?.focus();
  }
}

function handleLangKeydown(e) {
  const dropdown = document.querySelector('.lang-dropdown');
  if (!dropdown) return;

  if (e.key === 'Escape') {
    closeLangMenu();
    document.querySelector('.lang-btn')?.focus();
    return;
  }

  const options = [...dropdown.querySelectorAll('.lang-option:not([disabled])')];
  const currentIndex = options.indexOf(document.activeElement);
  if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && options.length) {
    e.preventDefault();
    const direction = e.key === 'ArrowDown' ? 1 : -1;
    const nextIndex = currentIndex === -1 ? 0 : (currentIndex + direction + options.length) % options.length;
    options[nextIndex].focus();
  }
}

function toggleMobileNav() {
  const nav = document.querySelector('.nav-links');
  const button = document.querySelector('.hamburger');
  if (!nav || !button) return;
  const isOpen = nav.classList.toggle('open');
  button.setAttribute('aria-expanded', String(isOpen));
}

document.addEventListener('DOMContentLoaded', () => {
  document.querySelector('.lang-btn')?.addEventListener('click', toggleLangMenu);
  document.querySelector('.hamburger')?.addEventListener('click', toggleMobileNav);
  document.addEventListener('keydown', handleLangKeydown);
  document.addEventListener('click', e => {
    const dropdown = document.querySelector('.lang-dropdown');
    if (dropdown && !dropdown.contains(e.target)) closeLangMenu();
  });
});
