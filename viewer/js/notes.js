/**
 * The reader's own notes on buildings and folders: "split this before Q3",
 * "ask Ada", "this whole folder is a split candidate".
 *
 * Kept in this browser's localStorage, keyed by the city (its root folder name
 * and file count, both public in the manifest) and by what the note is about.
 * A FILE note is keyed by the file's *path*, not its building id -- ids are
 * reassigned when the repository changes, paths survive a rebuild. A FOLDER note
 * is keyed by the folder's path, so a note about `viewer/js` survives a new file
 * appearing inside it instead of following whichever building happened to be
 * first. A locked city has no paths to key by, so notes wait for the unlock.
 * Storage can be unavailable (a private window, blocked site data); every access
 * is guarded and the viewer simply works without notes.
 *
 * The store is a null-prototype object and every write goes through a key check,
 * because the keys arrive from outside: an imported file, or a localStorage
 * another page wrote. On a plain `{}` the key `__proto__` does not add a note, it
 * replaces the store's prototype, and the note then cannot be read back, listed
 * or exported -- a silent loss caused by data the reader never saw.
 *
 * Export/import is plain JSON, so notes can be handed to a colleague or kept
 * next to the repository.
 */

const PREFIX = 'zion-notes:';

// A repository-relative path never contains a NUL, so prefixing the folder
// scope with one cannot collide with a file key -- which is what keeps a v1
// store, where every key is a bare path, readable without a migration.
const FOLDER = '\u0000folder:';

/** A key is a non-empty string that is not one of the prototype names. */
function safeKey(key) {
  if (typeof key !== 'string' || !key) return false;
  return key !== '__proto__' && key !== 'constructor' && key !== 'prototype';
}

/** A path that names a file, and therefore a file-scoped key. */
function fileKey(path) {
  return safeKey(path) ? path : null;
}

/** A path that names a folder, and therefore a folder-scoped key. */
function folderKey(path) {
  if (typeof path !== 'string' || !path) return null;
  return FOLDER + path.replace(/\/+$/, '');
}

export class Notes {
  constructor(cityKey) {
    this.key = `${PREFIX}${cityKey}`;
    this.store = storage();
    this.items = Object.create(null);
    this.listeners = [];
    this._load();
  }

  get available() {
    return Boolean(this.store);
  }

  _load() {
    if (!this.store) return;
    // A fresh null-prototype object every time, whatever was on disk: a store
    // that arrived with a poisoned prototype is discarded, not repaired.
    this.items = Object.create(null);
    try {
      const raw = this.store.getItem(this.key);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== 'object') return;
      // v1 kept every note in one map keyed by path; v2 splits file notes from
      // folder notes so the two scopes can be told apart and exported.
      const groups = Number(parsed.version) >= 2
        ? [[parsed.notes, fileKey], [parsed.folders, folderKey]]
        : [[parsed.notes || parsed, fileKey]];
      for (const [group, toKey] of groups) {
        if (!group || typeof group !== 'object') continue;
        for (const [rawKey, item] of Object.entries(group)) {
          const key = toKey(rawKey);
          if (!key || !item || typeof item.text !== 'string' || !item.text.trim()) continue;
          this.items[key] = { text: item.text.trim(), at: typeof item.at === 'string' ? item.at : '' };
        }
      }
    } catch (error) {
      this.items = Object.create(null);
    }
  }

  _save() {
    if (!this.store) return false;
    try {
      this.store.setItem(this.key, JSON.stringify(this.exportData()));
    } catch (error) {
      return false;
    }
    for (const listener of this.listeners) listener();
    return true;
  }

  /** The store as two plain maps, ready to be written or printed. */
  exportData() {
    const notes = {};
    const folders = {};
    for (const [key, item] of Object.entries(this.items)) {
      if (key.startsWith(FOLDER)) folders[key.slice(FOLDER.length)] = { text: item.text, at: item.at };
      else notes[key] = { text: item.text, at: item.at };
    }
    return { format: 'zion-notes', version: 2, notes, folders };
  }

  onChange(listener) {
    this.listeners.push(listener);
  }

  /** A file's note, exactly as before: keyed by the file's path. */
  get(path) {
    const key = fileKey(path);
    const item = key ? this.items[key] : null;
    return item ? item.text : '';
  }

  set(path, text) {
    return this._set(fileKey(path), text);
  }

  /** A folder's note. Returns '' when the folder has none, as `get` does. */
  getFolder(path) {
    const key = folderKey(path);
    const item = key ? this.items[key] : null;
    return item ? item.text : '';
  }

  setFolder(path, text) {
    return this._set(folderKey(path), text);
  }

  /**
   * Whether a path names a folder inside another one, which is what the note
   * editor uses to say which folder a file's note will be filed under. A path
   * with no separator is at the repository root and belongs to no folder note.
   */
  folderOf(path) {
    if (typeof path !== 'string') return '';
    const cut = path.lastIndexOf('/');
    return cut > 0 ? path.slice(0, cut) : '';
  }

  _set(key, text) {
    if (!key) return false;
    const trimmed = String(text || '').trim();
    if (trimmed) this.items[key] = { text: trimmed, at: new Date().toISOString() };
    else delete this.items[key];
    return this._save();
  }

  /**
   * `[{path, kind, text, at}]`, newest first. `kind` is 'file' or 'folder':
   * a path is not enough to tell the reader which of the two they are looking
   * at, and the two must never be collapsed into one list where the same
   * string could appear twice.
   */
  all() {
    return Object.entries(this.items)
      .map(([key, item]) => (key.startsWith(FOLDER)
        ? { path: key.slice(FOLDER.length), kind: 'folder', text: item.text, at: item.at }
        : { path: key, kind: 'file', text: item.text, at: item.at }))
      .sort((a, b) => String(b.at).localeCompare(String(a.at)));
  }

  exportJson() {
    return JSON.stringify(this.exportData(), null, 2);
  }

  /**
   * Merge notes from an export; returns how many were added or replaced. A key
   * that is not usable as a key is dropped and counted nowhere, because storing
   * it is what poisoned the store in the first place.
   */
  importJson(text) {
    const data = JSON.parse(text);
    if (!data || data.format !== 'zion-notes') throw new Error('not a Zion notes export');
    const version = Number(data.version) || 1;
    const groups = version >= 2
      ? [[data.notes, fileKey], [data.folders, folderKey]]
      : [[data.notes || {}, fileKey]];
    if (!groups.some(([group]) => group && typeof group === 'object')) {
      throw new Error('not a Zion notes export');
    }
    let count = 0;
    for (const [group, toKey] of groups) {
      if (!group || typeof group !== 'object') continue;
      for (const [path, item] of Object.entries(group)) {
        const key = toKey(path);
        if (!key || !item || typeof item.text !== 'string' || !item.text.trim()) continue;
        this.items[key] = { text: item.text.trim(), at: item.at || new Date().toISOString() };
        count++;
      }
    }
    this._save();
    return count;
  }
}

function storage() {
  try {
    const store = window.localStorage;
    const probe = `${PREFIX}probe`;
    store.setItem(probe, '1');
    store.removeItem(probe);
    return store;
  } catch (error) {
    return null;
  }
}
