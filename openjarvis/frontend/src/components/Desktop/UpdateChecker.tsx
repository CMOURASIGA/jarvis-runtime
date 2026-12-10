// Upstream automatic desktop updates are disabled for the Kaizen distribution.
export function isAutoUpdateDisabled(): boolean { return true; }
export function setAutoUpdateDisabled(_disabled: boolean): void {}
export function UpdateChecker() { return null; }
