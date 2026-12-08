import { useEffect, useState } from 'react';
import { AIModelsPanel, type AIModelsFocus, type AIModelsPanelProps } from '@prep/ui';
import { SettingsPage } from '../SettingsPage';
import { parseSettingsFocus } from '../routeParser';

export type AIModelsPageProps = Omit<AIModelsPanelProps, 'focus'>;

/** Reads `?focus=` now and whenever the URL changes (popstate). */
function useFocusParam(): AIModelsFocus | null {
  const read = () => parseSettingsFocus(window.location.search) as AIModelsFocus | null;
  const [focus, setFocus] = useState<{ value: AIModelsFocus | null; n: number }>(() => ({ value: read(), n: 0 }));
  useEffect(() => {
    const onPop = () => setFocus((f) => ({ value: read(), n: f.n + 1 }));
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);
  return focus.value;
}

/**
 * Settings → AI Models (Global scope).
 *
 * Autosave: every change goes through `handleLLMConfigChange`, which the
 * debounced auto-save in useLLMConfig persists; provider CRUD persists
 * immediately. No Save/Discard.
 */
export function AIModelsPage(props: AIModelsPageProps) {
  const focus = useFocusParam();
  return (
    <SettingsPage
      title="AI Models"
      scope="global"
      description="Which models SourcePrep uses for each part of indexing. Changes save automatically."
    >
      <AIModelsPanel {...props} focus={focus} />
    </SettingsPage>
  );
}
