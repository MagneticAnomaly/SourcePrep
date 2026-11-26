import React from "react";
import { VsCodeApi } from "../global";
import { Network } from "lucide-react";

interface TracePanelProps {
  data: any;
  vscode: VsCodeApi;
}

export const TracePanel: React.FC<TracePanelProps> = ({ data }) => {
  const results = data?.nodes || [];
  const query = data?.query || "";

  if (!query) {
    return (
      <div className="p-8 h-screen flex flex-col items-center justify-center text-center">
        <Network className="w-12 h-12 stroke-1 mb-4 text-[var(--vscode-textLink-foreground)]" />
        <h2 className="text-lg font-bold mb-2">Trace Index</h2>
        <p className="text-[var(--vscode-descriptionForeground)] max-w-sm">
          Run a trace lookup to see the callers, imports and dependencies of a symbol.
        </p>
      </div>
    );
  }

  return (
    <div className="p-4 h-screen flex flex-col">
      <div className="mb-4">
        <h2 className="text-lg font-bold flex items-center gap-2">
          <Network className="w-5 h-5" />
          Trace: "{query}"
        </h2>
        <p className="text-xs opacity-70">{results.length} nodes found</p>
      </div>
      <div className="flex-1 overflow-auto bg-[var(--vscode-editor-background)] border border-[var(--vscode-editorWidget-border)] rounded-md p-4">
        <pre className="text-xs font-mono whitespace-pre-wrap">
          {JSON.stringify(results, null, 2)}
        </pre>
      </div>
    </div>
  );
};
