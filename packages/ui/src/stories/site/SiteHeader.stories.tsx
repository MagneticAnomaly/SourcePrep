import type { Meta, StoryObj } from '@storybook/react';
import { SiteHeader, buildSiteHeaderConfig } from '../../components/site/SiteHeader';

const meta: Meta<typeof SiteHeader> = {
  title: 'Website/Layout/SiteHeader',
  component: SiteHeader,
  parameters: {
    layout: 'fullscreen',
  },
  tags: ['autodocs'],
};

export default meta;
type Story = StoryObj<typeof SiteHeader>;

const prodUrls = {
  home: 'https://sourceprep.io',
  docs: 'https://docs.sourceprep.io',
};

export const MarketingHome: Story = {
  args: buildSiteHeaderConfig({
    site: 'marketing',
    pathname: '/',
    urls: { home: '', docs: prodUrls.docs },
  }),
};

export const MarketingPricingActive: Story = {
  args: buildSiteHeaderConfig({
    site: 'marketing',
    pathname: '/pricing',
    urls: { home: '', docs: prodUrls.docs },
  }),
};

export const DocsSubsite: Story = {
  args: buildSiteHeaderConfig({
    site: 'docs',
    pathname: '/guides/models',
    urls: { home: prodUrls.home, docs: '' },
  }),
};

export const PaymentsCheckout: Story = {
  args: buildSiteHeaderConfig({
    site: 'payments',
    pathname: '/',
    urls: prodUrls,
  }),
};

export const SupportSubsite: Story = {
  args: buildSiteHeaderConfig({
    site: 'support',
    pathname: '/',
    urls: prodUrls,
  }),
};

export const WithBadge: Story = {
  args: {
    ...buildSiteHeaderConfig({
      site: 'marketing',
      pathname: '/',
      urls: { home: '', docs: prodUrls.docs },
    }),
    productBadge: 'Beta',
  },
};
