# Model Directory Catalog

Point it at a folder. Scan it. Browse your 3D models visually.

A local, read-only catalog for model collections, duplicates, variants, and preview images. No account, Meshy connection, database, or cloud upload is required. Each file path gets its own card—even when two files have identical contents.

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
5. Search, filter by format or folder, open a model to rotate it, or download its original file.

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
- Search, folder-prefix and format filters, and paginated model and preview-image tabs.
- Automatic 3D thumbnails for visible supported model files up to 32 MB.
- Nearby preview images matched by filename or standard `preview`, `thumbnail`, and `cover` names.
- Meshy-style `metadata.json` names/IDs and `result__previewUrl.png`, including metadata inherited from nearby ancestor folders.
- Rescanning to discover added files or forget removed files. It does not move, rename, repair, deduplicate, or delete originals.
- Original-file downloads with HTTP Range support.

The viewer runs entirely in your browser. Models do not leave the computer/network running the app. Scans and generated thumbnails are kept in memory, not written into your model directories. Rescan on restart, or pass the directory path on the command line to open the same folder.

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

The host computer and catalog process must stay running. Folder selection is available only from the host's localhost page. Other home-network devices can view, download, and rescan the already selected folder. This app has no internet-facing login and is intended for localhost or trusted home Wi-Fi; do not forward its port to the internet or expose it through a public proxy.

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

Open `http://YOUR-SERVERS-PRIVATE-IP:8068`. The model directory is mounted **read-only** at `/models`. Folder selection is locked in this mode: change the mount and recreate the container to browse a different root. **Scan again** still works. The container runs as non-root user `10001`; its mounted directory must be readable by that user. On Unraid, use the same port and read-only path mapping when creating a container from this source.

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
