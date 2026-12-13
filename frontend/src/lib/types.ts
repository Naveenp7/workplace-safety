export type Role = 'admin' | 'supervisor' | 'viewer';

export interface User {
  id: number;
  username: string;
  full_name: string;
  email: string | null;
  role: Role;
  is_active: boolean;
  must_change_password: boolean;
  last_login: string | null;
  created_at?: string;
}

export type SourceType = 'webcam' | 'ip' | 'rtsp' | 'file' | 'browser';

export interface CameraLive {
  running: boolean;
  status: string;
  error?: string;
  capture_fps?: number;
  process_fps?: number;
  latency_ms?: number;
  resolution?: [number, number];
  counts?: Partial<Counts>;
}

export interface Camera {
  id: number;
  name: string;
  source_type: SourceType;
  source_uri: string;
  location: string;
  enabled: boolean;
  loop_video: boolean;
  fps_limit: number;
  created_at: string;
  live: CameraLive;
}

export type ZoneType = 'walkway' | 'restricted' | 'ppe_required' | 'work_area';

export interface Point {
  x: number;
  y: number;
}

export interface Zone {
  id: number;
  name: string;
  zone_type: ZoneType;
  camera_id: number;
  points: Point[];
  is_active: boolean;
  color: string;
  detection_threshold: number;
  persistence_seconds: number;
  authorized_workers: number[];
  required_ppe: string[];
}

export type EventType = 'ppe_violation' | 'restricted_area' | 'fall_detected' | 'unsafe_posture' | 'obstacle_detected';
export type Severity = 'low' | 'medium' | 'high' | 'critical';
export type EventStatus = 'open' | 'acknowledged' | 'resolved' | 'false_alarm';

export interface SafetyEvent {
  id: number;
  event_type: EventType;
  severity: Severity;
  title: string;
  description: string;
  camera_id: number | null;
  camera_name: string;
  zone_id: number | null;
  zone_name: string;
  worker_id: number | null;
  worker_name: string;
  track_id: number | null;
  confidence: number;
  bbox: number[] | null;
  details: Record<string, any> | null;
  snapshot_path: string | null;
  crop_path: string | null;
  status: EventStatus;
  notes: string;
  handled_by: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
  timestamp: string;
  notifications?: NotificationLog[];
}

export interface NotificationLog {
  id: number;
  event_id?: number | null;
  event_title?: string;
  severity?: Severity;
  channel: string;
  recipient: string;
  status: string;
  error: string;
  created_at: string;
}

export interface WorkerFace {
  id: number;
  quality: number;
}

export interface Worker {
  id: number;
  name: string;
  employee_code: string;
  department: string;
  phone: string;
  email: string;
  notes: string;
  is_active: boolean;
  created_at: string;
  faces: WorkerFace[];
  violations: number;
}

export interface Supervisor {
  id: number;
  name: string;
  title: string;
  phone: string;
  email: string;
  telegram_chat_id: string;
  whatsapp_apikey: string;
  channels: string[];
  receive_all: boolean;
  zone_ids: number[];
  camera_ids: number[];
  min_severity: Severity;
  event_types: string[];
  is_active: boolean;
}

export interface Counts {
  workers: number;
  compliant: number;
  violations: number;
  verifying: number;
}

export interface PPEItemState {
  worn: boolean | null;
  bbox?: number[];
  conf?: number;
  positive?: boolean;
}

export interface LiveWorker {
  id: number;
  bbox: number[];
  status: 'compliant' | 'verifying' | 'helmet_missing' | 'vest_missing' | 'violation' | 'not_required';
  missing: string[];
  enforced: boolean;
  name: string;
  worker_id: number | null;
  face_bbox: number[] | null;
  zones: string[];
  posture: string | null;
  fallen: boolean;
  helmet: PPEItemState;
  vest: PPEItemState;
  keypoints: number[][] | null;
}

export interface LiveObstacle {
  label: string;
  bbox: number[];
  zone: string;
  seconds: number;
  conf: number;
}

export interface FrameMeta {
  camera_id: number;
  camera_name: string;
  ts: number;
  frame_w: number;
  frame_h: number;
  fps: number;
  latency_ms: number;
  timings?: Record<string, number>;
  workers: LiveWorker[];
  obstacles: LiveObstacle[];
  zones: { id: number; name: string; type: ZoneType; color: string; points: Point[] }[];
  counts: Partial<Counts>;
  notice?: string;
}

export interface LiveNotification {
  type: 'notification';
  event_id?: number;
  event_type: string;
  severity: Severity;
  title: string;
  message: string;
  camera_name?: string;
  zone_name?: string;
  worker_name?: string;
  snapshot?: string | null;
  supervisors?: string[];
  timestamp: string;
}

export interface SystemStatus {
  version: string;
  uptime_seconds: number;
  model_status: 'not_loaded' | 'loading' | 'ready' | 'error';
  model_error: string;
  models: Record<string, { file: string; imgsz: number; backend: string; device: string }>;
  ppe_model: boolean;
  object_model: boolean;
  face_engine: { available: boolean; embeddings: number };
  cpu_percent: number;
  memory_percent: number;
  process_memory_mb: number;
  cpu_count: number;
  running_cameras: number;
  cameras_live: Record<string, CameraLive>;
  counts: { cameras: number; zones: number; workers: number; supervisors: number; open_events: number };
  performance_mode: string;
}
