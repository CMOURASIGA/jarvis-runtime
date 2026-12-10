/** Kaizen privacy boundary: no analytics SDK, network calls or installation identity. */
export interface AnalyticsIdentity { enabled: boolean; anon_id: string; host: string; key: string; choice_recorded?: boolean }
export async function fetchAnalyticsIdentity(): Promise<AnalyticsIdentity> { return {enabled:false, anon_id:'', host:'', key:'', choice_recorded:true}; }
export async function saveAnalyticsPreference(enabled: boolean): Promise<void> { if(enabled) throw new Error('Estatísticas externas desativadas no Kaizen.'); }
export async function initAnalytics(_force = false): Promise<void> {}
export function track(_event: string, _properties: Record<string, unknown> = {}): void {}
export function flush(): void {}
export function isAnalyticsEnabled(): boolean { return false; }
export function getAnonId(): string { return ''; }
export async function hashId(_s: string): Promise<string> { return ''; }
export function detectPlatform(): string { return 'web'; }
