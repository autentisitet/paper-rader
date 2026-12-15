# Data lifecycle and garbage collection

## Contents

- [Principles](#principles)
- [References without a stored refcount](#references-without-a-stored-refcount)
- [Planned garbage collection](#planned-garbage-collection)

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
