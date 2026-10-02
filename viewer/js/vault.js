/**
 * Unlocking an encrypted city, in the browser, with WebCrypto.
 *
 * A locked city is not a broken city: the geometry is plaintext, so the skyline
 * renders exactly as it does unlocked. Only the labels are missing, and the
 * locked city fills them with deterministic procedural addresses derived from
 * the manifest salt -- which needs no passphrase, because it is not a secret.
 *
 * Parameter handling matches `analyzer/crypto.py` exactly: PBKDF2-HMAC-SHA256
 * over the manifest salt, AES-256-GCM with a fresh 96-bit IV per record, and the
 * 16-byte tag appended to the ciphertext, which is the layout WebCrypto expects.
 */

const FRAME_MAGIC = 'ZIONENC1';

const STREETS = [
  'Kessler', 'Rowan', 'Amber', 'Beacon', 'Cobalt', 'Dover', 'Ellery', 'Fenwick',
  'Garland', 'Haven', 'Ivory', 'Juniper', 'Kingsway', 'Lantern', 'Marlow',
  'Noble', 'Orchard', 'Pemberton', 'Quarry', 'Rosemont', 'Sable', 'Thistle',
  'Umber', 'Vesper', 'Willow', 'Xenia', 'Yarrow', 'Zephyr', 'Alder', 'Bramble',
];

const KINDS = ['Row', 'Street', 'Avenue', 'Lane', 'Court', 'Way', 'Terrace', 'Walk'];

