// Ambient particle field behind the page.
// Warm palette to match #120c0e — embers rather than cold white dots.
(function () {
  if (typeof particlesJS !== "function") return;

  var calm = window.matchMedia &&
             window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  particlesJS("particles-js", {
    particles: {
      number: { value: 140, density: { enable: true, value_area: 900 } },
      color: { value: ["#f2a65a", "#c9793a", "#a3918f"] },
      shape: { type: "circle" },
      opacity: { value: 0.28, random: true },
      size: { value: 2, random: true },
      line_linked: { enable: false },
      move: {
        enable: !calm,
        speed: 0.8,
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
