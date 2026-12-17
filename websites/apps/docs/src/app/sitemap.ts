import { MetadataRoute } from 'next';

// Source of truth: every live route listed in docsSidebar under src/app/.
// Update this list whenever a route is added, removed, or moved.
export default function sitemap(): MetadataRoute.Sitemap {
  const baseUrl = 'https://docs.sourceprep.io';

  const routes = [
    '',
    '/getting-started',
    '/getting-started/installation',
    '/getting-started/quick-start',
    '/how-it-works/indexing',
    '/how-it-works/code-graph',
    '/how-it-works/graph-enrichment',
    '/how-it-works/context',
    '/how-it-works/embeddings',
    '/how-it-works/compression',
    '/how-it-works/smart-search',
    '/how-it-works/dynamic-model-loading',
    '/dashboard',
    '/dashboard/projects',
    '/cli',
    '/cli/commands',
    '/cli/config',
    '/guides/models',
    '/guides/knowledge-scope',
    '/guides/path-weights',
    '/guides/codebase-audit',
    '/guides/audit-enrichment',
    '/guides/byok-batching',
    '/guides/concurrency-discovery',
    '/guides/team-sync',
    '/guides/enterprise-deploy',
    '/mcp',
    '/mcp/ides',
    '/mcp/terminal',
    '/mcp/paperclip',
    '/troubleshooting',
  ].map((route) => ({
    url: `${baseUrl}${route}`,
    lastModified: new Date().toISOString(),
    changeFrequency: 'weekly' as const,
    priority: route === '' ? 1.0 : 0.8,
  }));

  return routes;
}
