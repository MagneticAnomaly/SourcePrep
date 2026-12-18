import type { Meta, StoryObj } from '@storybook/react';
import { AnimatedDesktop } from '../../components/console/AnimatedDesktop';
import {
  claudeDesktopFeaturedDemos,
  uxInviteButtonSilentClickDemo,
  uxBillingDrawerPrototypeDemo,
  engTransitiveImpactGuardrailDemo,
} from '../../components/console/demo-scripts';
import {
  uxOnboardingStepMergeDemo,
  uxEmptyStateCtaAuditDemo,
  uxSaveSpinnerClassicDemo,
  engStaleObservationClueDemo,
  engDiGatewayMismatchDemo,
  engPrePrHubAuditDemo,
} from './claude-storybook-demos';

const SCRIPT_OPTIONS = {
  'Website 1 · Silent Invite Button (UX Designer)': uxInviteButtonSilentClickDemo,
  'Website 2 · Billing Drawer Prototype (UX Designer)': uxBillingDrawerPrototypeDemo,
  'Website 3 · Auth Blast Radius & Rule (Engineer)': engTransitiveImpactGuardrailDemo,
  'Storybook · Merge Onboarding Steps (Prototyper)': uxOnboardingStepMergeDemo,
  'Storybook · Empty State CTA Audit (UX Designer)': uxEmptyStateCtaAuditDemo,
  'Storybook · Settings Save Spinner (Prototyper)': uxSaveSpinnerClassicDemo,
  'Storybook · Duplicate Payouts Regression (Engineer)': engStaleObservationClueDemo,
  'Storybook · Pending Checkout Capture (Engineer)': engDiGatewayMismatchDemo,
  'Storybook · Pre-Merge Auth Triage (Engineer)': engPrePrHubAuditDemo,
};

const meta: Meta<typeof AnimatedDesktop> = {
  title: 'Website/Demos/Claude Desktop',
  component: AnimatedDesktop,
  parameters: {
    layout: 'centered',
    docs: {
      description: {
        component:
          'Single-pane Claude Desktop MCP animations. Three curated scripts rotate on the website; all nine UX, prototyping, and engineering scenarios live here.',
      },
    },
  },
  argTypes: {
    script: {
      control: { type: 'select' },
      options: Object.keys(SCRIPT_OPTIONS),
      mapping: SCRIPT_OPTIONS,
    },
  },
};

export default meta;
type Story = StoryObj<typeof AnimatedDesktop>;

export const WebsiteRotation: Story = {
  name: 'Website Trio (Rotation)',
  args: {
    scripts: claudeDesktopFeaturedDemos,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

export const Website1SilentInvite: Story = {
  name: 'Website 1 · Silent Invite Button',
  args: {
    script: uxInviteButtonSilentClickDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

export const Website2BillingDrawer: Story = {
  name: 'Website 2 · Billing Drawer Prototype',
  args: {
    script: uxBillingDrawerPrototypeDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

export const Website3AuthBlastRadius: Story = {
  name: 'Website 3 · Auth Blast Radius & Rule',
  args: {
    script: engTransitiveImpactGuardrailDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

export const LibraryMergeOnboarding: Story = {
  name: 'Storybook · Merge Onboarding Steps',
  args: {
    script: uxOnboardingStepMergeDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

export const LibraryEmptyStateAudit: Story = {
  name: 'Storybook · Empty State CTA Audit',
  args: {
    script: uxEmptyStateCtaAuditDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

export const LibrarySettingsSaveSpinner: Story = {
  name: 'Storybook · Settings Save Spinner',
  args: {
    script: uxSaveSpinnerClassicDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

export const LibraryDuplicatePayouts: Story = {
  name: 'Storybook · Duplicate Payouts Regression',
  args: {
    script: engStaleObservationClueDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

export const LibraryPendingCheckout: Story = {
  name: 'Storybook · Pending Checkout Capture',
  args: {
    script: engDiGatewayMismatchDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

export const LibraryPreMergeAudit: Story = {
  name: 'Storybook · Pre-Merge Auth Triage',
  args: {
    script: engPrePrHubAuditDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};
