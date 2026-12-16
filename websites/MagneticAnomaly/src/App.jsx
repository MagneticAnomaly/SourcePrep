import React, { useRef, useState, useLayoutEffect, useEffect, useCallback, Suspense, memo } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { Sphere, Ring, Icosahedron, Stars, useTexture } from '@react-three/drei';
import * as THREE from 'three';
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { ScrollSmoother } from 'gsap/ScrollSmoother';
import { MagneticParticles, EnceladusParticles, CeresParticles, MakemakeParticles, SaturnParticles } from './particles';
import { PlanetMaterial } from './planets';
import Payloads from './portfolio/Payloads';
import { mockupReveal } from './portfolio/mockups';
import { panels } from './portfolio/panels-data';
import { EffectComposer, Bloom } from '@react-three/postprocessing';
import { Terminal, Smartphone, Lock, Activity, Shield, ArrowRight, XSquare, ExternalLink, Mail } from 'lucide-react'; // MessageSquare parks with the FAQ block (CommLink)
import { useGSAP } from '@gsap/react';
import { ScrollHUD } from './ScrollHUD';
import { STOPS, ceresPoseAtProgress } from './stops';

gsap.registerPlugin(ScrollTrigger, ScrollSmoother);

ScrollTrigger.config({ ignoreMobileResize: true });
// ScrollSmoother owns scrolling site-wide (created in useGSAP below, before
// any trigger builds). One writer for scroll AND content motion — the days
// of normalizeScroll's synthetic momentum fighting native iOS scrolling
// (frozen page / dead-stop flicks / divergent overshoot) are over:
// `smooth: 0` keeps desktop wheel native-feeling exactly as before;
// `smoothTouch: 0.1` gives touch real inertia with iOS-safe normalization
// inside Smoother's own engine, and pins live inside the smooth content.
// DEV gates (?ns=, ?pin=) stay for on-device A/B (dead code in prod).
const NSMODE = import.meta.env.DEV ? new URLSearchParams(location.search).get('ns') : null;
const PIN_TYPE = import.meta.env.DEV && new URLSearchParams(location.search).get('pin') === 'transform' ? 'transform' : undefined;

// Scroll helpers used by every nav path (flights + panel hops). They talk to
// the Smoother when it exists so scroll writes land in its virtual scroller;
// window.scrollTo fallback keeps them correct outside the wrapper too.
const scrollJumpNow = (y) => {
  const sm = ScrollSmoother.get();
  if (sm) sm.scrollTop(y, true);
  else window.scrollTo({ top: y, behavior: 'instant' });
};
const scrollSmoothTo = (y) => {
  const sm = ScrollSmoother.get();
  if (sm) sm.scrollTo(y, true);
  else window.scrollTo({ top: y, behavior: 'smooth' });
};
const currentScrollY = () => ScrollSmoother.get()?.scrollTop() ?? window.scrollY;

// DEV-ONLY bisection harness for the WebGL flicker report. Visit with
// ?nogl=<flag>[,<flag>...] to disable individual recent WebGL features and
// observe whether the flicker survives. Flags:
//   moon-normal   — hero moon's runtime-generated normal map off
//   ceres-normal  — Ceres pre-baked normal map off
//   atmosphere    — atmosphere glow off on every planet (uniform-driven)
//   roughmod      — roughness modulation off on every planet (uniform-driven)
//   bump          — bump perturbation off on every planet (uniform-driven)
//   bloom         — the Bloom post-processing pass off (scene renders direct)
// Dead code in production builds.
const NOGL = import.meta.env.DEV
  ? new Set(
      (new URLSearchParams(window.location.search).get('nogl') || '')
        .split(',')
        .filter(Boolean)
    )
  : new Set();

// DEV-ONLY Safari performance bisection harness. Visit with ?perf=<flag>[,<flag>...]
// Flags: baseline, msaa, dpr1, nobloom, noblur, noshadow, nomask,
//        noparticles, noasteroids, novoice, noplanets, nocanvas, nodom
// Dead code in production builds.
const PERF = import.meta.env.DEV
  ? new Set(
      (new URLSearchParams(window.location.search).get('perf') || '')
        .split(',')
        .filter(Boolean)
    )
  : new Set();

/** ====== WEBGL BACKGROUND ====== */
function AsteroidField({ count = 150 }) {
  const meshRef = useRef();
  const dummy = new THREE.Object3D();
  const particles = React.useMemo(() => {
    const temp = [];
    for (let i = 0; i < count; i++) {
      const x = (Math.random() - 0.5) * 800;
      const y = (Math.random() - 0.5) * 400;
      const z = (Math.random() - 0.5) * 800;
      const scale = Math.random() * 0.8 + 0.1;
      temp.push({ x, y, z, scale });
    }
    return temp;
  }, [count]);

  useFrame(() => {
    particles.forEach((particle, i) => {
      dummy.position.set(particle.x, particle.y, particle.z);
      dummy.scale.set(particle.scale, particle.scale, particle.scale);
      dummy.rotation.x += 0.001;
      dummy.rotation.y += 0.002;
      dummy.updateMatrix();
      meshRef.current.setMatrixAt(i, dummy.matrix);
    });
    meshRef.current.instanceMatrix.needsUpdate = true;
  });

  return (
    <instancedMesh ref={meshRef} args={[null, null, count]}>
      <icosahedronGeometry args={[1, 0]} />
      <meshStandardMaterial color="#8B949E" wireframe transparent opacity={0.3} />
    </instancedMesh>
  );
}

function SaturnRings({ ringMap }) {
  const meshRef = useRef();

  useEffect(() => {
    if (meshRef.current) {
      const geometry = meshRef.current.geometry;
      const pos = geometry.attributes.position;
      const v3 = new THREE.Vector3();
      const uvs = [];
      for (let i = 0; i < pos.count; i++) {
        v3.fromBufferAttribute(pos, i);
        // Radius of this vertex (distance from center)
        const radius = v3.length();
        // Map radius from innerRadius(18) to outerRadius(42)  => U coordinate from 0 to 1
        const u = (radius - 18) / (42 - 18);
        uvs.push(u, 0); // V doesn't matter
      }
      geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
    }
  }, []);

  return (
    <Ring ref={meshRef} args={[18, 42, 128]} rotation={[-Math.PI / 2, 0, 0]}>
      <meshStandardMaterial
        map={ringMap}
        color="#FFFFFF"
        transparent
        opacity={0.95}
        depthWrite={false}
        side={THREE.DoubleSide}
        roughness={0.4}
      />
    </Ring>
  );
}

function SaturnScene() {
  const groupRef = useRef();
  const saturnRef = useRef();
  const enceladusRef = useRef();
  const ceresRef = useRef();
  const makemakeRef = useRef();

  // Load standard solar system textures
  const [saturnMap, ceresMap, makemakeMap, ringMap, milkyWayMap, ceresNormalMap] = useTexture([
    '/textures/saturn.jpg',
    '/textures/ceres.jpg',
    '/textures/2k_makemake_fictional.jpg',
    '/textures/2k_saturn_ring_alpha.png',
    '/textures/2k_stars_milky_way.jpg',
    // Pre-baked tangent-space normal for ceres.jpg — Ceres is the only
    // planet that wears a normal map (bump relief measures invisible at
    // its camera distance). TextureLoader keeps it NoColorSpace, which is
    // correct for linear normal data.
    '/textures/ceres_normal.jpg'
  ]);

  useFrame((state) => {
    if (saturnRef.current) {
      saturnRef.current.rotation.y += 0.0005; // Only rotate around Y axis (day/night)
    }
    if (enceladusRef.current) {
      enceladusRef.current.rotation.y -= 0.0025;
    }
    if (ceresRef.current) {
      ceresRef.current.rotation.y += 0.0025;
    }
    if (makemakeRef.current) {
      makemakeRef.current.rotation.y += 0.001;
      makemakeRef.current.rotation.x += 0.0005;
    }
  });

  return (
    <group ref={groupRef} position={[0, 0, 0]}>
      {/* Normalized ambient light to balance textures */}
      <ambientLight intensity={0.4} />
      {/* Front lighting 180 degrees from dark side, balanced */}
      <directionalLight position={[10, 10, 40]} intensity={1.8} color="#FFEAC2" />
      <directionalLight position={[-20, -5, -10]} intensity={0.5} color="#F8F9FA" />

      {/* Saturn Group */}
      <group position={[-15, 0, -45]}>
        {/* Tilted Axis Group for alignment */}
        <group rotation={[Math.PI / 12, 0, Math.PI / 12]}>
          <group ref={saturnRef}>
            <Sphere args={[16, 64, 64]}>
              {PERF.has('noplanets') ? (
                <meshStandardMaterial map={saturnMap} roughness={0.8} metalness={0.0} />
              ) : (
                <PlanetMaterial
                  map={saturnMap}
                  bumpScale={NOGL.has('bump') ? 0 : 0.004}
                  roughness={0.8}
                  metalness={0.0}
                  atmosphereColor="#F6D186"
                  atmospherePower={4.0}
                  atmosphereIntensity={NOGL.has('atmosphere') ? 0 : 0.3}
                />
              )}
            </Sphere>
            {!PERF.has('noparticles') && <SaturnParticles />}
          </group>

          <SaturnRings ringMap={ringMap} />
        </group>
      </group>

      {/* Hero Moon (Enceladus) */}
      <group ref={enceladusRef} position={[-40, -5, 405]}>
        <Sphere args={[2.5, 64, 64]}>
          {PERF.has('noplanets') ? (
            <meshStandardMaterial map={ceresMap} color="#ECECEC" roughness={0.6} metalness={0.0} />
          ) : (
            <PlanetMaterial
              map={ceresMap}
              color="#ECECEC"
              {...(NOGL.has('moon-normal')
                ? {}
                : { generateNormalMap: true, normalScale: 1.5, normalStrength: 3.5 })}
              roughness={0.6}
              metalness={0.0}
              roughnessModulation={NOGL.has('roughmod') ? 0 : 0.45}
              atmosphereColor="#9AD0F5"
              atmospherePower={4.5}
              atmosphereIntensity={NOGL.has('atmosphere') ? 0 : 0.15}
            />
          )}
        </Sphere>
        {!PERF.has('noparticles') && <EnceladusParticles />}
      </group>

      {/* Ceres — only planet with a normal map (pre-baked; PlanetMaterial
          auto-disables bump when one is active). normalScale 8 because the
          baked slopes are ~3x gentler than the runtime generator's and
          mip-average nearly flat at this camera distance — 8x restores
          visible crater relief (measured; 1x reads as a smooth sphere). */}
      <group ref={ceresRef} position={[150, 20, -100]}>
        <Sphere args={[3.5, 32, 32]}>
          {PERF.has('noplanets') ? (
            <meshStandardMaterial map={ceresMap} color="#D8D8D8" roughness={0.88} metalness={0.0} />
          ) : (
            <PlanetMaterial
              map={ceresMap}
              {...(NOGL.has('ceres-normal')
                ? {}
                : { normalMap: ceresNormalMap, normalScale: 8 })}
              color="#D8D8D8"
              roughness={0.88}
              metalness={0.0}
              roughnessModulation={NOGL.has('roughmod') ? 0 : 0.3}
              atmosphereIntensity={0.0}
            />
          )}
        </Sphere>
        {!PERF.has('noparticles') && <CeresParticles />}
      </group>

      {/* Makemake */}
      <group ref={makemakeRef} position={[-150, -30, 50]}>
        <Sphere args={[5.5, 32, 32]}>
          {PERF.has('noplanets') ? (
            <meshStandardMaterial map={makemakeMap} roughness={0.85} metalness={0.0} />
          ) : (
            <PlanetMaterial
              map={makemakeMap}
              bumpScale={NOGL.has('bump') ? 0 : 0.25}
              roughness={0.85}
              metalness={0.0}
              roughnessModulation={NOGL.has('roughmod') ? 0 : 0.3}
              atmosphereColor="#FFD2A8"
              atmospherePower={5.0}
              atmosphereIntensity={NOGL.has('atmosphere') ? 0 : 0.1}
            />
          )}
        </Sphere>
        {!PERF.has('noparticles') && <MakemakeParticles />}
      </group>

      {!PERF.has('noasteroids') && <AsteroidField count={1500} />}

      {/* Milky Way Skybox */}
      <Sphere args={[2500, 64, 64]}>
        <meshBasicMaterial
          map={milkyWayMap}
          side={THREE.BackSide}
          color="#333333"
        />
      </Sphere>
    </group>
  );
}

