import { addons } from '@storybook/manager-api';
import { create } from '@storybook/theming';

// SourcePrep Design System Storybook chrome — aligned with the canonical
// architectural Light Mode tokens in `packages/ui/src/tokens/index.css`:
// cool-mineral rail (#F5F7F9), crisp white stage (#FFFFFF), midnight-indigo
// ink (#0F162A), and deep oceanic cyan-teal accent (#06738E).
const sourcePrepLight = create({
  base: 'light',

  brandTitle: 'SourcePrep · Design System',
  brandUrl: 'https://sourceprep.io',
  brandTarget: '_blank',
  brandImage: './sourceprep-logo.png',

  // App canvas — sidebar and surrounding chrome
  appBg: '#F5F7F9',           // --background (222 25% 97%)
  appContentBg: '#FFFFFF',    // --surface (0 0% 100%)
  appPreviewBg: '#FFFFFF',
  appBorderColor: '#D5DAE2',  // --border (220 18% 86%)
  appBorderRadius: 6,

  // Top toolbar / footer addon bar
  barBg: '#EDEEF3',           // --surface-raised (222 20% 94%)
  barTextColor: '#47516B',    // --text-muted (224 20% 35%)
  barSelectedColor: '#06738E',// --primary (192 92% 29%)
  barHoverColor: '#0F162A',   // --text (228 48% 11%)

  // Body text
  textColor: '#0F162A',       // --text
  textInverseColor: '#FFFFFF',
  textMutedColor: '#47516B',  // --text-muted

  // Form inputs (search, controls)
  inputBg: '#FFFFFF',
  inputBorder: '#D5DAE2',
  inputTextColor: '#0F162A',
  inputBorderRadius: 6,

  // Brand color (selected sidebar row, active links)
  colorPrimary: '#06738E',    // --primary
  colorSecondary: '#06738E',

  // Typography
  fontBase: '"Inter", "IBM Plex Sans", ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif',
  fontCode: '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace',
});

addons.setConfig({
  theme: sourcePrepLight,
  showPanel: false,
  panelPosition: 'bottom',
});
