/** @type {import('next').NextConfig} */
const nextConfig = {
  ...(process.env.NEXT_DIST_DIR ? { distDir: process.env.NEXT_DIST_DIR } : {}),
  reactStrictMode: true,
  transpilePackages: ['@prep/ui'],
  async redirects() {
    return [
      {
        source: '/privacy',
        destination: '/security#data-collection',
        permanent: true,
      },
      {
        source: '/contact',
        destination: '/support',
        permanent: true,
      },
      {
        // Concept pages are canonical on the docs site (single source of truth).
        source: '/graph-enrichment',
        destination: 'https://docs.sourceprep.io/how-it-works/graph-enrichment',
        permanent: true,
      },
      {
        source: '/setup',
        destination: 'https://docs.sourceprep.io/mcp',
        permanent: true,
      },
      {
        source: '/integrations',
        destination: 'https://docs.sourceprep.io/mcp',
        permanent: true,
      },
      {
        source: '/claude-code',
        destination: 'https://docs.sourceprep.io/mcp/terminal',
        permanent: true,
      },
      {
        source: '/paperclip',
        destination: 'https://docs.sourceprep.io/mcp/paperclip',
        permanent: true,
      },
      {
        source: '/immune-system',
        destination: 'https://docs.sourceprep.io/mcp',
        permanent: true,
      },
      {
        source: '/community',
        destination: 'https://github.com/MagneticAnomaly/SourcePrep/discussions',
        permanent: true,
      },
      {
        source: '/about',
        destination: '/',
        permanent: true,
      },
      {
        source: '/compare/prep-vs-cursor-indexing',
        destination: '/compare',
        permanent: true,
      },
      {
        source: '/compare/prep-vs-greptile',
        destination: '/compare',
        permanent: true,
      },
    ];
  },
};

module.exports = nextConfig;
