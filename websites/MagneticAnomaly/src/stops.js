// Single source of truth for the ScrollHUD stop navigation. Coordinates are
// the camera's resting state at the START of each stop's pinned section —
// i.e. exactly where the ScrollTrigger onUpdate math (App.jsx useGSAP block)
// places the camera at progress 0 of the `triggerId` trigger.
// pointToPointNavigate snaps the scrollbar to that trigger's start AND tweens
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
    // hero orbit start — equal to globalCamera's initial position (π * 0.45)
    pos: new THREE.Vector3(
      -40 + Math.cos(Math.PI * 0.45) * 15,
      -5,
      405 + Math.sin(Math.PI * 0.45) * 15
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
    id: 'manifesto',
    num: '03',
    name: 'Manifesto',
    triggerId: 'manifesto',
    // saturn high orbit start (angle π/2): x + cos(π/2)*120, z + sin(π/2)*120
    pos: new THREE.Vector3(-15, 35, 75),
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
    // Unpinned: snap anchors the app list's top 80px below the viewport top
    // (computed from the live rect, clamped to the scrollable range) instead
    // of a pin start. The footer below is scroll-past content, not a stop.
    snapToTop: 'system-index',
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
