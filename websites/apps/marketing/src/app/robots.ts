import { MetadataRoute } from 'next';

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: '*',
      allow: '/',
      // /private/ is an internal-only route excluded from indexing.
      disallow: ['/private/'],
    },
    sitemap: 'https://sourceprep.io/sitemap.xml',
  };
}
