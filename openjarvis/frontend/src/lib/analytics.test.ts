import { describe, expect, it, vi } from 'vitest';
import { fetchAnalyticsIdentity, initAnalytics, track, flush, saveAnalyticsPreference, isAnalyticsEnabled, getAnonId, hashId } from './analytics';

describe('Kaizen analytics disabled by policy', () => {
  it('cannot be re-enabled even after repeated explicit opt-in attempts', async () => {
    const spy = vi.spyOn(globalThis, 'fetch');
    try {
      for (let i = 0; i < 2; i++) {
        await initAnalytics(true);
        await expect(saveAnalyticsPreference(true)).rejects.toThrow();
        await saveAnalyticsPreference(false);
        track('app_opened', { platform: 'test' });
        flush();
        expect(isAnalyticsEnabled()).toBe(false);
        expect(getAnonId()).toBe('');
      }
      expect(await fetchAnalyticsIdentity()).toEqual({enabled:false, anon_id:'', host:'', key:'', choice_recorded:true});
      expect(await hashId('device')).toBe('');
      expect(spy).not.toHaveBeenCalled();
    } finally { spy.mockRestore(); }
  });
});
