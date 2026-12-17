# Data lifecycle and garbage collection

## Contents

- [Principles](#principles)
- [References without a stored refcount](#references-without-a-stored-refcount)
- [Planned garbage collection](#planned-garbage-collection)
- [Backup and restore](#backup-and-restore-local-library-only)

This document defines resource ownership and lifecycle rules for the paper library. It describes
**design principles, not an implemented automatic deletion command**.

---

## Principles

1. **Separate paper records from source relationships.** `papers` stores metadata, scores, and
   file paths; `track_hits` and `zotero_links` store relationships with independent lifecycles.
2. **Separate database records from file assets.** Deleting a `papers` row and deleting its PDF or
   extracted text is not atomic. Produce a reviewable list before deletion; preserve recoverable
   state if deletion fails.
3. **Require explicit authorization.** A future garbage collector should only report candidates
   by default and require an explicit confirmation before deleting files.

---

## References without a stored refcount

One paper can have several distinct reasons to be kept:

| Reference | Meaning |
| --- | --- |
| `track_hits` | Hit from a subscribed topic |
| `manual_pin` | User-selected retention (planned field) |
| `zotero_links` | Record already synced to Zotero |
| File assets | Downloaded PDF or extracted text |

Count relationships when needed rather than maintaining a `refcount` column on `papers`:

```sql
SELECT COUNT(*) FROM track_hits WHERE paper_key = ?;
```

A stored counter would need updating for every relationship change and could drift out of sync.

---

## Planned garbage collection

The following commands are **design sketches, not available CLI commands**:

```bash
rader gc --dry-run              # List candidates without deleting.
rader gc --older-than 90d --yes # Require explicit confirmation before deletion.
```

| Layer | Target | Risk |
| --- | --- | --- |
| Metadata GC | Unneeded `papers` rows | Medium |
| File GC | PDFs, text, and attachments | High |

The planned order is: determine candidates → produce a manifest → delete files → remove database
rows. Whether `zotero_links` prevents deletion must be defined by the retention policy; syncing
alone should not silently mean permanent retention.

---

## Backup and restore (local library only)

```bash
rader backup /path/to/new-backup
rader restore /path/to/new-backup /path/to/new-library
```

Both destinations must be absent and their parent directories must exist. Stop older
Paper Rader processes, direct SQLite writers and other tools that edit the library. Use
an exclusively controlled local destination parent, not a concurrently modified directory
or a network/cloud-sync filesystem. The CLI and desktop search of this version cooperate
through a SQLite gate; competing operations fail with a busy error. The gate is not a
lock on arbitrary third-party SQL or filesystem writes. Do not remove the gate file.

The bundle contains the existing `library.db` and/or `track.db`, referenced files under
`pdfs/`, and a versioned SHA-256 manifest. SQLite online backup includes committed WAL
contents. Relative source asset paths are interpreted as the original CLI interpreted them
(relative to its working directory); run backup from that directory. External, missing,
linked, or nonportable asset paths fail closed. Restore verifies the bundle and publishes a
new library with rebased absolute paths. Set `PAPERRADER_LIBRARY` to the new directory
only after checking the restored contents. No in-place restore is provided.

This is not a backup of `.env`, API keys, vault files, reports, unreferenced files or
remote Zotero contents. A manifest detects accidental corruption, not an attacker who
can rewrite both the bundle and its hashes; restore only your own trusted backups.

If a writing command is interrupted by an exception or process crash, a persistent
`.write-in-progress` marker may remain. Backup refuses this library. Stop all writers,
inspect both databases (`PRAGMA integrity_check` and `PRAGMA foreign_key_check`), check
paper references and PDF/text contents, and reconcile the interrupted operation from
known-good records. Only after manual recovery and verification should the operator
remove that marker; otherwise restore a known-good backup to a different directory.
There is no automatic repair or guarantee of power-loss durability, nor does the marker
detect an uncoordinated writer or every error handled inside a command. A killed backup
may leave a hidden `.rader-stage-*` directory in the destination parent; inspect and remove
only abandoned staging directories after stopping backup/restore processes.

Garbage collection remains unimplemented and is not part of these commands.
