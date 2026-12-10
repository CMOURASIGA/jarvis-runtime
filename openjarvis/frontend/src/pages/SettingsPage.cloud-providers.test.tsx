import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

describe('Kaizen provider settings', () => {
  it('offers only the integrated Cloudflare manager; unsupported providers are not credential inputs', async () => {
    vi.stubGlobal('localStorage', { getItem: () => null });
    vi.stubGlobal('window', { __TAURI_INTERNALS__: {} });
    try {
      const { SettingsPage } = await import('./SettingsPage');
      const html = renderToStaticMarkup(<SettingsPage />);
      expect(html).toContain('Cloudflare Workers AI');
      expect(html).toContain('Google Gemma 4 26B');
      expect(html).toContain('sem integração ativa');
      expect(html).not.toContain('Atlas Cloud API key');
      expect(html).not.toContain('sk-ant-');
      expect(html).not.toContain('sk-or-');
      expect(html).not.toContain('placeholder="sk-..."');
      expect(html).not.toContain('placeholder="AI..."');
    } finally { vi.unstubAllGlobals(); }
  });
});
