# Zotero setup

## Contents

- [Install](#install)
- [Configure paperrader](#configure-paperrader)
- [Use](#use)

---

## Install

1. Install **Zotero 7+**:
   - Windows, macOS, or Linux: <https://www.zotero.org/download/>.
   - Linux Flatpak: `flatpak install flathub org.zotero.Zotero`.
   - Windows: `scoop bucket add extras && scoop install zotero` or
     `winget install DigitalScholar.Zotero`.
2. Keep the desktop application running to use the local read API at
   `http://127.0.0.1:23119/api`.
3. Zotero Connector is optional for manually capturing references in a browser.

---

## Configure paperrader

Set these values in the repository-root `.env` for **Web API writes**:

```bash
ZOTERO_API_KEY=your_key
ZOTERO_USER_ID=your_user_id   # Use ZOTERO_GROUP_ID instead for a group library.
```

Create the key in Zotero's [API key settings](https://www.zotero.org/settings/keys). Local
desktop reads do not need this key.

---

## Use

```bash
paperrader zotero status                # Check local and Web API configuration.
paperrader zotero search "transformer"  # Search the local Zotero library without a key.
paperrader zotero export all            # Export stored papers; match by DOI/arXiv ID.
paperrader track run --sync             # Track new papers and sync them to Zotero.
```

Sync uses per-topic collection paths (for example `PaperRadar/AI/LLM Agents`) and tags including
`paperrader`, `topic/<topic-id>`, and `source/<platform>`. Existing DOI/arXiv matches are reused;
open-access PDF links are stored as linked URL attachments, not uploaded PDF files. These exports
are currently CLI operations; the desktop Search preview does not sync to Zotero.