const HERO_START_ANGLE = Math.PI * 0.45; // Just a tiny bit off-center
const HERO_END_ANGLE = Math.PI * 0.6; // Rotate the opposite direction
const HERO_RADIUS = 15;
const HERO_CENTER = new THREE.Vector3(-40, -5, 405);

export const globalCamera = {
  pos: new THREE.Vector3(
    HERO_CENTER.x + Math.cos(HERO_START_ANGLE) * HERO_RADIUS,
    HERO_CENTER.y,
    HERO_CENTER.z + Math.sin(HERO_START_ANGLE) * HERO_RADIUS
  ),
  lookAt: HERO_CENTER.clone()
};

// Dev-only probes so headless verification can assert camera poses and
// nav-lock/trigger states. Dead-code-eliminated in production builds.
if (import.meta.env.DEV) {
  window.__globalCamera = globalCamera;
  window.__ST = ScrollTrigger;
}

function CameraRig() {
  const currentPos = useRef(globalCamera.pos.clone());
  const currentLookAt = useRef(globalCamera.lookAt.clone());

  useFrame((state) => {
    // 1. Base Target
    const targetPos = globalCamera.pos.clone();
    const targetLookAt = globalCamera.lookAt.clone();

    // 2. Very subtle ambient vertical bob
    const time = state.clock.getElapsedTime();
    targetPos.y += Math.sin(time * 0.5) * 2;

    // 3. Mouse parallax (applied gently on top of the orbit)
    const parallaxOffset = new THREE.Vector3(state.pointer.x * 2, state.pointer.y * 2, 0);
    targetPos.add(parallaxOffset);

    // 4. Smooth damp the actual camera position towards the calculated point
    if (state.clock.elapsedTime < 0.2) {
      currentPos.current.copy(targetPos);
      currentLookAt.current.copy(targetLookAt);
    } else {
      currentPos.current.lerp(targetPos, 0.03);
      currentLookAt.current.lerp(targetLookAt, 0.03);
    }

    state.camera.position.copy(currentPos.current);
    state.camera.lookAt(currentLookAt.current);
  });
  return null;
}

/** ====== COMPONENTS ====== */

// Navbar deleted — replaced by ScrollHUD (right-rail stop navigation in
// ./ScrollHUD.jsx) backed by the STOPS data in ./stops.js.

function Hero({ ready }) {
  const container = useRef();

  // Hide hero text on mount so it doesn't paint before the WebGL scene is ready.
  // Using gsap.set inside useGSAP runs in useLayoutEffect — applies before first paint.
  useGSAP(() => {
    gsap.set(".hero-anim", { autoAlpha: 0, y: 40 });
  }, { scope: container });

  // Animate hero text in only after the scene has rendered its first frame.
  useGSAP(() => {
    if (!ready) return;
    gsap.to(".hero-anim", {
      autoAlpha: 1,
      y: 0,
      duration: 1.5,
      stagger: 0.2,
      ease: "power3.out",
    });
  }, { scope: container, dependencies: [ready] });

  return (
    <section id="hero" ref={container} className="relative w-full h-[100dvh] flex items-center justify-center px-6">
      <div className="text-center w-full z-10 max-w-4xl mx-auto md:mt-20 mt-0">
        <div className="hero-anim inline-block mb-6 px-4 py-1.5 opacity-0 pointer-events-none" style={{ height: '2rem' }}></div>
        <h2 className="hero-anim font-serif text-6xl md:text-8xl italic text-ice mb-8 leading-tight max-md:text-[3.5em] max-md:leading-[1.1] max-md:px-[0.3em] max-md:mt-[0.6em] drop-shadow-[1px_2px_30px_rgba(0,0,0,0.4)]">We Make Things That Don't Exist Yet.</h2>
        <div className="hero-anim relative w-screen ml-[calc(50%-50vw)] flex items-center justify-center my-6" style={{ height: '2.5rem' }}>
          <div className="subtitle-mask-hero absolute w-screen h-full bg-[#030305]/95 backdrop-blur-sm border-y border-white/5 flex items-center justify-center translate-z-0"
            style={{ clipPath: 'polygon(0% 0%, 0% 0%, 0% 100%, 0% 100%)' }}>
            <p className="absolute w-screen text-center font-mono text-[#8B949E] max-md:text-[3.2vw] md:text-xl" style={{ textShadow: '0 0 10px rgba(255,255,255,0.1)' }}>
              So far, mostly apps.
            </p>
          </div>
        </div>

        {/* <a href="#gap-to-payloads" className="hero-anim mt-12 cursor-pointer flex items-center justify-center space-x-3 group mx-auto w-fit no-underline">
          <div className="w-12 h-12 rounded-full border border-titan flex items-center justify-center group-hover:bg-titan transition-all duration-300">
            <ArrowRight className="text-titan group-hover:text-void w-5 h-5 transition-colors" />
          </div>
          <span className="font-mono text-sm tracking-widest text-titan uppercase">Explore Portfolio</span>
        </a> */}
      </div>
    </section>
  );
}

function Manifesto() {
  const container = useRef();

  useGSAP(() => {
    gsap.from(".manifesto-neutral", {
      scrollTrigger: { trigger: container.current, start: "top 70%" },
      y: 20, opacity: 0, duration: 1
    });
    gsap.from(".manifesto-drama", {
      scrollTrigger: { trigger: container.current, start: "top 60%" },
      y: 40, opacity: 0, duration: 1.5, ease: "power3.out"
    });
  }, { scope: container });

  return (
    <>
      <div id="gap-to-manifesto" className="h-[150vh] pointer-events-none" />
      <section id="manifesto" ref={container} className="w-full h-[100dvh] relative z-10 flex flex-col items-center justify-center px-6 pointer-events-none">
        <div className="relative text-center w-full max-w-6xl mx-auto">
          {/* Citation bar: OUT OF FLOW so the quote centers as a unit in
              flow. Anchored to the quote's bottom edge (top: 100% of this
              wrapper, whose only in-flow child is the h2) plus 2.5rem, so
              the gap holds however many lines the quote wraps to. Full
              bleed via left: calc(50% − 50vw), with no CSS transform:
              GSAP's entrance/scrub tweens animate this element's y. */}
          <div className="manifesto-neutral absolute left-[calc(50%-50vw)] top-[calc(100%+2.5rem)] w-screen flex items-center justify-center" style={{ height: '2.5rem' }}>
            <div className="subtitle-mask-manifesto absolute w-screen h-full bg-[#030305]/95 backdrop-blur-sm border-y border-white/5 flex items-center justify-center translate-z-0"
              style={{ clipPath: 'polygon(0% 0%, 0% 0%, 0% 100%, 0% 100%)' }}>
              <p className="absolute w-screen text-center font-mono text-[#8B949E] max-md:text-[3.2vw] md:text-base tracking-widest uppercase" style={{ textShadow: '0 0 10px rgba(255,255,255,0.1)' }}>
                {/* We don't make games but we game design */}
                {/* So have fun arriving there. */}
                Seneca • Rome, circa 54&nbsp;AD
              </p>
            </div>
          </div>
          {/* Seneca, Hercules Furens 437 (Megara): "Non est ad astra mollis
              e terris via." The play is dated to shortly before 54 AD.
              Lines break at the phrases: two lines from md up, three on
              wide phones, four below 430px ("There is no / easy way").
              The 13vw cap keeps "from the earth" on one line at 320px. */}
          <h2 className="manifesto-drama font-serif text-4xl md:text-6xl/[1.15] xl:text-7xl/[1.15] italic text-white leading-tight max-md:text-[length:min(2.75em,13vw)] max-md:leading-[1.1] max-sm:px-0 max-md:px-[0.25em] drop-shadow-[1px_2px_10px_rgba(0,0,0,0.8)] md:drop-shadow-[1px_2px_30px_rgba(0,0,0,0.4)]">
            {/* App Design is a Puzzle & Strategy Game. */}
            {/* It is what it could be. */}
            There is no easy&nbsp;way{' '}
            <br />
            from the earth{' '}
            <br className="md:hidden" />
            to the&nbsp;stars.
          </h2>
        </div>
      </section>
    </>
  );
}

