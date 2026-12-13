import type {
  Camera, SafetyEvent, Supervisor, SystemStatus, User, Worker, Zone, NotificationLog,
} from './types';

const TOKEN_KEY = 'safetyai.token';

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

function errorMessage(body: any, fallback: string): string {
  const d = body?.detail;
  if (!d) return fallback;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) return d.map((e) => `${(e.loc || []).slice(-1)[0] ?? ''}: ${e.msg}`).join('; ');
  return d.message || fallback;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set('Authorization', `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const res = await fetch(`/api${path}`, { ...init, headers });
  if (res.status === 401) {
    onUnauthorized();
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, errorMessage(body, `${res.status} ${res.statusText}`));
  }
  const type = res.headers.get('content-type') || '';
  return (type.includes('application/json') ? res.json() : (res.text() as any)) as Promise<T>;
}

const json = (method: string, body?: unknown): RequestInit => ({ method, body: body === undefined ? undefined : JSON.stringify(body) });

/** URL for <img>/<a> tags that can't send headers. */
export function authUrl(path: string): string {
  const token = getToken();
  const sep = path.includes('?') ? '&' : '?';
  return `/api${path}${token ? `${sep}token=${encodeURIComponent(token)}` : ''}`;
}

export function qs(params: Record<string, any>): string {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') p.set(k, String(v));
  });
  const s = p.toString();
  return s ? `?${s}` : '';
}

export const api = {
  // auth & users
  login: (username: string, password: string) =>
    request<{ access_token: string; user: User }>('/auth/login', json('POST', { username, password })),
  me: () => request<User>('/auth/me'),
  changePassword: (current_password: string, new_password: string) =>
    request('/auth/change-password', json('POST', { current_password, new_password })),
  users: () => request<User[]>('/users'),
  createUser: (body: Partial<User> & { password: string }) => request<User>('/users', json('POST', body)),
  updateUser: (id: number, body: Partial<User> & { password?: string }) => request<User>(`/users/${id}`, json('PUT', body)),
  deleteUser: (id: number) => request(`/users/${id}`, json('DELETE')),

  // system
  status: () => request<SystemStatus>('/system/status'),
  settings: () => request<{ values: Record<string, any>; presets: Record<string, any>; editable: boolean }>('/settings'),
  saveSettings: (values: Record<string, any>) => request<{ values: Record<string, any> }>('/settings', json('PUT', values)),

  // cameras
  cameras: () => request<Camera[]>('/cameras'),
  createCamera: (body: Partial<Camera>) => request<Camera>('/cameras', json('POST', body)),
  updateCamera: (id: number, body: Partial<Camera>) => request<Camera>(`/cameras/${id}`, json('PUT', body)),
  deleteCamera: (id: number) => request(`/cameras/${id}`, json('DELETE')),
  startCamera: (id: number) => request<Camera>(`/cameras/${id}/start`, json('POST')),
  stopCamera: (id: number) => request<Camera>(`/cameras/${id}/stop`, json('POST')),
  testCamera: (source_type: string, source_uri: string) =>
    request<{ ok: boolean; message: string; preview?: string; resolution?: number[]; normalized_uri?: string }>(
      '/cameras/test', json('POST', { source_type, source_uri })),
  uploadVideo: (file: File, name: string) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('name', name);
    return request<Camera>('/cameras/upload', { method: 'POST', body: fd });
  },
  ingestToken: (id: number) => request<{ token: string; camera_name: string }>(`/cameras/${id}/ingest-token`, json('POST')),
  networkInfo: () => request<{ lan_ip: string; frontend_port: number; phone_port: number; phone_https: boolean }>('/cameras/network-info'),

  // zones
  zones: (camera_id?: number) => request<Zone[]>(`/zones${qs({ camera_id })}`),
  createZone: (body: Partial<Zone>) => request<Zone>('/zones', json('POST', body)),
  updateZone: (id: number, body: Partial<Zone>) => request<Zone>(`/zones/${id}`, json('PUT', body)),
  deleteZone: (id: number) => request(`/zones/${id}`, json('DELETE')),

  // events
  events: (params: Record<string, any> = {}) => request<{ items: SafetyEvent[]; total: number }>(`/events${qs(params)}`),
  event: (id: number) => request<SafetyEvent>(`/events/${id}`),
  eventSummary: () => request<{ total: number; open: number; critical_open: number; today: number; today_by_type: Record<string, number>; by_type: Record<string, number> }>('/events/summary'),
  updateEvent: (id: number, body: { status?: string; notes?: string }) => request<SafetyEvent>(`/events/${id}`, json('PATCH', body)),
  bulkEvents: (ids: number[], status: string) => request('/events/bulk', json('POST', { ids, status })),
  deleteEvent: (id: number) => request(`/events/${id}`, json('DELETE')),

  // workers
  workers: () => request<Worker[]>('/workers'),
  faceStatus: () => request<{ available: boolean; error: string; embeddings: number }>('/workers/status'),
  createWorker: (data: Record<string, string>, images: Blob[]) => {
    const fd = new FormData();
    Object.entries(data).forEach(([k, v]) => fd.append(k, v ?? ''));
    images.forEach((img, i) => fd.append('images', img, `photo_${i}.jpg`));
    return request<{ worker: Worker; faces_added: number; errors: string[] }>('/workers', { method: 'POST', body: fd });
  },
  updateWorker: (id: number, body: Partial<Worker>) => request<Worker>(`/workers/${id}`, json('PUT', body)),
  deleteWorker: (id: number) => request(`/workers/${id}`, json('DELETE')),
  addFaces: (id: number, images: Blob[]) => {
    const fd = new FormData();
    images.forEach((img, i) => fd.append('images', img, `photo_${i}.jpg`));
    return request<{ worker: Worker; faces_added: number; errors: string[] }>(`/workers/${id}/faces`, { method: 'POST', body: fd });
  },
  addFaceFromCamera: (id: number, camera_id: number) =>
    request<{ worker: Worker; faces_added: number; errors: string[] }>(`/workers/${id}/faces/from-camera`, json('POST', { camera_id })),
  deleteFace: (faceId: number) => request(`/workers/faces/${faceId}`, json('DELETE')),

  // supervisors & notifications
  supervisors: () => request<Supervisor[]>('/supervisors'),
  createSupervisor: (body: Partial<Supervisor>) => request<Supervisor>('/supervisors', json('POST', body)),
  updateSupervisor: (id: number, body: Partial<Supervisor>) => request<Supervisor>(`/supervisors/${id}`, json('PUT', body)),
  deleteSupervisor: (id: number) => request(`/supervisors/${id}`, json('DELETE')),
  testSupervisor: (id: number) => request<{ results: { channel: string; ok: boolean; info: string }[] }>(`/supervisors/${id}/test`, json('POST')),
  notifications: (params: Record<string, any> = {}) => request<{ items: NotificationLog[]; total: number }>(`/notifications${qs(params)}`),

  // analytics
  overview: (days: number, camera_id?: number) => request<any>(`/analytics/overview${qs({ days, camera_id })}`),
  compliance: (hours: number, camera_id?: number) => request<any[]>(`/analytics/compliance${qs({ hours, camera_id })}`),
  heatmap: (camera_id: number, days: number, kind: string) =>
    request<{ width: number; height: number; samples: number; grid: number[][] }>(`/analytics/heatmap${qs({ camera_id, days, kind })}`),
  risk: (days: number) => request<any>(`/analytics/risk${qs({ days })}`),
  report: (days: number) => request<any>(`/analytics/report${qs({ days })}`),
};
