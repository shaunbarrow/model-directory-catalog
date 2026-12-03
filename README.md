# Model Directory Catalog

Point it at a folder. Scan it. Browse your 3D models visually.

A local catalog with optional recoverable Trash for model collections, duplicates, variants, and preview images. No account, Meshy connection, database, or cloud upload is required. Each file path gets its own card—even when two files have identical contents.

## Download and start

**Easiest:** download the **ready-to-run ZIP** from [Releases](https://github.com/shaunbarrow/model-directory-catalog/releases/latest). It includes the built 3D viewer. The green GitHub **Code → Download ZIP** button downloads development source, which needs the build step below.

You need **Python 3.9 or later**, available from [python.org](https://www.python.org/downloads/). No Python packages need to be installed.

1. Extract the release ZIP.
2. Start the app:
   - **Windows:** double-click `Start-Windows.bat`.
   - **Mac:** open `Start-Mac.command`, or run `python3 catalog.py` in Terminal.
   - **Linux:** run `./start-linux.sh` or `python3 catalog.py`.
3. Your browser opens at `http://127.0.0.1:8068`.
4. Click **Choose directory**, browse or paste a path, then click **Scan this directory**.
5. Browse categories, sort, search, or open a model and choose **View in 3D**. On the host Mac, use **Open in Bambu Studio** to hand the original file to your slicer.
6. Use **Find duplicates** to compare same names/prompts, similar previews, or exact file copies.
7. To clean up, tap **Select**, choose model files, then **Move to Trash**. Review the exact paths and confirm. Use **Trash → Restore selected** to undo.

Keep the terminal window open while browsing. Press **Ctrl+C** to stop. On macOS, if opening a downloaded command file is restricted, the Terminal command above runs the same app; no security setting needs to be disabled.

Try the original synthetic sample collection:

```sh
python3 catalog.py --demo
```

Open a specific folder immediately:

```sh
python3 catalog.py "/path/to/models"
```

Windows example:

```powershell
py -3 catalog.py "C:\Models"
```

## What it shows

- Recursive model discovery, including all copies, variants, and hidden model files.
- One entry per path, with filename, relative folder, format, size, modified date, and available source ID.
- Binary STL triangle counts, and interactive geometry bounds and triangle counts when a model loads.
- Search (including prompts), folder-prefix and format filters, category chips, name/date sorting, and paginated model and preview-image tabs.
- Duplicate review by normalized names/prompts, similar preview images, and matching SHA-256 file contents. Nothing is automatically removed.
- Single or multiple model-file selection (up to 100), an exact-path confirmation, recoverable local Trash and Restore.
- Automatic 3D thumbnails for visible supported model files up to 32 MB.
- Nearby preview images matched by filename or standard `preview`, `thumbnail`, and `cover` names.
- Meshy-style `metadata.json` names/IDs and `result__previewUrl.png`, including metadata inherited from nearby ancestor folders.
- Rescanning to discover added files or forget removed files. Browsing and rescanning never change originals. Only a confirmed Trash or Restore action moves selected model files.
- Original-file downloads with HTTP Range support.

The viewer runs entirely in your browser. Models do not leave the computer/network running the app. Scans, duplicate-review results and generated thumbnails are kept in memory. Confirmed Trash moves are the only app writes to your model directory. Rescan on restart, or pass the directory path on the command line to open the same folder.

## Browse and compare

Categories use model names, filenames and available prompts. A design can belong to multiple categories; these are search aids, not AI recognition of the geometry. Names such as “Dragon Pot design” and “Dragon Pot designs” group together after generic words are removed.

**Find duplicates** offers three review modes:

- **Same names / prompts:** normalized labels suggest related variants. Matching labels do not prove matching geometry.
- **Similar appearance → Analyze previews:** compares available nearby images locally in the browser with a 64-bit image signature and aspect ratio. At most 5,000 model previews are analyzed per run; missing, blank or unreadable images are reported as skipped. Images with different camera angles or backgrounds may not match, and different shapes can look alike. This does not compare 3D geometry. Group suggestions require every member to resemble the others.
- **Exact file copies → Check file contents:** reads matching-size, same-format candidates and compares SHA-256 hashes. This verifies identical file bytes, not geometrically equivalent models saved differently. Changed or unreadable files are skipped and reported.

The selected category, search, format and folder filters apply to review results too. Group labels appear on cards; every copy retains its own path and ID. Review results reset on a new scan. You choose what to keep.

## Open directly in Bambu Studio on a Mac

When the catalog runs on the same Mac as an installed `/Applications/BambuStudio.app` (or `~/Applications/BambuStudio.app`), open the catalog at its **localhost** address. A supported model's detail panel includes **Open in Bambu Studio**. The app hands the existing local file to Studio in a separate instance, preserving the project already open in the original instance. It never sends slicing or print commands.

The direct handoff accepts scanned STL, 3MF, OBJ, STEP/STP and AMF files. Changed, missing, symlinked, trashed or unindexed paths are rejected. Studio itself decides which content it can import and may show import/setup dialogs. You must review your printer and settings before choosing to print. The button is hidden for other formats, other operating systems, Docker hosts without Studio, and clients browsing from a different computer or iPad. Downloads still work everywhere.

For an archive catalog hosted on a separate server, a Mac can optionally install the included local URL launcher:

```sh
python3 -B scripts/install_mac_launcher.py --root "/path/to/mounted/raw-archive"
```

This option is specifically for raw archives containing `visual-catalog/ipad-catalog.json`, UUID model folders, and relative `stlFile` inventory paths. It builds `~/Applications/Model Catalog Launcher.app` using macOS's built-in tools, registers `modelcatalog://bambu/MODEL-UUID`, and stores the chosen root inside the local app. Keep the app in that location and the model share mounted. Install once on each Mac; if the destination exists, choose a new location with `--destination` instead of overwriting it.

A server catalog can then offer a link such as `modelcatalog://bambu/00000000-0000-0000-0000-000000000001`, using an actual model ID from that archive. The Mac's browser may ask to open **Model Catalog Launcher** the first time. The launcher resolves only known IDs to existing STLs inside its configured archive. It never accepts arbitrary paths, shell commands, remote download URLs or print actions. A missing mount or trashed STL produces an error. This does not launch Studio on a remote Mac from an iPad.

Bambu's own web URL handlers have documented platform differences and restrictions on remote STL imports, so the catalog uses the local original-file handoff instead: [STL URL-handler issue](https://github.com/bambulab/BambuStudio/issues/11422), [Mac URL-handler issue](https://github.com/bambulab/BambuStudio/issues/9543).

## Recoverable local Trash

Select model files individually or use **Select all shown** (up to 100 total). **Move to Trash** first shows the exact filenames, paths and IDs. Cancel makes no changes. Confirm moves only those model files into `.model-catalog-trash` inside the selected directory. Shared previews, textures, metadata and other files stay in place. This file-based behavior works with arbitrary model folders, including folders holding several variants or formats; it never assumes a whole folder belongs to one model. Cloud accounts, including Meshy, are never contacted.

**Trash** lists recoverable files for the currently chosen directory. Select files, choose **Restore selected**, review and confirm. Originals return to the same paths. A conflicting existing path blocks restoration and is never overwritten. Trash survives an app restart and is excluded from all scans. Keep the `.model-catalog-trash` folder with its directory; moving or manually editing it may prevent automatic recovery. The app has no permanent-delete or empty-Trash action. Trashed files still occupy disk space until you manage them outside the app.

Moves use same-volume hard links plus removal of the original directory entry, preserving file bytes and refusing to replace destinations. The filesystem must support hard links (for example, APFS, NTFS or ext4) and the app must have write permission. Cross-volume moves or unsupported/read-only filesystems fail explicitly with the original retained. Partial batches report each failure; successfully moved files remain recoverable. A filesystem crash can leave both names present; restore then reports the path conflict rather than overwriting it.

To disable file moves entirely, start with `--read-only`. Home Wi-Fi clients can use Trash when enabled, with the same review and confirmation steps. Only run LAN mode on a trusted home network.

## Formats

| Format | Catalog/download | Interactive preview |
| --- | --- | --- |
| STL, OBJ, GLB, glTF, 3MF, PLY, FBX | Yes | Yes, subject to loader/browser limits |
| Meshy, Blender, STEP/STP, IGES/IGS, 3DS, DAE, USD/USDZ, AMF | Yes | Nearby image when available; open geometry in its original application |
| PNG, JPG/JPEG, WebP, GIF, AVIF | Preview-image tab | Image display; browser format support applies |

OBJ preview shows geometry without loading MTL materials. glTF can load local `.bin` and supported texture sidecars inside the scanned root. Internet URLs and resources outside that root are blocked. Draco/Meshopt-compressed glTF, specialized FBX/3MF features, encrypted files, and other unsupported assets may need their original 3D application. Unsupported or failed previews remain cataloged and downloadable.

Manual 3D previews are limited to 256 MB per file; expanded 3MF contents are also limited to 256 MB. Large or complex models can still exceed a browser/device's memory. STL does not encode measurement units: displayed bounds are model units, not assumed millimeters. Rotation and wireframe controls affect display only.

Symbolic-link files and directories are skipped to avoid loops and paths outside the chosen directory. Hard links and ordinary copies remain separate entries. Scans above 250,000 visited files stop with an explicit message rather than silently claiming completeness. Read failures appear in **Scan details**.

## View from an iPad on home Wi-Fi

Start on the computer that can access your model folder:

```sh
python3 catalog.py "/path/to/models" --host 0.0.0.0
```

On the iPad, open Safari to `http://YOUR-COMPUTERS-PRIVATE-IP:8068`. Use Safari's **Share → Add to Home Screen** if desired. Allow the app through the host computer's firewall for your private/home network if needed.

The host computer and catalog process must stay running. Folder selection is available only from the host's localhost page. Other home-network devices can browse, review duplicates, view 3D, download and rescan the chosen folder. Unless started with `--read-only`, they can also confirm recoverable Trash and Restore actions. This app has no internet-facing login and is intended for localhost or trusted home Wi-Fi; do not forward its port to the internet or expose it through a public proxy.

## Docker / Unraid

Docker builds the viewer automatically; the host does not need Python or Node.

Set `MODEL_DIRECTORY` to an **existing** readable model folder and run Compose:

```sh
MODEL_DIRECTORY="/path/to/models" docker compose up -d --build
```

PowerShell:

```powershell
$env:MODEL_DIRECTORY = "C:\Models"
docker compose up -d --build
```

Open `http://YOUR-SERVERS-PRIVATE-IP:8068`. The model directory is mounted **read-only** at `/models`. Folder selection is locked in this mode: change the mount and recreate the container to browse a different root. **Scan again** still works. The container runs as non-root user `10001`; its mounted directory must be readable by that user. This default also starts the app with `--read-only`, hiding file-move controls. On Unraid, use the same port and read-only path mapping for browse-only use.

For recoverable Trash in Docker, explicitly use the writable model-directory override:

```sh
MODEL_DIRECTORY="/path/to/models" docker compose -f compose.yaml -f compose.trash.yaml up -d --build
```

The override enables writes only to the selected model mount and removes the app's `--read-only` option. The rest of the container stays read-only. Its user `10001` needs write permission on the model folder. Back up your collection as usual; Trash is recovery from a chosen move, not a backup against disk loss.

The Docker configuration is supplied for self-hosting; the Python app, scanner, browser viewer, and release ZIP have automated checks. A particular Docker host's storage permissions and networking still need to be checked on that host.

## Build from source

Python 3.9+ runs the app. Node 22+ is needed only to build the viewer:

```sh
npm ci --ignore-scripts
npm run build
python3 catalog.py --demo
```

All viewer dependencies are bundled locally; the running app does not download scripts from a CDN.

Checks:

```sh
npm run check
python3 -B -m unittest discover -s tests -v
```

Create the distributable ZIP (after building):

```sh
python3 -B scripts/package_release.py
```

The packager uses an explicit source-file list and creates a fresh synthetic demo in a temporary directory. It never includes the scanned folder, an in-memory catalog, private settings, a local model collection, or arbitrary files copied into the demo directory. `SHA256SUMS.txt` accompanies the ZIP.

GitHub Actions runs tests on Linux, Windows, and macOS. Publishing a version tag creates a release ZIP with the built viewer automatically.

## License and privacy

MIT licensed. Three.js and fflate notices are included in `THIRD_PARTY_NOTICES.txt` and the built viewer's legal-notice file. The public project contains application code and generated example geometry only. No user catalog, real models, home-network addresses, credentials, telemetry, or cloud upload code is included.