// Contact buttons, in display order: icon-only round buttons drawn by
// ContactButtons below, once on the Contact stop and once in the footer. To
// add a network, add an entry here (and its mark to BRAND_PATHS if it is a
// brand).
//
// The email address is deliberately not shown as text: it lives only in the
// href. TODO(Eric): questions@magneticanomaly.llc must be CREATED in the
// hosting panel before it can receive mail, tracked in
// docs/email-strategy/MASTER_EMAIL_AUDIT.md
const CONTACT_LINKS = [
  { label: 'Email', href: 'mailto:questions@magneticanomaly.llc', icon: 'mail' },
  { label: 'LinkedIn', href: 'https://www.linkedin.com/company/magneticanomaly/', icon: 'linkedin' },
  { label: 'GitHub', href: 'https://github.com/MagneticAnomaly', icon: 'github' },
];

// Brand marks as filled 24x24 paths, drawn in currentColor. lucide's own
// brand icons are deprecated outlines, so these are the marks themselves.
const BRAND_PATHS = {
  linkedin:
    'M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452z',
  github:
    'M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12',
};

function ContactGlyph({ icon, className }) {
  if (icon === 'mail') return <Mail aria-hidden="true" className={className} />;
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" className={className}>
      <path d={BRAND_PATHS[icon]} />
    </svg>
  );
}

// 'lg' on the Contact stop, 'sm' in the footer.
const CONTACT_BUTTON_SIZE = {
  lg: { row: 'gap-4', button: 'w-14 h-14', glyph: 'w-5 h-5' },
  sm: { row: 'gap-2', button: 'w-10 h-10', glyph: 'w-4 h-4' },
};

// The row of contact buttons. Each is icon-only, so the link's name comes
// from aria-label (and title, for a hover tooltip). The surface is the
// portfolio's "Visit Website" pill (portfolio/Panel.jsx) closed into a
// circle: the same fill, border, shadow and hover, plus a keyboard focus ring.
function ContactButtons({ size = 'lg', className = '', ...rest }) {
  const s = CONTACT_BUTTON_SIZE[size];
  return (
    <ul className={`flex items-center ${s.row} ${className}`} {...rest}>
      {CONTACT_LINKS.map((link) => {
        const external = !link.href.startsWith('mailto:');
        return (
          <li key={link.label}>
            <a
              href={link.href}
              aria-label={link.label}
              title={link.label}
              {...(external ? { target: '_blank', rel: 'noreferrer' } : {})}
              className={`flex items-center justify-center ${s.button} rounded-full bg-white/[0.06] hover:bg-titan hover:text-void text-ice border border-white/15 hover:border-titan transition-colors duration-300 shadow-[0_12px_32px_rgba(0,0,0,0.45)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-titan focus-visible:ring-offset-2 focus-visible:ring-offset-void`}
            >
              <ContactGlyph icon={link.icon} className={s.glyph} />
            </a>
          </li>
        );
      })}
    </ul>
  );
}

function CommLink() {
  // PARKED (2026-09-21): Formspree contact form + FAQ hidden until the
  // questions@magneticanomaly.llc mailbox exists (recorded in
  // docs/email-strategy/MASTER_EMAIL_AUDIT.md §5.1 and Next Steps) and the
  // form flow is rebuilt around it. Restore by uncommenting this handler
  // and the two marked blocks in the JSX below.
  //
  // const [formState, setFormState] = useState('idle'); // idle | sending | sent | error
  //
  // const handleSubmit = async (e) => {
  //   e.preventDefault();
  //   setFormState('sending');
  //
  //   const formData = new FormData(e.target);
  //
  //   try {
  //     const res = await fetch('https://formspree.io/f/xpwdgvkn', {
  //       method: 'POST',
  //       body: formData,
  //       headers: { 'Accept': 'application/json' },
  //     });
  //     if (res.ok) {
  //       setFormState('sent');
  //       e.target.reset();
  //       setTimeout(() => setFormState('idle'), 5000);
  //     } else {
  //       setFormState('error');
  //       setTimeout(() => setFormState('idle'), 4000);
  //     }
  //   } catch {
  //     setFormState('error');
  //     setTimeout(() => setFormState('idle'), 4000);
  //   }
  // };

  return (
    <>
      <div id="gap-to-commlink" className="h-[150vh] pointer-events-none" />
      <section id="commlink" className="w-full py-12 sm:py-16 px-4 sm:pl-6 sm:pr-36 lg:px-36 xl:px-6 relative z-10">
        {/* No visible heading: the stop rail and the menu already name this
            stop. The h2 stays for the document outline and screen readers. */}
        <h2 className="sr-only">Contact</h2>
        {/* The section is pinned at the centre of the window (st-commlink),
            but the row does not sit there: st-contact-links in App's useGSAP
            holds it near the bottom edge, then plays it out in place. */}
        <ContactButtons id="contact-links" size="lg" className="mx-auto w-fit" />

        {/* PARKED (2026-09-21): FAQ + secure contact form. Uncomment the
            state/handler above to re-enable.
        <div className="max-w-7xl mx-auto glass-panel rounded-[3rem] p-8 md:p-16">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-16">

              [FAQ]
              <div>
                <div className="mb-12">
                  <h3 className="font-mono text-sm tracking-[0.2em] text-titan mb-4">// CONTACT US</h3>
                  <h2 className="font-sans font-bold text-3xl md:text-4xl uppercase tracking-wider">Support & Inquiries</h2>
                </div>

                <div className="space-y-6 font-mono text-sm">
                  <div className="border border-white/10 rounded-xl p-6 bg-white/5 hover:bg-white/10 transition-colors">
                    <p className="text-titan mb-2 flex items-center"><MessageSquare className="w-4 h-4 mr-2" />&gt; QUERY: How do I restore purchases?</p>
                    <p className="text-telemetry pl-6">Access the settings menu within any app and tap 'Restore Purchases'. Standard App Store authentication is required.</p>
                  </div>
                  <div className="border border-white/10 rounded-xl p-6 bg-white/5 hover:bg-white/10 transition-colors">
                    <p className="text-titan mb-2 flex items-center"><MessageSquare className="w-4 h-4 mr-2" />&gt; QUERY: Can I access the beta?</p>
                    <p className="text-telemetry pl-6">Beta access is currently restricted. Join our waitlist below.</p>
                  </div>
                  <div className="border border-white/10 rounded-xl p-6 bg-white/5 hover:bg-white/10 transition-colors">
                    <p className="text-titan mb-2 flex items-center"><MessageSquare className="w-4 h-4 mr-2" />&gt; QUERY: Who builds these tools?</p>
                    <p className="text-telemetry pl-6">Magnetic Anomaly LLC is based in Brooklyn, NY.</p>
                  </div>
                </div>
              </div>

              [Form]
              <div className="bg-[#030305] border border-white/5 rounded-[2rem] p-8 font-mono">
                <h4 className="text-ice mb-8 pb-4 border-b border-white/10">Secure Contact Form</h4>
                <form className="space-y-6" onSubmit={handleSubmit}>
                  <div>
                    <label className="block text-xs text-telemetry mb-2 tracking-widest uppercase">Email Address</label>
                    <input name="email" type="email" required className="w-full bg-void border border-white/10 rounded-xl p-4 text-ice focus:border-titan focus:outline-none focus:ring-1 focus:ring-titan transition-all" placeholder="Enter email..." />
                  </div>
                  <div>
                    <label className="block text-xs text-telemetry mb-2 tracking-widest uppercase">Subject</label>
                    <input name="subject" type="text" required className="w-full bg-void border border-white/10 rounded-xl p-4 text-ice focus:border-titan focus:outline-none focus:ring-1 focus:ring-titan transition-all" placeholder="How can we help?" />
                  </div>
                  <div>
                    <label className="block text-xs text-telemetry mb-2 tracking-widest uppercase">Message</label>
                    <textarea name="message" rows="4" required className="w-full bg-void border border-white/10 rounded-xl p-4 text-ice focus:border-titan focus:outline-none focus:ring-1 focus:ring-titan transition-all resize-none" placeholder="Type message..."></textarea>
                  </div>
                  <button
                    type="submit"
                    disabled={formState === 'sending'}
                    className={`w-full font-bold py-4 rounded-xl transition-all uppercase tracking-widest text-sm flex justify-center items-center group ${formState === 'sent'
                      ? 'bg-signal text-void'
                      : formState === 'error'
                        ? 'bg-red-500 text-white'
                        : 'bg-titan hover:bg-titan/80 text-void'
                      } ${formState === 'sending' ? 'opacity-70 cursor-wait' : ''}`}
                  >
                    {formState === 'idle' && <>Send Message <ArrowRight className="w-4 h-4 ml-2 group-hover:translate-x-1 transition-transform" /></>}
                    {formState === 'sending' && 'Encrypting...'}
                    {formState === 'sent' && 'Transmission Received.'}
                    {formState === 'error' && 'Transmission Failed. Retry.'}
                  </button>
                </form>
              </div>
            </div>
          </div>
          */}
      </section>
    </>
  );
}

