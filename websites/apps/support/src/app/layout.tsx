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

const supportStructuredData = {
  '@context': 'https://schema.org',
  '@type': 'WebSite',
  '@id': 'https://support.sourceprep.io/#website',
  name: 'SourcePrep Support',
  url: 'https://support.sourceprep.io',
  publisher: {
    '@type': 'Organization',
    name: 'Magnetic Anomaly LLC',
    url: 'https://magneticanomaly.llc/',
  },
};

export const metadata: Metadata = {
  metadataBase: new URL('https://support.sourceprep.io'),
  title: {
    default: 'SourcePrep Support',
    template: '%s | SourcePrep Support',
  },
  description:
    'Support hub for SourcePrep: GitHub Discussions, bug reports, troubleshooting, and security reporting.',
  alternates: {
    canonical: '/',
  },
  openGraph: {
    title: 'SourcePrep Support',
    description:
      'Support hub for SourcePrep: GitHub Discussions, bug reports, troubleshooting, and security reporting.',
    url: 'https://support.sourceprep.io',
    siteName: 'SourcePrep Support',
    images: [
      {
        url: '/images/og-image.png',
        width: 1200,
        height: 630,
        alt: 'SourcePrep Support',
      },
    ],
    locale: 'en_US',
    type: 'website',
  },
  twitter: {
    card: 'summary_large_image',
    site: '@SourcePrep',
    creator: '@SourcePrep',
    title: 'SourcePrep Support',
    description:
      'Support hub for SourcePrep: GitHub Discussions, bug reports, troubleshooting, and security reporting.',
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
          dangerouslySetInnerHTML={{ __html: JSON.stringify(supportStructuredData) }}
        />
      </head>
      <body className="flex flex-col min-h-screen bg-background text-text selection:bg-primary/20 font-mono">
        <Script src="https://plausible.io/js/pa-l4-40TTsH65-qynGLddpJ.js" strategy="afterInteractive" />
        <Script id="plausible-init" strategy="afterInteractive" dangerouslySetInnerHTML={{ __html: `window.plausible=window.plausible||function(){(plausible.q=plausible.q||[]).push(arguments)},plausible.init=plausible.init||function(i){plausible.o=i||{}};plausible.init()` }} />
        <ClientLayout>{children}</ClientLayout>
      </body>
    </html>
  );
}
