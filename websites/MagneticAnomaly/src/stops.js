// Single source of truth for the ScrollHUD stop navigation. Coordinates are
// the camera's resting state at the START of each stop's pinned section —
// i.e. exactly where the ScrollTrigger onUpdate math (App.jsx useGSAP block)
// places the camera at progress 0 of the `triggerId` trigger. Two stops
// carry `landingProgress` (Origin, Interlude): their hops land that far into
// the pin instead of at its start, so the top bar has finished revealing on
// arrival (its clip-path open completes at 0.4 of the pin), and their
// coordinates are the scrub pose AT that progress — landing still equals
// scroll-resume.
// pointToPointNavigate snaps the scrollbar to that position AND tweens
// globalCamera to these values, so the landing state and the scroll-resume
// state are identical: no camera drift on the first scroll tick after a jump.
//
// Verified against App.jsx orbit constants:
//   hero:      orbit angle π*0.45 → π*0.6,  radius 15,  center Enceladus
//   payloads:  orbit angle π → 0,           radius 50,  center Ceres
//   manifesto: orbit angle π/2 → 0,         radius 120, y 35, center Saturn
//   commlink:  orbit angle 0 → -π/2,        radius 60,  center Makemake
// Directory (gap-to-footer) is unpinned — the camera rests at commlink's END
// state (angle -π/2), which is where scroll-scrubbing leaves it.

import * as THREE from 'three';

export const STOPS = [
  {
    id: 'origin',
    num: '01',
    name: 'Origin',
    triggerId: 'hero',
    // Land at pin progress 0.45 — just past the hero bar reveal (completes
    // at 0.4) so the bar is already in on arrival. pos is the scrub pose at
    // that progress: angle = π*0.45 + 0.45 * (π*0.6 − π*0.45) sweep.
    landingProgress: 0.45,
    pos: new THREE.Vector3(
      -40 + Math.cos(Math.PI * (0.45 + 0.45 * 0.15)) * 15,
      -5,
      405 + Math.sin(Math.PI * (0.45 + 0.45 * 0.15)) * 15
    ),
    lookAt: new THREE.Vector3(-40, -5, 405),
  },
  {
    id: 'portfolio',
    num: '02',
    name: 'Portfolio',
    triggerId: 'payloads',
    expandable: true,
    // ceres orbit start (angle π): 150 + cos(π)*50, -100 + sin(π)*50
    pos: new THREE.Vector3(100, 20, -100),
    lookAt: new THREE.Vector3(150, 20, -100),
  },
  {
    // Shown in the nav as "Interlude" (the stop carries a quote now). The id,
    // the section and its triggers keep the older name 'manifesto'.
    id: 'manifesto',
    num: '03',
    name: 'Interlude',
    triggerId: 'manifesto',
    // Same rule as Origin: land at pin progress 0.45, past the manifesto
    // bar reveal (completes at 0.4). pos is the scrub pose at 0.45 of the
    // saturn high orbit — angle = π/2 * (1 − 0.45), radius 120, y 35.
    landingProgress: 0.45,
    pos: new THREE.Vector3(
      -15 + Math.cos((Math.PI / 2) * 0.55) * 120,
      35,
      -45 + Math.sin((Math.PI / 2) * 0.55) * 120
    ),
    lookAt: new THREE.Vector3(-15, 0, -45),
  },
  {
    id: 'contact',
    num: '04',
    name: 'Contact',
    triggerId: 'commlink',
    // makemake orbit start (angle 0): -150 + cos(0)*60
    pos: new THREE.Vector3(-90, -30, 50),
    lookAt: new THREE.Vector3(-150, -30, 50),
  },
  {
    id: 'directory',
    num: '05',
    name: 'Directory',
    triggerId: 'gap-to-footer',
    // Unpinned full-viewport final screen: snaps to the top of #gap-to-footer
    // (which equals maxScroll whenever the 5 apps + footer fit inside 100dvh,
    // and lands cleanly at the top of the app list on ultra-short viewports).
    snapToTop: 'gap-to-footer',
    snapOffset: 0,
    // commlink orbit end (angle -π/2) — the resting state this unpinned
    // section inherits from the camera trigger above it
    pos: new THREE.Vector3(-150, -30, -10),
    lookAt: new THREE.Vector3(-150, -30, 50),
  },
];

export default STOPS;

// Ceres orbit parameters, matching the payloads ScrollTrigger math in
// App.jsx (angle sweeps PI -> 0 linearly with pin progress, radius 50).
// Gives the camera's resting pose for any carousel progress — used by the
// panel-level point-to-point jump so the landing pose equals the pose
// scrubbing would produce at the snapped scroll position.
export const ceresPoseAtProgress = (progress) => {
  const angle = Math.PI * (1 - progress);
  return {
    pos: new THREE.Vector3(150 + Math.cos(angle) * 50, 20, -100 + Math.sin(angle) * 50),
    lookAt: new THREE.Vector3(150, 20, -100),
  };
};