function DirectoryFooter() {
  // Derived from the single source of truth (`panels`). Only status==='live'
  // panels appear in the directory. All 5 apps are live (Halbert, Applivation,
  // SourcePrep, HomeColab, DebateHaus — DinnerVision is parked in a comment in
  // panels-data.js), so the directory lists 5. If a panel is ever marked
  // 'placeholder', it is excluded here (no dead link).
  const apps = panels
    .filter((p) => p.status === 'live')
    .map((p) => ({ name: p.name, icon: p.icon, url: p.url, tagline: p.tagline }));

  // Where the `tiles` variant matches (tailwind.config.js) the apps are a
  // grid of near-square tiles filled DOWN each column in turn. Normally that
  // is two columns: 5 apps sit 3 + 2 with the sixth cell empty, and 6 sit
  // 3 + 3. `tiles` is every window from sm (640px) up, and an upright phone
  // at least 410px wide and 700px tall: the Max and Plus sizes. On a smaller
  // phone two columns of three do not fit above the footer (narrower, the
  // taglines run to four lines; lower, there is no height for three rows),
  // so there it is a single list of rows: icon, then name and tagline.
  //
  // Neither has a button: the whole tile or row is the link. A tile is the
  // app icon with the name and tagline under it. Three rows of tiles need a
  // window about 760px tall, so in a lower one (`short`) that is also at
  // least md wide, the same tiles sit in three columns instead: 5 apps as
  // 2 + 2 + 1. (Narrower than md, three columns do not fit; a low window
  // there scrolls, as the list did.)
  //
  // The icon is sized from the window's height and the row count, so the rows
  // fit between the top of the screen and the footer: 5.5rem when there is
  // room, down to 3rem. 14rem is the footer plus the section's padding and
  // some slack; 7.1875rem is everything else in one row: the tile's padding
  // and border, the name, a two-line tagline, and the gap to the next row.
  // (On a phone the taglines take three lines, and the shorter footer there
  // makes up the difference.)
  //
  // The height is dvh where the browser has it. On a phone vh is the height
  // with the browser's bars tucked away, about 85px more than is on screen
  // while they show, and tiles sized from it would run under the footer.
  // Up to 6 apps fit one screen in any window 560px tall or more. A seventh
  // adds a row, which fits only from about 780px tall (and not at all between
  // 560 and 700): raise the column counts before adding one.
  const gridRows = Math.ceil(apps.length / 2);
  const gridRowsShort = Math.ceil(apps.length / 3);
  const gridIcon = (height) => `clamp(3rem, calc((${height} - 14rem) / var(--dir-rows) - 7.1875rem), 5.5rem)`;

  return (
    // Single full-viewport final screen ("fake full-screen" container) holding
    // both the app directory and the bottom footer stripe so every app and the
    // footer fit together cleanly on the final screen across desktop, tablet,
    // and mobile without pushing the top apps off-screen.
    <section
      id="gap-to-footer"
      // The section is one visible screen tall. `supports-[…]:` is what makes
      // dvh win: written as two plain classes, Tailwind emitted min-h-screen
      // after min-h-[100dvh], so the section was 100vh. On a phone that is the
      // height with the browser's bars tucked away, about 40px more than is
      // on screen in Safari, and the footer's last line sat below the fold.
      className="relative z-10 w-full min-h-screen supports-[height:100dvh]:min-h-[100dvh] flex flex-col justify-between overflow-clip"
    >
      {/* pr-36 keeps the list clear of the stop rail on the right. The grid is
          wide enough to reach it at every desktop width, so the old xl:px-6
          (safe for a centered 768px list) is gone; from xl the padding is
          symmetric so the grid sits centered. */}
      <div className="flex-1 flex flex-col items-center justify-center w-full px-4 sm:pl-6 sm:pr-36 xl:px-36 pt-14 sm:pt-16 pb-4 sm:pb-5">
        {/* Tiles are up to 15rem wide: two columns and a gap, or three in a low window. */}
        <div id="system-index" className="max-w-3xl tiles:max-w-[30.75rem] md:short:max-w-[46.5rem] w-full relative z-20">
          <div
            style={{ '--dir-rows-tall': gridRows, '--dir-rows-short': gridRowsShort, '--dir-icon-vh': gridIcon('100vh'), '--dir-icon-dvh': gridIcon('100dvh') }}
            className="grid grid-cols-1 gap-2 [--dir-rows:var(--dir-rows-tall)] md:short:[--dir-rows:var(--dir-rows-short)] [--dir-icon:var(--dir-icon-vh)] supports-[height:100dvh]:[--dir-icon:var(--dir-icon-dvh)] tiles:grid-flow-col tiles:grid-cols-2 md:short:grid-cols-3 tiles:grid-rows-[repeat(var(--dir-rows),minmax(0,1fr))] tiles:gap-3"
          >
            {apps.map((app) => (
              <a
                key={app.name}
                href={app.url}
                target="_blank"
                rel="noreferrer"
                className="flex items-center gap-3 px-3 py-2.5 tiles:flex-col tiles:items-start tiles:p-4 rounded-2xl border border-white/5 bg-[#030305]/80 backdrop-blur-[7px] transition-colors duration-300 hover:border-white/15 hover:bg-[#030305]/90"
              >
                <div className="w-10 h-10 tiles:w-[var(--dir-icon)] tiles:h-[var(--dir-icon)] aspect-square rounded-xl tiles:rounded-[22%] overflow-hidden bg-void border border-white/10 shrink-0">
                  <img src={app.icon} alt={app.name} className="block w-full h-full object-cover" />
                </div>
                <div className="min-w-0">
                  <h4 className="text-ice font-bold text-sm tiles:text-base font-sans tracking-wide leading-tight mb-0.5 tiles:mb-1">
                    {app.name}
                  </h4>
                  <p className="text-telemetry/85 font-mono text-[11px] tiles:text-xs leading-snug">
                    {app.tagline}
                  </p>
                </div>
              </a>
            ))}
          </div>
        </div>
      </div>

      {/* Bottom footer stripe — flush left at px-6 so all footer typography
          aligns directly with the fixed top-left MAGNETIC ANOMALY wordmark */}
      <footer className="relative z-20 w-full shrink-0 border-t border-white/5 bg-[#030305]/80 backdrop-blur-[7px] px-6 pt-4 pb-[max(1rem,env(safe-area-inset-bottom))] sm:py-5 text-left">
        <div className="flex flex-col items-start">
          <h2 className="font-sans font-bold text-sm sm:text-lg text-ice tracking-widest leading-tight">
            MAGNETIC ANOMALY
          </h2>
          <p className="font-sans text-xs sm:text-sm text-telemetry mt-1 leading-snug">
            Made in Brooklyn, NY, Earth
          </p>
          <p className="font-mono text-[11px] text-telemetry/55 mt-2 sm:mt-2.5 leading-snug">
            &copy; {new Date().getFullYear()} Magnetic Anomaly LLC. All rights reserved.
          </p>
        </div>
        {/* The Contact stop's three buttons again, in the footer's bottom
            right corner. They start hidden and play in after the footer has
            risen (syncFooterLinks in App's useGSAP). On a phone the copyright
            line needs the whole bottom row, so they sit beside the wordmark
            at the top right instead. */}
        <ContactButtons id="footer-links" size="sm" className="absolute right-6 top-4 sm:top-auto sm:bottom-5" />
      </footer>
    </section>
  );
}

// Lives inside Canvas + Suspense. Fires onReady on the first useFrame tick —
// guaranteeing textures have loaded (Suspense resolved), the WebGL pipeline
// is alive, and shaders compiled. One extra rAF gives the post-process Bloom
// pass time to render its first pass before we fade the veil.
function FirstFrameSignal({ onReady }) {
  const firedRef = useRef(false);
  useFrame(() => {
    if (firedRef.current) return;
    firedRef.current = true;
    requestAnimationFrame(() => requestAnimationFrame(() => onReady()));
  });
  return null;
}

