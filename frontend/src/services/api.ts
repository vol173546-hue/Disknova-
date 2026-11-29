export const API_BASE = 'http://127.0.0.1:48731';
export type Drive = { path: string; device: string; filesystem: string; total: number; used: number; free: number; percent: number };
export type ScanFile = { path: string; name: string; size: number; modified?: number; created?: number | null; extension?: string };
export type ScanResult = { root: string; files: number; folders: number; bytes: number; errors: number; cancelled?: boolean; top_files: ScanFile[]; top_folders?: ScanFile[]; extensions: Record<string, number> };
export type ScanJob = { id: string; status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'; progress: { visited: number; files: number; folders: number; bytes: number }; result?: ScanResult | null; error?: string | null };
export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); this.name = 'ApiError'; }
}
const enc = (s: string) => encodeURIComponent(s);
const rec = (x: unknown): Record<string, unknown> => x && typeof x === 'object' ? x as Record<string, unknown> : {};
async function localAuthHeaders(): Promise<Record<string, string>> {
  const token = await (window as any).disknova?.apiToken?.();
  return token ? { 'X-DiskNova-Token': String(token) } : {};
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method ?? 'GET').toUpperCase();
  const authHeaders = await localAuthHeaders();
  let response: Response | undefined;
  for (let attempt = 0; ; attempt++) {
    try {
      response = await fetch(API_BASE + path, {
        ...init,
        headers: { Accept: 'application/json', ...authHeaders, ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
        signal: init?.signal ?? AbortSignal.timeout(30000),
      });
      break;
    } catch (error) {
      // Retry only idempotent reads while the bundled local API is starting.
      if (method !== 'GET' || attempt >= 19) {
        throw new ApiError(error instanceof Error ? error.message : 'Service local indisponible', 0);
      }
      await new Promise(resolve => setTimeout(resolve, 500));
    }
  }
  const raw = await response.text();
  let body: unknown;
  try { body = raw ? JSON.parse(raw) : null; } catch { body = raw; }
  if (!response.ok) throw new ApiError(String(rec(body).detail ?? `Erreur API ${response.status}`), response.status);
  return body as T;
}
const pathQ = (endpoint: string, root: string) => `${endpoint}?path=${enc(root)}`;
export async function getDrives(): Promise<Drive[]> { return request('/api/drives'); }
export async function startScan(path: string, exclude_paths: string[] = []): Promise<{ job_id: string }> { return request('/api/scan', { method: 'POST', body: JSON.stringify({ path, exclude_paths }) }); }
export async function getScan(id: string): Promise<ScanJob> {
  const x = await request<Record<string, unknown>>(`/api/scan/${enc(id)}`);
  return { ...x, id: String(x.id ?? id), status: x.status as ScanJob['status'], progress: (x.progress ?? {}) as ScanJob['progress'] } as ScanJob;
}
export const cancelScan = (id: string) => request(`/api/scan/${enc(id)}`, { method: 'DELETE' });
export const searchFiles = (root: string, q: string, min?: number, max?: number, ext?: string, kind?: string, after?: number, before?: number, location?: string, createdAfter?: number, createdBefore?: number) => {
  const params = new URLSearchParams({ path: root, q });
  if (min !== undefined) params.set('min_size', String(min));
  if (max !== undefined) params.set('max_size', String(max));
  if (ext) params.set('ext', ext);
  if (kind) params.set('type', kind);
  if (after !== undefined) params.set('after', String(after));
  if (before !== undefined) params.set('before', String(before));
  if (location) params.set('location', location);
  if (createdAfter !== undefined) params.set('created_after', String(createdAfter));
  if (createdBefore !== undefined) params.set('created_before', String(createdBefore));
  return request(`/api/files?${params}`);
};
export const getExplorer = (root: string, sort = 'path', descending = false, q = '', ext = '') => { const params = new URLSearchParams({ path: root, sort, descending: String(descending) }); if (q) params.set('q', q); if (ext) params.set('ext', ext); return request(`/api/explorer?${params}`); };
export const getDuplicates = (root: string) => request(pathQ('/api/duplicates', root));
export const getCleanupCandidates = (root: string) => request(pathQ('/api/cleanup/candidates', root));
export const simulateCleanup = (paths: string[]) => request('/api/cleanup/simulate', { method: 'POST', body: JSON.stringify({ paths }) });
export const deleteFiles = (paths: string[]) => request('/api/cleanup/delete', { method: 'POST', body: JSON.stringify({ paths, confirmed: true }) });
export const deleteDuplicateFiles = (root: string, paths: string[]) => request(`/api/duplicates/delete?root=${enc(root)}`, { method: 'POST', body: JSON.stringify({ paths, confirmed: true }) });
export const getExtensions = (root: string) => request(pathQ('/api/stats/extensions', root));
export const getStorageMap = (root: string) => request(pathQ('/api/stats/map', root));
export const getRecommendations = (root: string) => request(`/api/recommendations?root=${enc(root)}`);
export const getLatestScan = (root: string) => request(`/api/scan/latest?path=${enc(root)}`);
export const getHistory = () => request('/api/history');
export const getOperationHistory = () => request('/api/history/operations');
export const getDriveHistory = () => request('/api/history/drives');
export const getPrediction = () => request('/api/prediction');
export const getReports = () => request('/api/reports');
export async function downloadReport(fmt: 'json' | 'csv' | 'html' | 'pdf', root: string) {
  const headers = await localAuthHeaders();
  const response = await fetch(`${API_BASE}/api/reports/${fmt}?path=${enc(root)}`, { headers });
  if (!response.ok) throw new ApiError(`Erreur export ${response.status}`, response.status);
  const blob = await response.blob(), url = URL.createObjectURL(blob), anchor = document.createElement('a');
  anchor.href = url; anchor.download = `disknova-report.${fmt}`; anchor.click(); URL.revokeObjectURL(url);
}
export const formatBytes = (n: number, unit = 'auto') => {
  if (!Number.isFinite(n) || n < 0) return '—';
  const names = unit === 'binary' ? ['o', 'Kio', 'Mio', 'Gio', 'Tio'] : ['o', 'Ko', 'Mo', 'Go', 'To'];
  const base = unit === 'binary' ? 1024 : 1000;
  let index = 0, value = n;
  while (value >= base && index < names.length - 1) { value /= base; index++; }
  return `${value.toFixed(index ? 1 : 0)} ${names[index]}`;
};
