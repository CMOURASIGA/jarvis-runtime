import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { OptInModal } from './OptInModal';
describe('Kaizen prohibits external sharing UI', () => {
 it('renders no promotion, controls or identity fields', () => {
  const onClose = vi.fn();
  expect(renderToStaticMarkup(<OptInModal onClose={onClose}/>)).toBe('');
  expect(onClose).not.toHaveBeenCalled();
 });
});
