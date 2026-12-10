import { describe, expect, it, vi } from 'vitest';
import { offerAnalyticsChoice } from './analytics-invitation';
describe('Kaizen does not offer sharing', () => {
  for (const ready of [true, false]) {
    for (const sharingModalSeen of [true, false]) {
      it('never opens sharing: ready=' + ready + ', seen=' + sharingModalSeen, () => {
        const open = vi.fn();
        const markSharingModalSeen = vi.fn();
        const spy = vi.spyOn(globalThis, 'fetch');
        try {
          expect(offerAnalyticsChoice({ready, sharingModalSeen, open, markSharingModalSeen})).toBeUndefined();
          expect(open).not.toHaveBeenCalled();
          expect(markSharingModalSeen).not.toHaveBeenCalled();
          expect(spy).not.toHaveBeenCalled();
        } finally { spy.mockRestore(); }
      });
    }
  }
});
