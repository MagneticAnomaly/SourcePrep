import plugin from 'tailwindcss/plugin';

/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      // `hd` must stay a plain min-width string. Tailwind only generates the
      // `max-*` variants this site leans on (`max-md:` …) while every screen
      // is a simple min-width; an object or `raw` screen silently drops them.
      screens: {
        hd: '1700px',
      },
      colors: {
        void: '#050508',
        titan: '#E58D57',
        saturn: '#C19A6B',
        ice: '#F8F9FA',
        telemetry: '#8B949E',
        signal: '#4ADE80',
      },
      fontFamily: {
        sans: ['"Space Grotesk"', 'sans-serif'],
        serif: ['"Playfair Display"', 'serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      backgroundImage: {
        'gradient-radial': 'radial-gradient(var(--tw-gradient-stops))',
      }
    },
  },
  plugins: [
    // Variants that depend on viewport HEIGHT, kept out of `screens` for the
    // reason above.
    //
    // ORDERING: Tailwind emits plugin variants BEFORE its own screen
    // variants, so on its own `split:max-w-…` loses to `md:max-w-…`. Always
    // stack these on a screen variant — `md:split:…`, `md:short:…` — which
    // sorts after the bare `md:` rule. (`md:` costs nothing: both queries
    // already imply it wherever it matters.) To beat one of those in turn,
    // stack a wider screen in front: `hd:split:…`.
    //
    //   short  the window is too low for a project's full copy
    //   split  the portfolio shows copy and device side by side: any
    //          desktop-width window, and also a tablet-width one that is
    //          short — there, stacking would leave the device a sliver.
    //          Below `split` the portfolio stacks copy over device.
    plugin(({ addVariant }) => {
      addVariant('short', '@media (max-height: 760px)');
      addVariant('split', '@media (min-width: 1024px), (min-width: 768px) and (max-height: 760px)');
    }),
  ],
}
