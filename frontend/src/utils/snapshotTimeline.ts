import type { SharedProjectContext, VersionSnapshot } from '../types/briefready';

function timestampValue(snapshot: VersionSnapshot): number {
  const parsed = Date.parse(snapshot.timestamp);
  return Number.isFinite(parsed) ? parsed : Number.MAX_SAFE_INTEGER;
}

export function getTimelineSnapshots(project: SharedProjectContext): VersionSnapshot[] {
  const byVersion = new Map<number, VersionSnapshot>();
  for (const snapshot of project.snapshots ?? []) {
    if (snapshot.project_id && snapshot.project_id !== project.project_id) continue;
    if (!project.is_demo && snapshot.trigger_action === 'SEED_DEMO_INIT') continue;

    const existing = byVersion.get(snapshot.version);
    if (!existing) {
      byVersion.set(snapshot.version, snapshot);
      continue;
    }
    if (timestampValue(snapshot) < timestampValue(existing)) {
      byVersion.set(snapshot.version, snapshot);
    }
  }

  return [...byVersion.values()].sort((a, b) => {
    if (a.version !== b.version) return a.version - b.version;
    return timestampValue(a) - timestampValue(b);
  });
}

export function getTimelineSnapshotKey(snapshot: VersionSnapshot): string {
  return snapshot.snapshot_id?.trim() || `snapshot-v${snapshot.version}`;
}
