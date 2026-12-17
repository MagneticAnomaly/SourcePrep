/** @type {import('next').NextConfig} */
const nextConfig = {
  ...(process.env.NEXT_DIST_DIR ? { distDir: process.env.NEXT_DIST_DIR } : {}),
  reactStrictMode: true,
  transpilePackages: ['@prep/ui'],
  pageExtensions: ['js', 'jsx', 'mdx', 'ts', 'tsx'],
  async redirects() {
    return [
      // Legacy /concepts/ routes permanently redirected to /how-it-works/ to
      // disambiguate from the prep_concepts MCP tool.
      { source: '/concepts', destination: '/how-it-works/indexing', permanent: true },
      { source: '/concepts/indexing', destination: '/how-it-works/indexing', permanent: true },
      { source: '/concepts/code-graph', destination: '/how-it-works/code-graph', permanent: true },
      { source: '/concepts/graph-enrichment', destination: '/how-it-works/graph-enrichment', permanent: true },
      { source: '/concepts/context', destination: '/how-it-works/context', permanent: true },
      // Explainer guides consolidated under /how-it-works/.
      { source: '/guides/embeddings', destination: '/how-it-works/embeddings', permanent: true },
      { source: '/guides/compression', destination: '/how-it-works/compression', permanent: true },
      { source: '/guides/smart-search', destination: '/how-it-works/smart-search', permanent: true },
      { source: '/guides/dynamic-model-loading', destination: '/how-it-works/dynamic-model-loading', permanent: true },
      { source: '/guides/clara', destination: '/how-it-works/compression', permanent: true },
      // Consolidated routes and removed hub pages.
      { source: '/guides', destination: '/guides/models', permanent: true },
      { source: '/guides/model-advisor', destination: '/guides/models', permanent: true },
    ];
  },
};

const withMDX = require('@next/mdx')()

module.exports = withMDX(nextConfig)