// Pure presentational component — opacity driven by `ready` prop. No useProgress.
// Has its own safety timeout so a missing onReady can't strand the user.
function LoadingVeil({ ready }) {
  const [safetyHide, setSafetyHide] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => setSafetyHide(true), 5000);
    return () => clearTimeout(t);
  }, []);

  const hidden = ready || safetyHide;

  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none fixed inset-0 z-[9998] bg-void transition-opacity duration-700 ease-out ${hidden ? 'opacity-0' : 'opacity-100'}`}
    />
  );
}

// Memoized so App re-renders (when sceneReady flips) don't propagate into the
// Canvas tree. SaturnParticles passes array literals like rmaxRange={[20,45]}
// on every render, which invalidates MagneticParticles' useMemo deps and
// rebuilds the entire BufferGeometry — that was freezing the particle
// animation. onReady is stable (useCallback), so memo holds.
const SceneContents = memo(function SceneContents({ onReady }) {
  return (
    <>
      {/* ?nogl=bloom renders the scene without the post-processing chain —
          the flicker's persistence without bloom separates a scene-side
          cause from a bloom-threshold interaction. */}
      {!NOGL.has('bloom') && !PERF.has('nobloom') ? (
        <EffectComposer disableNormalPass {...(PERF.has('msaa') ? { multisampling: 0 } : {})}>
          <Bloom
            luminanceThreshold={0.2}
            mipmapBlur={true}
            intensity={2.0}
          />
        </EffectComposer>
      ) : null}
      <Suspense fallback={null}>
        <SaturnScene />
        <FirstFrameSignal onReady={onReady} />
      </Suspense>
      <CameraRig />
    </>
  );
});

// Dev-only scroll forensics HUD: visit with ?debug=1 (dev server only).
// Overlays scrollY vs the VISUAL position of an unpinned element
// (#gap-to-footer): with one healthy scroll controller those two move 1:1
// (sync ≈ 1.0). If a second scroller/compositor writes position without
// moving scrollY (or the reverse), sync drifts away from 1 — i.e. the
// "two competing scrolls" suspicion becomes a number instead of a vibe.
function ScrollDebugHUD() {
  const ref = useRef();
  useEffect(() => {
    if (!(import.meta.env.DEV && new URLSearchParams(location.search).get('debug') === '1')) return;
    let ObserverMod = null;
    import('gsap/Observer').then((m) => { ObserverMod = m.Observer; });
    let lastY = currentScrollY();
    let lastSentTop = null;
    let scrollEvents = 0;
    const onScroll = () => { scrollEvents++; };
    window.addEventListener('scroll', onScroll, { passive: true });
    const iv = setInterval(() => {
      const el = ref.current;
      if (!el) return;
      const y = currentScrollY();
      const sent = document.getElementById('gap-to-footer');
      const sentTop = sent ? Math.round(sent.getBoundingClientRect().top) : null;
      const dScroll = y - lastY;
      let sync = '—';
      if (sentTop !== null && lastSentTop !== null) {
        const dVisual = lastSentTop - sentTop; // content moves up as scroll goes down
        if (Math.abs(dScroll) > 1 || Math.abs(dVisual) > 1) {
          sync = dScroll !== 0 ? (dVisual / dScroll).toFixed(2) : '0≠0!';
        }
      }
      lastY = y; lastSentTop = sentTop;
      let normalizers = '?', velocity = '';
      if (ObserverMod) {
        const all = (ObserverMod.getAll ? ObserverMod.getAll() : []).filter(o => o.vars && o.vars.isNormalizer);
        normalizers = String(all.length);
        const nrm = ObserverMod.getById && ObserverMod.getById('normalizer');
        if (nrm) velocity = ` v:${Math.round(nrm.velocityY || 0)}`;
      }
      el.textContent = `y:${Math.round(y)} vis:${sentTop ?? '—'} sync:${sync} evt/s:${scrollEvents * 10} norm:[${normalizers}]${velocity}`;
      scrollEvents = 0;
    }, 120);
    return () => { clearInterval(iv); window.removeEventListener('scroll', onScroll); };
  }, []);
  return (
    <div
      ref={ref}
      className="fixed bottom-2 left-2 z-[9999] pointer-events-none font-mono text-[11px] text-signal bg-black/70 px-2 py-1 rounded"
      style={{ display: import.meta.env.DEV && typeof location !== 'undefined' && new URLSearchParams(location.search).get('debug') === '1' ? 'block' : 'none' }}
    />
  );
}

function PerfFPSHud() {
  const ref = useRef();
  const active = import.meta.env.DEV && PERF.size > 0;
  useEffect(() => {
    if (!active) return;
    let raf = 0;
    let frames = 0;
    let lastSample = performance.now();
    let prevFrame = lastSample;
    let maxDt = 0;
    const flags = Array.from(PERF).join(',');
    const tick = (now) => {
      raf = requestAnimationFrame(tick);
      const dt = now - prevFrame;
      prevFrame = now;
      if (dt > maxDt) maxDt = dt;
      frames++;
      const elapsed = now - lastSample;
      if (elapsed >= 250) {
        const fps = Math.round((frames * 1000) / elapsed);
        if (ref.current) {
          ref.current.textContent = `${fps} fps (worst ${Math.round(maxDt)}ms) | perf=${flags}`;
        }
        frames = 0;
        maxDt = 0;
        lastSample = now;
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [active]);
  if (!active) return null;
  return (
    <div
      ref={ref}
      className="fixed bottom-2 left-2 z-[9999] pointer-events-none font-mono text-[11px] text-signal bg-black/80 border border-white/15 px-2.5 py-1 rounded"
    >
      … fps | perf={Array.from(PERF).join(',')}
    </div>
  );
}

export default function App() {
  const appContainer = useRef();
  const [sceneReady, setSceneReady] = useState(() => import.meta.env.DEV && PERF.has('nocanvas'));
  const handleReady = useCallback(() => setSceneReady(true), []);

  // --- ScrollHUD stop navigation state ---
  const [activeStop, setActiveStop] = useState(0);
  // null = no panel selected (outside portfolio OR in-flight to it, when the
  // Portfolio main dot itself carries the orange fill for the transition)
  const [activePanel, setActivePanel] = useState(null);
  // While a point-to-point flight runs, every ScrollTrigger camera callback is
  // locked out so the instant scroll snap can't corrupt the flight.
  const isNavigatingRef = useRef(false);
  // Set by the main useGSAP: plays or hides the footer's contact buttons to
  // match the footer reveal. Called here when a nav flight lands on Directory.
  const footerLinksSyncRef = useRef(null);

  // After an invisible instant snap, force the target pin's scrubbed
  // timeline to its exact progress — otherwise the scrub:1 smoothing tween
  // keeps easing toward it for ~1s and the landed project sits mid-fade.
  // Deferred one tick so the scroll event has spawned the scrub tween, then
  // COMPLETED (not killed — a killed scrubber never regenerates and the
  // carousel stops tracking wheel input entirely).
  const syncScrubToProgress = useCallback((triggerId, progress) => {
    gsap.delayedCall(0.06, () => {
      const st = ScrollTrigger.getById(triggerId);
      if (!st || !st.animation) return;
      const scrubber = st.getTween && st.getTween();
      if (scrubber) scrubber.totalProgress(1); // finishes AT the raw scroll target
      st.animation.progress(progress); // exact playhead, belt + suspenders
    });
  }, []);

  // Core flight primitive: fade the DOM, snap the scrollbar instantly once
  // fully hidden (scrub timelines then RENDER the destination state without
  // ever playing it), fly the camera in a straight 3D line, release the lock
  // on arrival. Shared by stop-level and panel-level navigation.
  const flyCameraAndSnap = useCallback(({ scrollY, pos, lookAt, duration = 1.3, settlePad = 0, sync = null, onArrive }) => {
    isNavigatingRef.current = true;
    if (import.meta.env.DEV) window.__isNavFlag = true;
    gsap.to('#content-layer', {
      autoAlpha: 0,
      duration: 0.22,
      ease: 'power2.in',
      onComplete: () => {
        // Snap while fully invisible — a timer would race the fade and flash
        if (scrollY !== null) scrollJumpNow(scrollY);
        if (sync) syncScrubToProgress(sync.id, sync.progress);
      },
    });
    gsap.killTweensOf(globalCamera.pos);
    gsap.killTweensOf(globalCamera.lookAt);
    gsap.to(globalCamera.pos, { x: pos.x, y: pos.y, z: pos.z, duration, ease: 'power2.inOut' });
    gsap.to(globalCamera.lookAt, {
      x: lookAt.x, y: lookAt.y, z: lookAt.z, duration, ease: 'power2.inOut',
      onComplete: () => {
        // Re-snap guarantees scroll/camera consistency even if the user
        // wheel-scrolled mid-flight.
        if (scrollY !== null) scrollJumpNow(scrollY);
        const release = () => {
          isNavigatingRef.current = false;
          if (import.meta.env.DEV) window.__isNavFlag = false;
          if (onArrive) onArrive();
          gsap.to('#content-layer', { autoAlpha: 1, duration: 0.35, ease: 'power2.out' });
        };
        // Panel hops land inside the payloads pin, whose scrub:1 smoothing
        // keeps the carousel DOM and orbit angle settling for ~1s after the
        // snap. Hold the release until the settle completes so the unlocked
        // onUpdate can't drag the camera back to a mid-settle pose and no
        // carousel motion is visible during fade-in.
        if (settlePad > 0) gsap.delayedCall(settlePad, release); else release();
      },
    });
  }, []);

  // Stop-level point-to-point navigation: fade the DOM, snap the scrollbar
  // instantly to the target's scroll position, and fly the camera directly
  // there. The user never traverses intermediate scroll-scrubbed content.
  const pointToPointNavigate = useCallback((stopIndex) => {
    const stop = STOPS[stopIndex];
    if (!stop || isNavigatingRef.current || stopIndex === activeStop) return;

    // Snap target: normally the pinned trigger's measured start. Stops with
    // snapToTop instead anchor the named element's top (offset by snapOffset,
    // default 80px) clamped to the scrollable range — used by Directory, whose
    // unpinned full-screen section lands cleanly at the bottom of the page.
    let targetScrollY = null;
    if (stop.snapToTop) {
      const el = document.getElementById(stop.snapToTop);
      if (el) {
        const offset = stop.snapOffset ?? 80;
        const desired = el.getBoundingClientRect().top + currentScrollY() - offset;
        const maxScroll = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
        targetScrollY = Math.min(Math.max(desired, 0), maxScroll);
      }
    }
    if (targetScrollY === null) {
      const targetTrigger = ScrollTrigger.getById('st-' + stop.triggerId);
      if (targetTrigger) {
        // Stops with landingProgress (Origin, Interlude) land mid-pin so the
        // section's top bar has finished revealing on arrival — the bar's
        // clip-path open completes at 0.4 of the pin. Their STOPS poses are
        // the scrub poses at that progress, so landing == scroll-resume still
        // holds. Other stops snap to the pin start as before.
        const landing = stop.landingProgress ?? 0;
        targetScrollY =
          targetTrigger.start + landing * (targetTrigger.end - targetTrigger.start);
      }
    }

    // HUD switches at CLICK time, not on arrival: the orange dot moves
    // instantly and the stop labels crossfade while the camera flies.
    // Heading to Portfolio: activePanel stays null in flight, so the main
    // Portfolio dot is filled for the transition, then hands the fill to
    // panel 1 on arrival. Heading anywhere else: clear the panel selection.
    setActiveStop(stopIndex);
    if (stopIndex !== 1) setActivePanel(null);

    flyCameraAndSnap({
      scrollY: targetScrollY,
      pos: stop.pos,
      lookAt: stop.lookAt,
      // Landing in the payloads pin: hard-sync the carousel timeline to its
      // first-panel resting state so no hand-over tail survives the fade-in.
      // Landing on Directory: hard-sync the footer reveal to its settled state.
      sync:
        stopIndex === 1
          ? { id: 'st-payloads', progress: 0 }
          : stopIndex === 4
            ? { id: 'st-footer-reveal', progress: 1 }
            : null,
      onArrive: () => {
        if (stopIndex === 1) setActivePanel(0);
        // The footer's buttons hold back during the flight; play them in
        // once the content has faded back up.
        if (stopIndex === 4) gsap.delayedCall(0.3, () => footerLinksSyncRef.current && footerLinksSyncRef.current());
      },
    });
  }, [activeStop, flyCameraAndSnap]);

  // Panel-level point-to-point navigation inside the portfolio carousel:
  // same fade/snap/fly choreography against the payloads pin instead of a
  // smooth scroll, so intermediate panels never visibly play through.
  // Each panel owns 4 timeline units of the N*4-unit carousel; +0.25 lands
  // in the resting dwell BEFORE the inner mockup pan (starts at +0.5) and
  // clear of the incoming hand-over (completes at the block boundary).
  const navigateToPanel = useCallback((panelIndex) => {
    if (isNavigatingRef.current) return;
    if (activeStop === 1 && panelIndex === activePanel) return;
    const trigger = ScrollTrigger.getById('st-payloads');
    if (!trigger) return;
    const panelProgress = (panelIndex * 4 + 0.25) / (panels.length * 4);
    const scrollY = trigger.start + panelProgress * (trigger.end - trigger.start);
    const pose = ceresPoseAtProgress(panelProgress);
    setActivePanel(panelIndex); // HUD answers the click instantly
    flyCameraAndSnap({
      scrollY,
      pos: pose.pos,
      lookAt: pose.lookAt,
      duration: 0.85, // shorter hop — chord flight across part of the Ceres arc
      sync: { id: 'st-payloads', progress: panelProgress }, // land on an exact, settled project — no smoothing tail
    });
  }, [activeStop, activePanel, flyCameraAndSnap]);

  // Safety: unblock Hero entrance even if FirstFrameSignal never fires
  // (e.g. WebGL unavailable). Veil has its own independent timeout.
  useEffect(() => {
    if (sceneReady) return;
    const t = setTimeout(() => setSceneReady(true), 5000);
    return () => clearTimeout(t);
  }, [sceneReady]);

  useGSAP(() => {
    // ScrollSmoother owns the scroller from here on. Created first so all
    // ScrollTriggers below measure against its virtual scroller.
    //   smooth: 0        — desktop wheel stays native-speed (unchanged feel)
    //   smoothTouch: 0.1 — touch gets real inertia inside Smoother's engine
    //   normalizeScroll  — iOS freeze protection (dev ?ns=off for A/B)
    const smoother = ScrollSmoother.create({
      wrapper: '#smooth-wrapper',
      content: '#smooth-content',
      smooth: 0,
      smoothTouch: 0.1,
      normalizeScroll: NSMODE !== 'off',
      effects: false,
    });

    // CONSTANTS FOR ORBITS (Hardcoded to match 3D Mesh positions)
    const saturnLookAt = new THREE.Vector3(-15, 0, -45);
    const saturnHighRadius = 120;
    const saturnHighY = 35;

    const enceladusLookAt = new THREE.Vector3(-40, -5, 405);
    const enceladusRadius = 15;

    const ceresLookAt = new THREE.Vector3(150, 20, -100);
    const ceresRadius = 50;

    const makemakeLookAt = new THREE.Vector3(-150, -30, 50);
    const makemakeRadius = 60;

    const HERO_START_ANGLE = Math.PI * 0.45;
    const HERO_END_ANGLE = Math.PI * 0.6;

    // True while the scroll position is inside a pinned stop's own range.
    // `self.isActive` alone is not that: anticipatePin switches a pin on
    // before the page reaches it, by as far as the scroll would travel in
    // 45ms at its measured speed. In ordinary scrolling that is a short
    // distance. When the page moves a long way between two frames (seen
    // with window.scrollTo; a scrollbar jump reaches the same code) the
    // measured speed is enormous, and pins thousands of pixels ahead switch
    // on for a moment. Each one used to mark itself as the current stop and
    // aim the camera at its own planet, and the last one won: a jump from
    // the top into the Saturn stop left the nav on "Contact" and the camera
    // at the Contact planet, because the Saturn pin was already on and
    // never toggled again to correct it. Every pinned stop below marks the
    // nav and moves the camera only through this check, from onUpdate:
    // a pin that was switched on early gets no second toggle on arrival.
    const inPin = (self) => {
      if (!self.isActive || isNavigatingRef.current) return false;
      const y = self.scroll();
      return y >= self.start && y <= self.end;
    };

    // --- 1. HERO (ORBIT ENCELADUS) ---
    const enceladusOrbit = { angle: HERO_START_ANGLE };

    const heroTl = gsap.timeline();
    heroTl.to(enceladusOrbit, { angle: HERO_END_ANGLE, ease: "none", duration: 1 }, 0);
    // 0: Start Hidden Left
    // 0.2 -> 0.4: Reveal Across Full Width
    heroTl.to(".subtitle-mask-hero", { clipPath: "polygon(0% 0%, 100% 0%, 100% 100%, 0% 100%)", ease: "power2.inOut", duration: 0.2 }, 0.2);
    // 0.8 -> 1.0: Hide Right
    heroTl.to(".subtitle-mask-hero", { clipPath: "polygon(100% 0%, 100% 0%, 100% 100%, 100% 100%)", ease: "power2.inOut", duration: 0.2 }, 0.8);

    ScrollTrigger.create({
      id: "st-hero",
      trigger: "#hero",
      start: "top top",
      end: "+=1500",
      pin: true,
      ...(PIN_TYPE ? { pinType: PIN_TYPE } : {}),
      anticipatePin: 1,
      animation: heroTl,
      scrub: true,
      onUpdate: (self) => {
        if (!inPin(self)) return;
        setActiveStop(0); // no re-render while the value is unchanged
        globalCamera.pos.x = enceladusLookAt.x + Math.cos(enceladusOrbit.angle) * enceladusRadius;
        globalCamera.pos.z = enceladusLookAt.z + Math.sin(enceladusOrbit.angle) * enceladusRadius;
        globalCamera.pos.y = enceladusLookAt.y;
        globalCamera.lookAt.copy(enceladusLookAt);
      }
    });

    // --- 2. TRAVEL (ENCELADUS TO CERES) ---
    const travel1Pos = {
      x: enceladusLookAt.x + Math.cos(HERO_END_ANGLE) * enceladusRadius,
      y: enceladusLookAt.y,
      z: enceladusLookAt.z + Math.sin(HERO_END_ANGLE) * enceladusRadius
    };
    const travel1LookAt = { x: enceladusLookAt.x, y: enceladusLookAt.y, z: enceladusLookAt.z };
    ScrollTrigger.create({
      id: "st-travel-1",
      trigger: "#gap-to-payloads", start: "top bottom", endTrigger: "#payloads", end: "top 20%", scrub: 1,
      animation: gsap.timeline()
        .to(travel1Pos, { x: ceresLookAt.x - ceresRadius, y: ceresLookAt.y, z: ceresLookAt.z, ease: "expo.inOut" }, 0)
        .to(travel1LookAt, { x: ceresLookAt.x, y: ceresLookAt.y, z: ceresLookAt.z, ease: "expo.inOut" }, 0),
      onUpdate: (self) => {
        if (!self.isActive || isNavigatingRef.current) return;
        globalCamera.pos.copy(travel1Pos);
        globalCamera.lookAt.copy(travel1LookAt);
      }
    });

    // --- 3. PAYLOADS (ORBIT CERES) & PROJECT HAND-OVERS & INNER SCROLL ---
    // The camera no longer reads a smoothed orbit object — with scrub:1 the
    // onUpdate body fires on raw scroll events while the smoothed timeline
    // value still lags ~1s behind, so a single discrete scroll left the
    // camera a full smoothing window stale. The camera pose is pure
    // progress math via ceresPoseAtProgress (shared with panel jumps), and
    // CameraRig's 0.03 lerp provides the damping.

    const payloadTl = gsap.timeline();
    // Data-driven timeline: scales linearly with panel count N.
    // 4 virtual units/project, 750 px/unit, so each project owns 3000 px:
    //   0.0 - 0.5   rest (panel hops land at +0.25)
    //   0.5 - 2.0   the device shows its second screen
    //   2.0 - 3.0   rest on the second screen
    //   3.0 - 4.0   hand-over to the next project
    // The 180-degree camera arc (PI -> 0) is spread over N*4 units, so
    // angular speed changes with N but per-project scroll distance does not.
    // `panels` (./portfolio/panels-data) is the single source of truth for
    // both the carousel and the footer SystemIndex.
    // GUARDRAIL: `panels` is a module-level const. If it ever becomes dynamic
    // (state/fetch), ScrollTrigger.refresh() must run after the post-update
    // commit -- pin start/end are measured from the DOM at creation time.
    const N_PANELS = panels.length;
    const totalUnits = N_PANELS * 4;
    // Camera arc (PI -> 0 over the pin) is computed from self.progress in
    // onUpdate below via ceresPoseAtProgress — no timeline tween needed.

    // LOAD-BEARING: anchor the timeline's duration to N*4 virtual units.
    // Content tweens only reach unit (N-1)*4 + 2 = 18 for N=5; without this
    // ghost the timeline measures 18 units long and ScrollTrigger's scrub
    // maps the 15000px pin over a 20-unit grid AS IF it were 18 — every
    // panel nav snap and progress computation lands 10% early, mid-fade.
    payloadTl.set({}, {}, totalUnits);

    // Every project sits on the same spot (see Payloads.jsx) and they trade
    // places by fading, with a short sideways drift for direction. Nothing
    // is ever parked off-screen, so nothing can cross the ScrollHUD rail.
    //
    // The hand-over is staggered by column: the outgoing copy leaves line by
    // line, the incoming copy arrives in its place, and the device follows a
    // beat behind. Copy and device never share a column, so the two halves
    // can overlap in time without two projects being readable at once.
    //
    // Out-tweens are fromTo with immediateRender:false so their start state
    // is pinned rather than read from the DOM — a panel hop sets the
    // playhead to an arbitrary time and every tween must resolve the same
    // way it would have by scrubbing there. In-tweens keep the default
    // immediateRender, which is what hides projects 2..N before first paint.
    // autoAlpha (not opacity) so a hidden project's links leave hit-testing.
    const drift = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 1;
    const TEXT_DRIFT = 28 * drift;
    const DEVICE_DRIFT = 44 * drift;

    panels.forEach((p, i) => {
      const t0 = i * 4;
      const N = i + 1;

      // The device's second screen.
      if (mockupReveal[p.mockup.type] === 'swap') {
        // Two different devices trade places: a vertical drift here, so it
        // reads as "more of this project", not as the next project arriving.
        payloadTl.fromTo(`.mockup-state-a-${N}`,
          { autoAlpha: 1, yPercent: 0, scale: 1 },
          { autoAlpha: 0, yPercent: -5 * drift, scale: 0.97, ease: "power2.in", duration: 0.65, immediateRender: false },
          t0 + 0.5);
        payloadTl.fromTo(`.mockup-state-b-${N}`,
          { autoAlpha: 0, yPercent: 5 * drift, scale: 0.97 },
          { autoAlpha: 1, yPercent: 0, scale: 1, ease: "power2.out", duration: 0.8 },
          t0 + 1.2);
      } else {
        // One device, panning to its second screen inside the frame.
        const axis = mockupReveal[p.mockup.type] === 'pan-x' ? 'xPercent' : 'yPercent';
        payloadTl.to(`.mockup-inner-${N}`, { [axis]: -50, ease: "power2.inOut", duration: 1.5 }, t0 + 0.5);
      }

      if (i < N_PANELS - 1) {
        const next = N + 1;
        payloadTl.fromTo(`.panel-text-${N} .panel-stagger`,
          { autoAlpha: 1, x: 0 },
          { autoAlpha: 0, x: -TEXT_DRIFT, ease: "power2.in", duration: 0.3, stagger: 0.04, immediateRender: false },
          t0 + 3.0);
        payloadTl.fromTo(`.panel-device-${N}`,
          { autoAlpha: 1, x: 0 },
          { autoAlpha: 0, x: -DEVICE_DRIFT, ease: "power2.in", duration: 0.4, immediateRender: false },
          t0 + 3.12);
        payloadTl.fromTo(`.panel-text-${next} .panel-stagger`,
          { autoAlpha: 0, x: TEXT_DRIFT },
          { autoAlpha: 1, x: 0, ease: "power2.out", duration: 0.34, stagger: 0.04 },
          t0 + 3.5);
        payloadTl.fromTo(`.panel-device-${next}`,
          { autoAlpha: 0, x: DEVICE_DRIFT },
          { autoAlpha: 1, x: 0, ease: "power2.out", duration: 0.42 },
          t0 + 3.58);
      }
    });

    ScrollTrigger.create({
      id: "st-payloads",
      trigger: "#payloads",
      start: "top top",
      end: "+=" + (totalUnits * 750), // N panels * 4 units * 750 px
      pin: true,
      ...(PIN_TYPE ? { pinType: PIN_TYPE } : {}),
      anticipatePin: 1,
      animation: payloadTl,
      scrub: 1,
      onUpdate: (self) => {
        if (!inPin(self)) return;
        setActiveStop(1);
        // Camera follows RAW progress (scrub:1 smoothing would otherwise lag
        // the pose ~1s behind a discrete scroll). Identical math to the
        // ceresPoseAtProgress used by panel-level nav jumps.
        const pose = ceresPoseAtProgress(self.progress);
        globalCamera.pos.copy(pose.pos);
        globalCamera.lookAt.copy(pose.lookAt);
        // Track the active portfolio panel for the ScrollHUD sub-dots. The
        // dot moves at the midpoint of a hand-over (unit 3.5 of a project's
        // 4) — the moment the incoming copy starts to appear — rather than
        // after the new project has fully arrived. The functional form
        // dedupes: state only changes at that point, not every scroll frame.
        const panelIdx = Math.min(Math.floor((self.progress * totalUnits + 0.5) / 4), N_PANELS - 1);
        setActivePanel((prev) => (prev === panelIdx ? prev : panelIdx));
      }
    });

    // --- 4. TRAVEL (CERES TO SATURN HIGH VIEW) ---
    const travel2Pos = { x: ceresLookAt.x, y: ceresLookAt.y, z: ceresLookAt.z + ceresRadius };
    const travel2LookAt = { x: ceresLookAt.x, y: ceresLookAt.y, z: ceresLookAt.z };
    ScrollTrigger.create({
      id: "st-travel-2",
      trigger: "#gap-to-manifesto", start: "top bottom", endTrigger: "#manifesto", end: "center center", scrub: 1,
      animation: gsap.timeline()
        .to(travel2Pos, { x: saturnLookAt.x, y: saturnHighY, z: saturnLookAt.z + saturnHighRadius, ease: "expo.inOut" }, 0)
        .to(travel2LookAt, { x: saturnLookAt.x, y: saturnLookAt.y, z: saturnLookAt.z, ease: "expo.inOut" }, 0),
      onUpdate: (self) => {
        if (!self.isActive || isNavigatingRef.current) return;
        globalCamera.pos.copy(travel2Pos);
        globalCamera.lookAt.copy(travel2LookAt);
      }
    });

    // --- 5. MANIFESTO (ORBIT SATURN HIGH VIEW) ---
    const saturnHighOrbit = { angle: Math.PI / 2 }; // Start Front

    const manifestoTl = gsap.timeline();
    manifestoTl.to(saturnHighOrbit, { angle: 0, ease: "none", duration: 1 }, 0);
    // 0: Start Hidden Left
    // 0.2 -> 0.4: Reveal Across Full Width
    manifestoTl.to(".subtitle-mask-manifesto", { clipPath: "polygon(0% 0%, 100% 0%, 100% 100%, 0% 100%)", ease: "power2.inOut", duration: 0.2 }, 0.2);
    // 0.8 -> 1.0: Hide Right
    manifestoTl.to(".subtitle-mask-manifesto", { clipPath: "polygon(100% 0%, 100% 0%, 100% 100%, 100% 100%)", ease: "power2.inOut", duration: 0.2 }, 0.8);

    ScrollTrigger.create({
      id: "st-manifesto",
      trigger: "#manifesto",
      start: "center center",
      end: "+=1500",
      pin: true,
      ...(PIN_TYPE ? { pinType: PIN_TYPE } : {}),
      anticipatePin: 1,
      animation: manifestoTl,
      scrub: true,
      onUpdate: (self) => {
        if (!inPin(self)) return;
        setActiveStop(2);
        globalCamera.pos.x = saturnLookAt.x + Math.cos(saturnHighOrbit.angle) * saturnHighRadius;
        globalCamera.pos.z = saturnLookAt.z + Math.sin(saturnHighOrbit.angle) * saturnHighRadius;
        globalCamera.pos.y = saturnHighY;
        globalCamera.lookAt.copy(saturnLookAt);
      }
    });

    // --- 6. TRAVEL (SATURN HIGH VIEW TO MAKEMAKE) ---
    const travel3Pos = { x: saturnLookAt.x + saturnHighRadius, y: saturnHighY, z: saturnLookAt.z };
    const travel3LookAt = { x: saturnLookAt.x, y: saturnLookAt.y, z: saturnLookAt.z };
    ScrollTrigger.create({
      id: "st-travel-3",
      trigger: "#gap-to-commlink", start: "top bottom", endTrigger: "#commlink", end: "center center", scrub: 1,
      animation: gsap.timeline()
        .to(travel3Pos, { x: makemakeLookAt.x + makemakeRadius, y: makemakeLookAt.y, z: makemakeLookAt.z, ease: "expo.inOut" }, 0)
        .to(travel3LookAt, { x: makemakeLookAt.x, y: makemakeLookAt.y, z: makemakeLookAt.z, ease: "expo.inOut" }, 0),
      onUpdate: (self) => {
        if (!self.isActive || isNavigatingRef.current) return;
        globalCamera.pos.copy(travel3Pos);
        globalCamera.lookAt.copy(travel3LookAt);
      }
    });

    // --- 7. COMMLINK (ORBIT MAKEMAKE) ---
    const makemakeOrbit = { angle: 0 }; // Start aligned to the right
    ScrollTrigger.create({
      id: "st-commlink",
      trigger: "#commlink",
      start: "center center",
      end: "+=1500",
      pin: true,
      ...(PIN_TYPE ? { pinType: PIN_TYPE } : {}),
      anticipatePin: 1,
      animation: gsap.to(makemakeOrbit, { angle: -Math.PI / 2, ease: "none" }),
      scrub: true,
      onUpdate: (self) => {
        if (!inPin(self)) return;
        setActiveStop(3);
        globalCamera.pos.x = makemakeLookAt.x + Math.cos(makemakeOrbit.angle) * makemakeRadius;
        globalCamera.pos.z = makemakeLookAt.z + Math.sin(makemakeOrbit.angle) * makemakeRadius;
        globalCamera.pos.y = makemakeLookAt.y;
        globalCamera.lookAt.copy(makemakeLookAt);
      }
    });

    // --- 7b. CONTACT BUTTONS (their own stop inside the Contact pin) ---
    // The pin above is the Contact stop's timeline and is left alone: 1500px
    // with #commlink held at the centre of the window. The buttons do not
    // sit at the centre and are not there for all of it. They ride in with
    // the page, stop near the bottom edge once they are fully in view, and
    // stay put. Shortly before the Directory comes in under them they play
    // out where they stand, left to right, and they play back in if the
    // page is scrolled back up. (Held to the end of the pin, they scrolled
    // off with the app tiles right under them.)
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const contactLinksY = gsap.quickSetter("#contact-links", "y", "px");
    const contactLinksOut = gsap.timeline({ paused: true }).to("#contact-links li", {
      autoAlpha: 0,
      x: reduceMotion ? 0 : 16,
      duration: 0.3,
      ease: "power2.in",
      stagger: 0.07
    });
    let contactLinks = null; // measured on refresh
    let contactLinksGone = false;
    const measureContactLinks = () => {
      const pin = ScrollTrigger.getById("st-commlink");
      const section = document.getElementById("commlink");
      const row = document.getElementById("contact-links");
      const directory = document.getElementById("gap-to-footer");
      const firstTile = document.querySelector("#system-index a");
      if (!pin || !section || !row || !directory || !firstTile) { contactLinks = null; return; }
      const vh = window.innerHeight;
      const rowH = row.offsetHeight;
      const sectionH = section.offsetHeight;
      // The row's own place in the section, as a distance from its centre.
      const rowInSection = row.offsetTop + rowH / 2 - sectionH / 2;
      // Resting place: the row's bottom edge this far above the window's.
      const restGap = Math.min(88, Math.max(40, Math.round(vh * 0.09)));
      // How far below its own place that is while the section is pinned.
      const drop = vh - restGap - rowH / 2 - (vh / 2 + rowInSection);
      // The Directory's top edge reaches the bottom of the window here, and
      // its first tile this much later.
      const directoryEnters = pin.end - (vh - sectionH) / 2;
      const tileEnters = directoryEnters
        + firstTile.getBoundingClientRect().top - directory.getBoundingClientRect().top;
      // Play out early enough to finish before that at an ordinary scroll
      // speed, but never before a little past the pin's start, where a nav
      // click to Contact lands.
      const lead = Math.min(360, Math.max(200, vh * 0.3));
      contactLinks = {
        // Scroll position at which the row, riding in, reaches its resting place.
        stopAt: pin.start - drop,
        drop,
        outAt: Math.max(directoryEnters - lead, pin.start + 120),
        tileEnters
      };
    };
    const placeContactLinks = (self) => {
      if (!contactLinks) return;
      const scroll = self.scroll();
      // Position. Up to stopAt the row rides with the section (offset 0).
      // From there the section keeps rising to its pin while the row is
      // pushed down by the same amount, so it stands still; once the section
      // is pinned the offset stays at `drop`.
      contactLinksY(Math.min(contactLinks.drop, Math.max(0, scroll - contactLinks.stopAt)));
      // Presence. During a nav flight the content is faded out, so set the
      // state outright rather than play it unseen into the fade-in.
      const gone = scroll >= contactLinks.outAt;
      if (gone !== contactLinksGone) {
        contactLinksGone = gone;
        if (isNavigatingRef.current) contactLinksOut.pause().progress(gone ? 1 : 0);
        else if (gone) contactLinksOut.timeScale(1).play();
        else contactLinksOut.timeScale(1).reverse();
      }
      // A fast scroll can bring the first tile in before the play-out ends:
      // finish it then, so the two are never on screen together.
      if (gone && scroll >= contactLinks.tileEnters && contactLinksOut.progress() < 1) {
        contactLinksOut.pause().progress(1);
      }
    };
    ScrollTrigger.create({
      id: "st-contact-links",
      start: 0,
      end: "max",
      onRefresh: (self) => { measureContactLinks(); placeContactLinks(self); },
      onUpdate: placeContactLinks
    });

    // --- HUD STOP MARKER: DIRECTORY (unpinned) ---
    // No camera writes here — the camera rests at commlink's end-of-orbit
    // state. Marks Directory active when the APP LIST (#system-index) itself
    // arrives — anchoring on the outer #gap-to-footer spacer lit the stop
    // while the viewport still showed dead space above the list.
    ScrollTrigger.create({
      id: "st-gap-to-footer",
      trigger: "#system-index",
      start: "top 65%",
      onToggle: (self) => {
        if (self.isActive && !isNavigatingRef.current) setActiveStop(4);
      },
    });

    // --- 8. FOOTER SLOW REVEAL ---
    // The footer's contact buttons are not part of the scrubbed rise. They
    // start hidden, play in once the footer has settled (rightmost first, so
    // the row fills in right to left), and play back out when the footer
    // starts to leave, so the entrance runs again on the next visit.
    // syncFooterLinks reads the reveal tween's own progress: that is where
    // the footer is drawn, and the raw scroll position runs up to a second
    // ahead of it (scrub: 1).
    gsap.set("#footer-links li", { autoAlpha: 0, x: reduceMotion ? 0 : 16 });
    const footerLinksIn = gsap.timeline({ paused: true }).to("#footer-links li", {
      autoAlpha: 1,
      x: 0,
      duration: 0.45,
      ease: "power3.out",
      stagger: { each: 0.1, from: "end" }
    }, 0.1);
    let footerReveal = null;
    let footerLinksShown = false;
    const syncFooterLinks = () => {
      if (!footerReveal) return;
      const progress = footerReveal.progress();
      // Not during a nav flight: the Directory click hard-syncs the reveal
      // to its end while the content is faded out, and the entrance would
      // play unseen. pointToPointNavigate calls this again on arrival.
      if (!footerLinksShown && progress >= 0.985 && !isNavigatingRef.current) {
        footerLinksShown = true;
        footerLinksIn.timeScale(1).play();
      } else if (footerLinksShown && progress < 0.95) {
        footerLinksShown = false;
        footerLinksIn.timeScale(2.5).reverse();
      }
    };
    footerLinksSyncRef.current = syncFooterLinks;
    footerReveal = gsap.from("footer", {
      yPercent: 100,
      ease: "none",
      onUpdate: syncFooterLinks,
      scrollTrigger: {
        id: "st-footer-reveal",
        trigger: "#gap-to-footer",
        start: "top bottom",
        end: "bottom bottom",
        scrub: 1
      }
    });

    // --- 9. WORDMARK HAND-OFF ---
    // The footer carries the same MAGNETIC ANOMALY wordmark, so the fixed one
    // at the top slides off the top edge while the footer rises into view, and
    // comes back when the footer leaves. The footer only clears the bottom
    // edge at the very end of st-footer-reveal: for a section s tall and a
    // footer f tall, over the last s*f/(s+f) px of scroll.
    // It has its own trigger, not a second tween on st-footer-reveal, because
    // a Directory nav click hard-syncs that one to its end. The wordmark sits
    // outside #content-layer and stays visible during the flight, so a
    // hard-sync would make it vanish in one frame; here it eases out instead.
    gsap.to("#wordmark", {
      yPercent: -100,
      ease: "none",
      scrollTrigger: {
        id: "st-wordmark-exit",
        trigger: "#gap-to-footer",
        start: () => {
          const section = document.getElementById("gap-to-footer");
          const footer = section && section.querySelector("footer");
          if (!footer) return "bottom bottom+=100";
          const s = section.offsetHeight;
          const f = footer.offsetHeight;
          return `bottom bottom+=${Math.round((s * f) / (s + f))}`;
        },
        end: "bottom bottom",
        scrub: 1
      }
    });

    return () => smoother.kill(); // gsap.context revert tears down triggers on its own
  }, { scope: appContainer });

  const perfCss = import.meta.env.DEV
    ? [
        PERF.has('noblur') && '* { backdrop-filter: none !important; -webkit-backdrop-filter: none !important; }',
        PERF.has('noshadow') && '* { box-shadow: none !important; text-shadow: none !important; filter: none !important; }',
        PERF.has('nomask') && '* { mask-image: none !important; -webkit-mask-image: none !important; clip-path: none !important; -webkit-clip-path: none !important; }',
        PERF.has('nodom') && '#content-layer { visibility: hidden !important; pointer-events: none !important; }',
      ].filter(Boolean).join('\n')
    : '';

  return (
    <div ref={appContainer} className="relative w-full overflow-x-hidden selection:bg-titan/30 selection:text-titan">
      {perfCss && <style>{perfCss}</style>}
      {/* WebGL Canvas sits behind everything */}
      <div className="fixed inset-0 z-0 bg-void pointer-events-none">
        {!PERF.has('nocanvas') && (
          <Canvas
            camera={{ position: [0, 0, 15], fov: 45, far: 5000 }}
            gl={{ antialias: false, powerPreference: "high-performance" }}
            dpr={PERF.has('dpr1') ? 1 : [1, 1.5]}
          >
            <SceneContents onReady={handleReady} />
          </Canvas>
        )}
      </div>

      <LoadingVeil ready={sceneReady} />

      <ScrollHUD
        currentStop={activeStop}
        activePanel={activePanel}
        onSelectStop={pointToPointNavigate}
        onSelectPanel={navigateToPanel}
      />

      {/* ScrollSmoother owns scrolling. Wrapper = fixed clip; content moves by
          transform. Plain pass-throughs — no position/overflow/height extras,
          so GSAP pinning (pin-spacers) measures normally. content-layer stays
          the fade-out target for pointToPointNavigate. */}
      <div id="smooth-wrapper" className="fixed inset-0 overflow-hidden">
        <div id="smooth-content">
          <div id="content-layer">
            <Hero ready={sceneReady} />
            <Payloads />
            <Manifesto />
            <CommLink />
            <DirectoryFooter />
          </div>
        </div>
      </div>

      <ScrollDebugHUD />
      <PerfFPSHud />
    </div>
  );
}
