import './landing.css';

// Marks the nav link of the section in view (progressive enhancement; the page works without it).
const links = document.querySelectorAll<HTMLAnchorElement>('.nav nav a');
if ('IntersectionObserver' in window) {
  const io = new IntersectionObserver(
    (entries) => {
      for (const e of entries) {
        if (!e.isIntersecting) continue;
        links.forEach((a) =>
          a.toggleAttribute('aria-current', a.getAttribute('href') === `#${e.target.id}`),
        );
      }
    },
    { rootMargin: '-40% 0px -55% 0px' },
  );
  document.querySelectorAll('main section[id]').forEach((s) => io.observe(s));
}
