import type { SharedProjectContext, VersionSnapshot } from '../types/briefready';

const LS_PROJECTS_KEY = 'briefready.projects.v1';
const LS_ACTIVE_ID_KEY = 'briefready.active_project_id.v1';
const IDB_NAME = 'briefready_snapshots_db';
const IDB_STORE = 'snapshots';

export function loadProjectsFromLocalStorage(): SharedProjectContext[] {
  try {
    const raw = window.localStorage.getItem(LS_PROJECTS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveProjectsToLocalStorage(projects: SharedProjectContext[]): void {
  try {
    window.localStorage.setItem(LS_PROJECTS_KEY, JSON.stringify(projects));
  } catch {
    // Ignore storage quota errors gracefully
  }
}

export function loadActiveProjectId(): string | null {
  try {
    return window.localStorage.getItem(LS_ACTIVE_ID_KEY);
  } catch {
    return null;
  }
}

export function saveActiveProjectId(id: string | null): void {
  try {
    if (id) window.localStorage.setItem(LS_ACTIVE_ID_KEY, id);
    else window.localStorage.removeItem(LS_ACTIVE_ID_KEY);
  } catch {
    // Ignore storage errors
  }
}

function openSnapshotDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof window === 'undefined' || !('indexedDB' in window)) {
      reject(new Error('IndexedDB not available'));
      return;
    }
    const req = window.indexedDB.open(IDB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(IDB_STORE)) {
        db.createObjectStore(IDB_STORE, { keyPath: 'key' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function persistSnapshotsToIndexedDB(
  projectId: string,
  snapshots: VersionSnapshot[]
): Promise<void> {
  try {
    const db = await openSnapshotDb();
    const tx = db.transaction(IDB_STORE, 'readwrite');
    const store = tx.objectStore(IDB_STORE);
    for (const snap of snapshots) {
      const suffix =
        snap.snapshot_id?.trim() || `v${snap.version}-${snap.timestamp}`;
      store.put({
        key: `${projectId}::${suffix}`,
        projectId,
        version: snap.version,
        snapshot: snap,
      });
    }
    db.close();
  } catch {
    // IndexedDB is optional/fallback-safe (e.g. jsdom test environment)
  }
}

export async function deleteProjectSnapshotsFromIndexedDB(projectId: string): Promise<void> {
  try {
    const db = await openSnapshotDb();
    const tx = db.transaction(IDB_STORE, 'readwrite');
    const store = tx.objectStore(IDB_STORE);
    const req = store.getAllKeys();
    req.onsuccess = () => {
      for (const key of req.result) {
        if (typeof key === 'string' && key.startsWith(`${projectId}::`)) {
          store.delete(key);
        }
      }
      db.close();
    };
    req.onerror = () => db.close();
  } catch {
    // IndexedDB is optional/fallback-safe
  }
}
