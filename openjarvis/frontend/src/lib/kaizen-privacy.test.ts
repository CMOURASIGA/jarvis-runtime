import { describe, expect, it, vi } from 'vitest';
import { fetchAnalyticsIdentity, initAnalytics, track, flush, getAnonId, saveAnalyticsPreference, isAnalyticsEnabled } from './analytics';
import { offerAnalyticsChoice } from './analytics-invitation';
import { submitSavings } from './api';
import { LEADERBOARD_ENABLED } from './supabase';
describe('Kaizen privacy boundary', () => {
  it('never requests identity, tracks events or opens a sharing dialog', async () => {
    const spy = vi.spyOn(globalThis, 'fetch');
    const open = vi.fn();
    try {
      await initAnalytics(true);
      track('app_opened', { platform: 'test' });
      flush();
      expect(await fetchAnalyticsIdentity()).toEqual({enabled:false, anon_id:'', host:'', key:'', choice_recorded:true});
      expect(isAnalyticsEnabled()).toBe(false);
      expect(getAnonId()).toBe('');
      await expect(saveAnalyticsPreference(true)).rejects.toThrow();
      offerAnalyticsChoice({ready:true, sharingModalSeen:false, open, markSharingModalSeen:vi.fn()});
      expect(open).not.toHaveBeenCalled();
      expect(LEADERBOARD_ENABLED).toBe(false);
      expect(await submitSavings({anon_id:'test',display_name:'test',email:'test@example.invalid',total_calls:1,total_tokens:1,dollar_savings:1,energy_wh_saved:1,flops_saved:1})).toBe(false);
      expect(spy).not.toHaveBeenCalled();
    } finally { spy.mockRestore(); }
  });
});
