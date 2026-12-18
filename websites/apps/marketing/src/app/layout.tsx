import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import Script from 'next/script';
import { Inter, JetBrains_Mono, IBM_Plex_Serif, Playfair_Display, Space_Mono, IBM_Plex_Sans, IBM_Plex_Mono } from 'next/font/google';

import '@prep/ui/styles';
import './globals.css';

import { ClientLayout } from './ClientLayout';

const inter = Inter({ subsets: ['latin'], variable: '--font-sans' });
const jetbrainsMono = JetBrains_Mono({ subsets: ['latin'], variable: '--font-mono' });
const playfair = Playfair_Display({ subsets: ['latin'], variable: '--font-serif' });
const spaceMono = Space_Mono({ weight: ['400', '700'], subsets: ['latin'], variable: '--font-space' });
const ibmPlexSans = IBM_Plex_Sans({ weight: ['400', '500', '600', '700'], subsets: ['latin'], variable: '--font-ibm-sans' });
const ibmPlexMono = IBM_Plex_Mono({ weight: ['400', '500', '600'], subsets: ['latin'], variable: '--font-ibm-mono' });
const ibmPlexSerif = IBM_Plex_Serif({ weight: ['400', '500', '600'], subsets: ['latin'], variable: '--font-heading' });


const structuredData = {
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
      '@id': 'https://sourceprep.io/#website',
      name: 'SourcePrep',
      url: 'https://sourceprep.io',
      publisher: { '@id': 'https://magneticanomaly.llc/#organization' },
    },
    {
      '@type': 'SoftwareApplication',
      '@id': 'https://sourceprep.io/#software',
      name: 'SourcePrep',
      url: 'https://sourceprep.io',
      downloadUrl: 'https://sourceprep.io/download',
      softwareHelp: 'https://docs.sourceprep.io',
      operatingSystem: 'macOS, Windows, Linux',
      applicationCategory: 'DeveloperApplication',
      license: 'https://www.apache.org/licenses/LICENSE-2.0',
      isAccessibleForFree: true,
      codeRepository: 'https://github.com/MagneticAnomaly/SourcePrep',
      publisher: { '@id': 'https://magneticanomaly.llc/#organization' },
      sameAs: [
        'https://github.com/MagneticAnomaly/SourcePrep',
        'https://x.com/SourcePrep',
      ],
      description:
        'Apache-2.0 local codebase intelligence MCP server for Claude Code, Codex, Cursor, and any MCP client. Maps imports, call chains, and symbol hierarchies with Rust + Tree-sitter and local ONNX embeddings; pairs with local Ollama or cloud BYOK.',
      featureList: [
        'Rust + Tree-sitter AST call and import graph across 8 languages and Markdown',
        'Local ONNX embeddings and Structural LOD 3–20x context compression',
        'Blast-radius traversal via prep_impact',
        'File-linked SQLite agent memory with automatic [STALE] drift detection',
        'Testable architectural concepts and SARIF audit enrichment',
        'Local stdio and SSE MCP server for Claude Code, Codex, Cursor, Devin Desktop (Windsurf), Antigravity, and VS Code',
      ],
      offers: {
        '@type': 'Offer',
        name: 'Open Source',
        price: '0',
        priceCurrency: 'USD',
      },
    },
  ],
};

export const metadata: Metadata = {
  metadataBase: new URL('https://sourceprep.io'),
  title: {
    default: 'SourcePrep — Structural Codebase Context MCP Server',
    template: '%s | SourcePrep',
  },
  description:
    'Apache-2.0 local codebase intelligence MCP server for Claude Code, Codex, Cursor, and any MCP client. Maps imports, call chains, and symbol hierarchies with Rust + Tree-sitter and local ONNX embeddings; pairs with local Ollama or cloud BYOK.',
  alternates: {
    canonical: '/',
  },
  openGraph: {
    title: 'SourcePrep — Structural Codebase Context MCP Server',
    description:
      'Apache-2.0 local codebase intelligence MCP server for Claude Code, Codex, Cursor, and any MCP client. Maps imports, call chains, and symbol hierarchies with Rust + Tree-sitter and local ONNX embeddings; pairs with local Ollama or cloud BYOK.',
    url: 'https://sourceprep.io',
    siteName: 'SourcePrep',
    images: [
      {
        url: '/images/og-image.png',
        width: 1200,
        height: 630,
        alt: 'SourcePrep — Structural codebase context for AI coding agents',
      },
    ],
    locale: 'en_US',
    type: 'website',
  },
  twitter: {
    card: 'summary_large_image',
    site: '@SourcePrep',
    creator: '@SourcePrep',
    title: 'SourcePrep — Structural Codebase Context MCP Server',
    description:
      'Apache-2.0 local codebase intelligence MCP server for Claude Code, Codex, Cursor, and any MCP client. Maps imports, call chains, and symbol hierarchies with Rust + Tree-sitter and local ONNX embeddings; pairs with local Ollama or cloud BYOK.',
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
    <html lang="en" data-prep-theme="m" className={`${inter.variable} ${jetbrainsMono.variable} ${playfair.variable} ${spaceMono.variable} ${ibmPlexSans.variable} ${ibmPlexMono.variable} ${ibmPlexSerif.variable}`}>
      <head>
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData) }}
        />
      </head>
      <body className="flex flex-col min-h-screen bg-background text-text selection:bg-primary/20 font-mono">
        <Script src="https://plausible.io/js/pa-EyiWunLuXsVDCxYAfsQ6-.js" strategy="afterInteractive" />
        <Script id="plausible-init" strategy="afterInteractive" dangerouslySetInnerHTML={{ __html: `window.plausible=window.plausible||function(){(plausible.q=plausible.q||[]).push(arguments)},plausible.init=plausible.init||function(i){plausible.o=i||{}};plausible.init()` }} />
        <ClientLayout>{children}</ClientLayout>
      </body>
    </html>
  );
}
