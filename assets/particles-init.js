// Ambient particle field behind the page.
// Reads --particle-1..3 from CSS so switching themes updates particles automatically.
(function () {
  if (typeof particlesJS !== "function") return;

  var calm = window.matchMedia &&
             window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var styles = getComputedStyle(document.documentElement);
  var colors = [
    styles.getPropertyValue("--particle-1").trim() || "#c4bbaf",
    styles.getPropertyValue("--particle-2").trim() || "#a5978b",
    styles.getPropertyValue("--particle-3").trim() || "#8d5b4c"
  ];

  particlesJS("particles-js", {
    particles: {
      number: { value: 130, density: { enable: true, value_area: 900 } },
      color: { value: colors },
      shape: { type: "circle" },
      opacity: { value: 0.26, random: true },
      size: { value: 2, random: true },
      line_linked: { enable: false },
      move: {
        enable: !calm,
        speed: 0.75,
        random: true,
        straight: false,
        out_mode: "out"
      }
    },
    interactivity: {
      detect_on: "window",
      events: {
        onhover: { enable: false },
        onclick: { enable: !calm, mode: "repulse" },
        resize: true
      },
      modes: {
        repulse: { distance: 90, duration: 0.6 }
      }
    },
    retina_detect: true
  });
})();
