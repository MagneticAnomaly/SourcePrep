import { Metadata } from 'next';

type MetaProps = {
  title: string;
  description: string;
  path: string;
  ogImage?: string;
  ogAlt?: string;
};

export function constructMetadata({
  title,
  description,
  path,
  ogImage = '/images/og-image.png',
  ogAlt,
}: MetaProps): Metadata {
  const fullTitle = `${title} | SourcePrep`;
  return {
    title,
    description,
    alternates: {
      canonical: path,
    },
    openGraph: {
      title: fullTitle,
      description,
      url: `https://sourceprep.io${path}`,
      siteName: 'SourcePrep',
      images: [
        {
          url: ogImage,
          width: 1200,
          height: 630,
          alt: ogAlt ?? `${title} — SourcePrep`,
        },
      ],
      locale: 'en_US',
      type: 'website',
    },
    twitter: {
      card: 'summary_large_image',
      site: '@SourcePrep',
      creator: '@SourcePrep',
      title: fullTitle,
      description,
      images: [ogImage],
    },
  };
}
