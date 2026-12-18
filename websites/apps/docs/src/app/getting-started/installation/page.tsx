import { AnchorHeading } from '../../../components/AnchorHeading';

export const metadata = {
  title: 'Installation',
  description: 'Install SourcePrep on macOS, Windows, or Linux, or build the Python daemon and Rust engine from source.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/getting-started" className="text-sm text-text-muted">
          ← Getting Started
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">Installation</h1>
        <p className="mt-4 text-lg text-text-muted">
          Install SourcePrep on macOS, Windows, or Linux, or build the daemon and Rust engine locally from source.
        </p>

        <div className="mt-12 prose max-w-none">
          <AnchorHeading id="prerequisites" level="h2">Prerequisites</AnchorHeading>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><span className="font-semibold text-text">OS:</span> macOS (11+), Windows (10+), or Linux.</li>
            <li><span className="font-semibold text-text">Disk:</span> ~500 MB for the app and default embedding model. Index size depends on your codebase.</li>
            <li><span className="font-semibold text-text">Building from source:</span> Python 3.11+, Node 20, a Rust toolchain, <code>maturin</code>, and either <code>uv</code> or the Python <code>build</code> package (installing prebuilt wheels requires Python 3.11+ only).</li>
          </ul>

          <AnchorHeading id="download" level="h2" className="mt-8">Desktop Installers (Closed Beta)</AnchorHeading>
          <div className="not-prose my-4 rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-text-muted">
            <span className="font-semibold text-text">Closed beta notice:</span> Desktop <code>.dmg</code> and <code>.msi</code> installers on{' '}
            <a href="https://sourceprep.io/download" className="text-primary hover:underline">sourceprep.io/download</a>{' '}
            are currently in closed beta (coming soon for general download), and <code>pip install prep</code> is not published on PyPI yet.
            To run SourcePrep today, build the wheels directly from the GitHub repository below.
          </div>

          <div className="not-prose grid sm:grid-cols-2 gap-4 my-6">
            <a
              href="https://sourceprep.io/download"
              className="flex flex-col p-5 rounded-lg border border-border bg-surface hover:border-primary transition-colors"
            >
              <div className="text-lg font-bold">macOS</div>
              <div className="text-sm text-text-muted mt-1">.dmg installer (Apple Silicon) — Closed beta</div>
            </a>
            <a
              href="https://sourceprep.io/download"
              className="flex flex-col p-5 rounded-lg border border-border bg-surface hover:border-primary transition-colors"
            >
              <div className="text-lg font-bold">Windows</div>
              <div className="text-sm text-text-muted mt-1">.msi installer (x64) — Closed beta</div>
              <div className="text-xs text-text-muted mt-2">Microsoft Store distribution is planned.</div>
            </a>
          </div>
          <p className="text-sm text-text-muted">
            <span className="font-semibold text-text">Linux:</span>{' '}
            <a href="#build-from-source" className="text-primary hover:underline">build from source</a>{' '}
            and open the dashboard in your browser at <code>http://localhost:8400/ui</code>. SourcePrep is not distributed through the Mac App Store because the indexer requires full filesystem access outside app sandboxing.
          </p>

          <AnchorHeading id="install-macos" level="h3" className="mt-6">macOS Desktop App</AnchorHeading>
          <ol className="list-decimal pl-5 text-sm text-text-muted space-y-2">
            <li>Open the downloaded <code>.dmg</code> file.</li>
            <li>Drag <span className="font-semibold text-text">SourcePrep</span> into your Applications folder.</li>
            <li>Launch SourcePrep from Applications (or Spotlight: <code>Cmd+Space</code> → &quot;SourcePrep&quot;).</li>
          </ol>
          <p className="text-sm text-text-muted mt-2">
            <em>On first launch, macOS may ask you to confirm the app is from an identified developer. Click &quot;Open&quot; to proceed.</em>
          </p>

          <AnchorHeading id="install-windows" level="h3" className="mt-6">Windows Desktop App</AnchorHeading>
          <ol className="list-decimal pl-5 text-sm text-text-muted space-y-2">
            <li>Run the downloaded <code>.msi</code> installer.</li>
            <li>Follow the installation wizard (default settings are fine).</li>
            <li>Launch SourcePrep from the Start Menu or Desktop shortcut.</li>
          </ol>

          <AnchorHeading id="build-from-source" level="h2" className="mt-8">Build from Source (Python + Rust)</AnchorHeading>
          <p>
            Clone{' '}
            <a href="https://github.com/MagneticAnomaly/SourcePrep" className="text-primary hover:underline" target="_blank" rel="noopener noreferrer">
              MagneticAnomaly/SourcePrep
            </a>{' '}
            and build both the dashboard-bundled Python wheel and the Rust engine wheel. Note that <code>pip install prep</code> is not available on PyPI yet.
          </p>
          <pre className="overflow-x-auto rounded-lg bg-surface-raised border border-border p-4 text-sm">
            <code>{`git clone https://github.com/MagneticAnomaly/SourcePrep.git
cd SourcePrep
npm ci

scripts/build_wheel.sh                    # dist/prep-<version>-py3-none-any.whl (includes dashboard)
(cd engine && maturin build --release)    # engine/target/wheels/prep_engine-<version>-*.whl

pip install dist/prep-*.whl engine/target/wheels/prep_engine-*.whl
prep serve                                # open http://localhost:8400/ui`}</code>
          </pre>

          <AnchorHeading id="verify" level="h2" className="mt-8">Verify Installation</AnchorHeading>
          <p>
            Launch the desktop app, or run <code>prep serve</code> to start the daemon and then open <code>http://localhost:8400/ui</code> in your browser (<code>prep ui</code> opens it for you). The <code>prep</code> CLI is installed by the Python wheel. If you installed the wheels, verify it in your terminal:
          </p>
          <pre className="overflow-x-auto rounded-lg bg-surface-raised border border-border p-4 text-sm">
            <code>prep version</code>
          </pre>

          <AnchorHeading id="licensing" level="h2" className="mt-8">Licensing</AnchorHeading>
          <p>
            SourcePrep is permanently licensed under <span className="font-semibold text-text">Apache-2.0</span> with zero capability paywalls in the core engine (see{' '}
            <a href="https://github.com/MagneticAnomaly/SourcePrep/blob/main/CHARTER.md" className="text-primary hover:underline" target="_blank" rel="noopener noreferrer">
              CHARTER.md
            </a>
            ). Open-source builds make zero license network calls and require no account or activation.
          </p>
          <p className="text-sm text-text-muted mt-2">
            Commercial desktop builds and upcoming Pro/Teams plans validate license keys through Lemon Squeezy every 7 days with a 30-day offline grace period, managed in <code>Settings → License</code>. See{' '}
            <a href="https://sourceprep.io/pricing" className="text-primary hover:underline">sourceprep.io/pricing</a>{' '}
            for plan details.
          </p>

          <AnchorHeading id="upgrading" level="h2" className="mt-8">Upgrading</AnchorHeading>
          <p>
            The SourcePrep desktop app checks for updates on launch and notifies you when a new release is ready. Source builds and CLI installs can be updated by pulling the latest repository commits and rebuilding the wheels, or downloading the latest installer from{' '}
            <a href="https://sourceprep.io/download" className="text-primary hover:underline">sourceprep.io/download</a>.
          </p>

          <div className="mt-8 rounded-lg border border-blue-500/20 bg-blue-500/5 p-4">
            <h2 className="text-base font-semibold text-blue-500 mb-2 mt-0">Next Steps</h2>
            <p className="text-sm text-text-muted mb-0">
              Once installed, follow the <a href="/getting-started/quick-start" className="text-primary hover:underline">Quick Start</a> guide to index your first project.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
