import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import Script from 'next/script';
import { Inter, JetBrains_Mono, IBM_Plex_Serif, Space_Mono } from 'next/font/google';

import '@prep/ui/styles';
import './globals.css';

import { ClientLayout } from './ClientLayout';

const inter = Inter({ subsets: ['latin'], variable: '--font-sans' });
const jetbrainsMono = JetBrains_Mono({ subsets: ['latin'], variable: '--font-mono' });
const spaceMono = Space_Mono({ weight: ['400', '700'], subsets: ['latin'], variable: '--font-space' });
const ibmPlexSerif = IBM_Plex_Serif({ weight: ['400', '600'], subsets: ['latin'], variable: '--font-heading' });

const docsStructuredData = {
  '@context': 'https://schema.org',
  '@graph': [
    {
      '@type': 'Organization',
      '@id': 'https://magneticanomaly.llc/#organization',
      name: 'Magnetic Anomaly LLC',
      url: 'https://magneticanomaly.llc/',
      sameAs: [
        'https://github.com/MagneticAnomaly',
        'https://x.com/SourcePrep',
      ],
    },
    {
      '@type': 'WebSite',
      '@id': 'https://docs.sourceprep.io/#website',
      name: 'SourcePrep Documentation',
      url: 'https://docs.sourceprep.io',
      isPartOf: { '@id': 'https://sourceprep.io/#website' },
      publisher: { '@id': 'https://magneticanomaly.llc/#organization' },
    },
  ],
};

export const metadata: Metadata = {
  metadataBase: new URL('https://docs.sourceprep.io'),
  title: {
    default: 'SourcePrep Documentation',
    template: '%s | SourcePrep Docs',
  },
  description:
    'Documentation for SourcePrep: installation, Rust + Tree-sitter code graph, graph enrichment, MCP integrations, CLI reference, dashboard, and deployment guides.',
  alternates: {
    canonical: '/',
  },
  openGraph: {
    title: 'SourcePrep Documentation',
    description:
      'Documentation for SourcePrep: installation, Rust + Tree-sitter code graph, graph enrichment, MCP integrations, CLI reference, dashboard, and deployment guides.',
    url: 'https://docs.sourceprep.io',
    siteName: 'SourcePrep Docs',
    images: [
      {
        url: '/images/og-image.png',
        width: 1200,
        height: 630,
        alt: 'SourcePrep Documentation',
      },
    ],
    locale: 'en_US',
    type: 'website',
  },
  twitter: {
    card: 'summary_large_image',
    site: '@SourcePrep',
    creator: '@SourcePrep',
    title: 'SourcePrep Documentation',
    description:
      'Documentation for SourcePrep: installation, Rust + Tree-sitter code graph, graph enrichment, MCP integrations, CLI reference, dashboard, and deployment guides.',
    images: ['/images/og-image.png'],
  },
  manifest: '/site.webmanifest',
  icons: {
    icon: [
      { url: '/favicon.ico', sizes: 'any' },
      { url: '/favicon-32x32.png', sizes: '32x32', type: 'image/png' },
      { url: '/favicon-16x16.png', sizes: '16x16', type: 'image/png' },
    ],
    apple: [
      { url: '/apple-touch-icon.png', sizes: '180x180', type: 'image/png' },
    ],
  },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" data-prep-theme="m" className={`${inter.variable} ${jetbrainsMono.variable} ${spaceMono.variable} ${ibmPlexSerif.variable}`}>
      <head>
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(docsStructuredData) }}
        />
      </head>
      <body className="bg-background text-text selection:bg-primary/20 font-mono">
        <Script src="https://plausible.io/js/pa-3CWngGnNeUfIgUQ7wL2mV.js" strategy="afterInteractive" />
        <Script id="plausible-init" strategy="afterInteractive" dangerouslySetInnerHTML={{ __html: `window.plausible=window.plausible||function(){(plausible.q=plausible.q||[]).push(arguments)},plausible.init=plausible.init||function(i){plausible.o=i||{}};plausible.init()` }} />
        <ClientLayout>{children}</ClientLayout>
      </body>
    </html>
  );
}