function base64ToBytes(text) {
  const binary = atob(text);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

/**
 * Deterministic address for a locked building.
 *
 * Uses HMAC-SHA256 keyed by the (public) manifest salt so the same building
 * always gets the same address across reloads, without revealing anything.
 */
export async function proceduralAddress(buildingId, saltBytes) {
  const key = await crypto.subtle.importKey(
    'raw',
    saltBytes,
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign']
  );
  const message = new TextEncoder().encode(`zion-building-${buildingId}`);
  const mac = new Uint8Array(await crypto.subtle.sign('HMAC', key, message));
  const view = new DataView(mac.buffer);
  const number = 1 + (view.getUint32(0) % 240);
  const street = STREETS[mac[4] % STREETS.length];
  const kind = KINDS[mac[5] % KINDS.length];
  return `${number} ${street} ${kind}`;
}

export function isEncryptedFrame(buffer) {
  const bytes = new Uint8Array(buffer, 0, Math.min(8, buffer.byteLength));
  return new TextDecoder().decode(bytes) === FRAME_MAGIC;
}

/**
 * What a locked city is, in words, derived from the manifest.
 *
 * The unlock panel said one thing before this: that the city is "AES-256-GCM
 * encrypted", which is true of `f/*` and `strings.bin` and false of everything
 * else. A locked city is a *complete* city whose names have been replaced --
 * `city.json`, `d/*.json` and `index.json` are written in plaintext and are not
 * covered by the passphrase or by the AEAD tag at all, so anyone holding the
 * directory can read every building's position, footprint, floor count, health
 * signals and folder grade without the passphrase, and can also alter them
 * without the tag noticing. The lock is a privacy control over names. It is not
 * confidentiality for the shape of the repository, and it is not tamper
 * evidence, and a panel that says "encrypted" and stops leaves the reader
 * assuming both.
 *
 * Nothing here changes the crypto, and every fact is read from
 * `manifest.crypto`, which the emitter wrote from
 * `analyzer/crypto.py::prepare`. So the panel cannot claim a scope the city does
 * not have: if the emitter ever encrypts `d/*.json` too, this list changes with
 * it. Exported apart from the renderer so the values can be asserted without a
 * DOM and so the copy has exactly one source.
 */
export function vaultDisclosure(manifest) {
  const meta = (manifest && manifest.crypto) || null;
  if (!meta) return null;
  return {
    scope: (meta.scope || []).slice(),
    backend: meta.backend || '',
    // Read as the emitter wrote them, so the panel cannot drift from the
    // parameters this city was actually built with.
    cipher: meta.cipher || '',
    kdf: meta.kdf || '',
    iterations: Number(meta.iterations) || 0,
    keyBits: Number(meta.keyBits) || 0,
    ivBytes: Number(meta.ivBytes) || 0,
    tagBytes: Number(meta.tagBytes) || 0,
    aad: meta.aad || '',
  };
}

/** One `<p>`, with an optional `<code>` in front of it. */
function para(text, code) {
  const p = document.createElement('p');
  if (code) {
    const el = document.createElement('code');
    el.textContent = code;
    p.append(el, ' — ');
  }
  p.append(document.createTextNode(text));
  return p;
}

/** A `<ul>` of things that are, or are not, true while the city is locked. */
function list(items) {
  const ul = document.createElement('ul');
  for (const item of items) {
    const li = document.createElement('li');
    li.textContent = item;
    ul.append(li);
  }
  return ul;
}

/**
 * Say it in the panel that asks for the passphrase.
 *
 * Mounted from here rather than written into `index.html`, because the copy has
 * to read `manifest.crypto` to stay true and `index.html` is not this file's to
 * change. Idempotent, because `viewer/js/detail.js` also constructs a `Vault`
 * for the inspector's own unlock form and the second one must not say everything
 * twice. A city with no crypto block gets nothing, because a plain city has
 * nothing to disclose.
 *
 * A `<details>`, not an open block. Measured in the built viewer, the full text
 * is about forty rendered lines and the panel is bounded, so a reader was left
 * scrolling to find the passphrase field -- the honesty displaced the thing it
 * was about. Collapsed, the headline is the only thing on screen and the form is
 * right under it; expanded, the whole account is one click away, and
 * `<summary>` carries the claim in a place a reader can find without hunting.
 */
export function renderVaultDisclosure(manifest) {
  const facts = vaultDisclosure(manifest);
  const panel = document.getElementById('vault');
  if (!facts || !panel || panel.querySelector('.vault-truth')) return facts;
  const box = document.createElement('details');
  box.className = 'vault-truth';
  const summary = document.createElement('summary');
  summary.textContent = 'What the lock hides, and what it does not';
  box.append(summary);

  box.append(para(
    'Unlocking puts the labels back. It does not unlock a different city: the geometry, ' +
    'the layout, the counts, the grades and the history are the same objects before and ' +
    'after, and they are the same bytes on disk either way.'
  ));

  box.append(para(
    'The passphrase reaches these and nothing else — every name, path, author, owner, ' +
    'commit message and line of source that is in them:'
  ));
  box.append(list(facts.scope));

  box.append(para(
    'Everything else in the directory is written in plaintext and is covered by neither ' +
    'the passphrase nor the encryption tag: city.json, the per-district d/*.json, and ' +
    'index.json. Anyone holding a copy of a locked city can read them, and can change ' +
    'them without the tag noticing. The lock is a privacy control over names; it is not ' +
    'confidentiality for the shape of the repository, and it is not tamper evidence.'
  ));

  box.append(para('So while the city is locked, all of this is readable and correct:'));
  box.append(list([
    'the skyline: every building\'s position, footprint, height and number of floors',
    'the layout: every folder, how many files and logical lines it holds, and where it sits on the ground',
    'the health of every file, and every folder\'s grade and the signals that cost it points',
    'the dependency graph, the clone groups, the census, and the list of top risks',
    'the history: which windows are lit, and how much moved in each',
  ]));

  box.append(para('And none of this is, until the passphrase arrives:'));
  box.append(list([
    'any name or path — the buildings carry procedural addresses like "b17" instead',
    'any author, owner or commit message',
    'any line of source',
  ]));

  if (facts.backend) {
    box.append(para(
      `Which encryption backend produced this city is announced in plaintext in city.json ` +
      `("${facts.backend}"), so the implementation is public even when the repository is not.`
    ));
  }

  box.append(para(
    'A wrong passphrase is not reported as a wrong passphrase. Key derivation accepts ' +
    'anything you type, and the first record then fails its authentication tag, so the ' +
    'error names a tag or a frame rather than the passphrase. Nothing is written, nothing ' +
    'is damaged and nothing is lost — the city is exactly as it was and you can try again. ' +
    'The consequence worth knowing is that a wrong passphrase and a damaged city file ' +
    'produce the same error, so if the city is intact, a passphrase that does not work ' +
    'is a passphrase that is not the one.'
  ));

  if (facts.iterations) {
    const params = document.createElement('p');
    params.className = 'hint';
    params.textContent =
      `${facts.kdf} at ${facts.iterations.toLocaleString()} iterations, ` +
      `${facts.cipher}, a fresh ${facts.ivBytes * 8 || 96}-bit IV per record, a ` +
      `${facts.tagBytes * 8 || 128}-bit tag appended to each record and the ${facts.aad} ` +
      'as additional data. The key comes from the passphrase and the manifest\'s public ' +
      'salt, which is not a secret — which is why the address a locked building is given ' +
      'is the same on every reload.';
    box.append(params);
  }

  // Before the form, so the summary is read before anything is typed into it.
  const form = document.getElementById('vault-form');
  panel.insertBefore(box, form || null);
  return facts;
}

export class Vault {
  constructor(manifest) {
    this.manifest = manifest;
    this.crypto = (manifest && manifest.crypto) || null;
    this.key = null;
    this.saltBytes = this.crypto ? base64ToBytes(this.crypto.salt) : null;
    this._addressCache = new Map();
    // The truth about the lock, told in the panel that asks for it. Not finding a
    // panel is not a failure: the inspector's `Vault` is built for its own
    // unlock form and has no panel to tell.
    renderVaultDisclosure(manifest);
  }

  get locked() {
    return Boolean(this.crypto) && this.key === null;
  }

  get encrypted() {
    return Boolean(this.crypto);
  }

  async unlock(passphrase) {
    if (!this.crypto) return false;
    const encoder = new TextEncoder();
    const material = await crypto.subtle.importKey(
      'raw',
      encoder.encode(passphrase),
      'PBKDF2',
      false,
      ['deriveKey']
    );
    this.key = await crypto.subtle.deriveKey(
      {
        name: 'PBKDF2',
        salt: this.saltBytes,
        iterations: this.crypto.iterations,
        hash: 'SHA-256',
      },
      material,
      { name: 'AES-GCM', length: this.crypto.keyBits || 256 },
      false,
      ['decrypt']
    );
    return true;
  }

  lock() {
    this.key = null;
  }

  /**
   * Install an already-derived AES key, skipping PBKDF2.
   *
   * Used by headless verification: Chrome's virtual clock never lets a
   * 310,000-iteration PBKDF2 promise settle, so the *decryption* path (frame
   * parsing, additional data, tag verification, string decoding, unlock in
   * place) is exercised with a key derived outside the browser. PBKDF2 itself is
   * verified against the manifest parameters separately. The user-facing flow
   * always goes through `unlock()`.
   */
  async useRawKey(rawBytes) {
    this.key = await crypto.subtle.importKey(
      'raw',
      rawBytes,
      { name: 'AES-GCM' },
      false,
      ['decrypt']
    );
    return true;
  }

  /** Decrypt one framed record. Throws if the tag does not verify. */
  async decryptFrame(buffer, recordId) {
    if (!this.key) throw new Error('locked');
    const bytes = new Uint8Array(buffer);
    const magic = new TextDecoder().decode(bytes.subarray(0, 8));
    if (magic !== FRAME_MAGIC) {
      throw new Error(`not an encrypted record (found "${magic}")`);
    }
    const iv = bytes.subarray(8, 8 + 12);
    const body = bytes.subarray(20); // ciphertext || tag, as WebCrypto wants
    let plain;
    try {
      plain = await crypto.subtle.decrypt(
        {
          name: 'AES-GCM',
          iv,
          additionalData: new TextEncoder().encode(recordId),
          tagLength: 128,
        },
        this.key,
        body
      );
    } catch (error) {
      // Chrome rejects a wrong key with a bare `OperationError` whose `message`
      // is the empty string, so a caller that prints `error.message` -- and
      // `viewer/js/main.js::attemptUnlock` does -- tells the reader
      // "Could not unlock: ." and no reason at all. WebCrypto cannot say which
      // of two things went wrong, and that is the point of an authentication
      // tag: a wrong key and a tampered record are indistinguishable by
      // construction. So the message names both candidates and says that nothing
      // was written, rather than inventing a cause.
      const named = new Error(
        `the authentication tag did not verify (${(error && error.name) || 'OperationError'}). ` +
        "Either the passphrase is not this city's, or the record is damaged. " +
        'Nothing has been written and nothing has been lost, so trying another passphrase ' +
        'is safe.',
        { cause: error }
      );
      throw named;
    }
    return plain;
  }

  async addressFor(buildingId) {
    if (this._addressCache.has(buildingId)) return this._addressCache.get(buildingId);
    const address = await proceduralAddress(buildingId, this.saltBytes);
    this._addressCache.set(buildingId, address);
    return address;
  }
}
