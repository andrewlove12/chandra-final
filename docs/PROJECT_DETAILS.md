# Chandra Notebook OCR: Project Details

A technical description for reviewers. A short version for non-technical readers is in [EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md). User instructions are in the [README](../README.md); developer handoff notes are in [CLAUDE.md](../CLAUDE.md).

Last updated 2026-12-07 (installer version 1.0.3).

## 1. Purpose and requirements

The program converts scanned, handwritten lab-notebook PDFs into copies with a machine transcription drawn in red on each page, placed where the handwriting is.

Requirements that shaped the design:

1. **Privacy (hard requirement).** Notebook contents must never leave the computer. The only network use allowed is the one-time setup: downloading Python, packages and model weights. Processing must work, and be enforced to work, fully offline.
2. **Messy handwriting.** Accuracy on poor handwriting matters more than speed.
3. **Non-technical users.** One installer, one desktop app, no command line, no manual Python setup.
4. **Consumer hardware.** Must run on a single consumer graphics card (12–16 GB video memory), NVIDIA or AMD, on Windows.
5. **Supportability.** Users must be able to send logs that help diagnose problems without exposing notebook text.

## 2. How it works

```
Installer (Inno Setup, admin)
  ├─ installs VC++ runtimes (bundled)
  └─ runs setup.ps1 hidden, output shown in the installer window
        ├─ pinned uv (SHA-256 checked) → private pinned Python in the install folder
        ├─ PyTorch for the chosen GPU (CUDA 13.0 / ROCm / CPU) + requirements.txt
        └─ download_model.py → pinned model revisions into models\

Desktop app (gui.py, PySide6)
  └─ runs process_pdfs.py --progress-json as a child process, reads @@{json} progress events

process_pdfs.py (engine)
  1. start run log
  2. find PDFs
  3. orientation pre-pass (small ONNX model, CPU)
  4. pick usable GPUs, load Chandra OCR 2 from disk (offline, socket block on)
  5. per page: cached result, or render → OCR (with loop guard) → cache
  6. draw the red overlay, save the output PDF
```

### Components

| File | Role |
|---|---|
| `process_pdfs.py` | Engine. Forces Hugging Face offline mode and replaces Python's `socket` connect with a version that refuses every non-loopback address. Renders one page at a time, OCRs, caches, draws the overlay. |
| `repeat_guard.py` | Replaces the OCR library's generation loop. Every 64 tokens it checks for exact repetition (≥ 3000 chars) or low diversity (< 50% distinct 4-word sequences in the last 300 words). On a loop it stops and retries with light sampling (temperature 0.2, then 0.4); if all attempts loop it keeps the last one and flags the page. |
| `orientation.py` | 7 MB PaddleOCR page-orientation classifier (Apache-2.0) run on CPU with onnxruntime. Classifies each page in all four rotations and combines the votes; acts only at ≥ 80% confidence. |
| `gpu_select.py` | Lists GPUs in a separate process and hides unsupported ones (for example AMD integrated graphics) before PyTorch loads. On AMD, a visible integrated GPU makes every GPU fail. |
| `model_patches.py` | AMD only: replaces the vision encoder's 3D convolution with an exactly equivalent matrix multiply, working around an AMD MIOpen failure. |
| `quantization.py` | Optional int8 weight-only quantization (9.9 GB → 5.1 GB), written in plain PyTorch because torchao and bitsandbytes don't work on ROCm under Windows. |
| `run_log.py` | Copies all output to `logs\run-*.log` / `logs\gui-*.log` with timestamps; enables `faulthandler` for native crashes; keeps the last 30 logs. |
| `gui.py` | Desktop app: folders, options, start/cancel, overall and per-notebook progress, ETA, "pages to check" list, log view, open results/logs buttons. |
| `compare_runs.py` | Compares two output folders and prints numbers only (character/word similarity, box overlap, timings); writes an HTML diff for the user to open locally. |
| `setup.ps1`, `download_model.py`, `installer/chandra-ocr.iss` | Setup and installer (see section 4). |

About 2,100 lines of Python, plus about 660 lines of PowerShell and Inno Setup script.

### Overlay

Each OCR block comes with a bounding box. Text is drawn from the box's top-left corner, as large as fits (about 60% of box height per line), within 6–14 pt letter-page equivalents. If it doesn't fit at the minimum size, the box grows (down, then right, up, left) rather than shrinking text to unreadable sizes. Rotated PDF pages are handled through PyMuPDF's derotation matrix. Each page reports how many words were drawn and how many spilled past their box.

### Caching and resume

OCR results are cached per page in `<output>\.ocr_cache\`. A cache entry is reused only if the model revision, DPI, quantization and rotation all match and the page didn't hit the token cap. Cancelling and restarting continues where it left off; changing overlay code only needs a redraw, not a new OCR pass. The cache contains transcribed text and is as sensitive as the notebooks.

## 3. Privacy and security design

| Measure | Where |
|---|---|
| Model and orientation weights pinned to exact revisions and loaded only from the install folder | `model_config.py`, `download_model.py` |
| Hugging Face offline mode forced before any library import | `process_pdfs.py` |
| Outgoing network connections blocked in-process (only loopback allowed) | `process_pdfs.py` |
| GUI never touches notebook data itself; all processing happens in the engine, which has the block | `gui.py` |
| Logs and console output contain progress, timings, file names and errors, never transcribed text | `process_pdfs.py`, `run_log.py` |
| `.gitignore` excludes PDFs, images, caches and models so notebook data can't be committed | `.gitignore` |
| Setup downloads verified: uv by SHA-256, Python and packages from fixed versions/indexes, models by pinned commit | `setup.ps1` |

Limits a reviewer should know about:

- The network block is inside the Python process. It stops the program and its libraries from connecting out. It is not an OS firewall rule and doesn't protect against other software on the PC.
- PyPI packages are pinned by version range (`requirements.txt`), not by hash. A lock file with hashes would make setup reproducible and resistant to tampering.
- The installer and app are not code-signed.

## 4. Installation

- **Inno Setup 6** installer, runs as administrator, installs to `C:\Program Files\Chandra Notebook OCR`.
- Asks for the graphics card type (NVIDIA / AMD / Neither), pre-selecting the detected one. Silent installs: `/GPU=nvidia|amd|none`.
- Installs both bundled Microsoft VC++ runtimes (needed by DLLs in PyMuPDF, PyTorch and onnxruntime).
- Runs `setup.ps1` hidden, streaming its output into the installer window, with a progress bar driven by pip and model-download progress. Cancel works during this step; rerunning the installer continues where it stopped.
- `setup.ps1` downloads a pinned copy of uv, which installs an exact Python build (3.12.16 for AMD, 3.13.18 otherwise) into the install folder. It never uses or changes a Python already on the PC, and it clears the PC's own uv settings so they can't redirect files.
- PyTorch: CUDA 13.0 build (NVIDIA; RTX 50-series needs driver 580+), AMD's ROCm 7 build for Windows (RX 7000/9000), or the standard CPU build.
- Total download about 15 GB; installed size about 20 GB (models 9.9 GB, Python environment about 5.5 GB).
- Start menu and desktop shortcuts for all users; the logs folder is writable by normal users; uninstall removes everything setup downloaded.
- Each release build gets a new version number (`1.0.x`) and is published as `ChandraNotebookOCR-Setup-1.0.x.exe`.

## 5. Test results

Test machine: AMD Radeon RX 7600 XT 16 GB, 62 GB RAM, Windows 11, PyTorch 2.11 + ROCm 7.13.

| Test | Result |
|---|---|
| Public handwritten form sample (1 page), full precision | 327 s, 2,098 tokens |
| Same, int8 | 607 s; 99.07% word similarity to full precision; layout box overlap 0.98 |
| Real 8-page lab notebook, full precision | about 180–260 s per page (6–9 tokens/s) |
| Same, int8 | 1.6–1.8× slower; dropped about 15% of the words on one page; 4 of 8 pages identical. Full precision chosen as default. |
| Upside-down page in that notebook | Unrotated: looped on every attempt. Detected and turned by the orientation check: finished first try. The other 7 pages were correctly left alone. |
| Loop guard | Catches loops at about 1,500–3,000 tokens instead of running to the 12,384-token cap (about 23 minutes). |
| Installer | Silent installs and uninstalls verified; private Python and ROCm PyTorch installed, GPU detected; cancel during setup verified; logs written by a restricted (non-admin) user. |

**Not yet measured or tested:**

- **Accuracy against a ground truth.** All comparisons so far are model vs. model (full vs. int8). There is no hand-transcribed reference set and no character error rate yet.
- The NVIDIA path (target: RTX 5070 12 GB, where part of the model runs from system RAM). The first field install (1.0.2) rejected the card because of a bug in the GPU check; fixed in 1.0.3, retest pending.
- A clean PC that actually needs the VC++ runtimes; the interactive installer clicked through by hand; the full 10 GB model download inside the installer.

## 6. Third-party licenses (important for commercial use)

| Component | License | Commercial implications |
|---|---|---|
| **Chandra OCR 2 model weights** (Datalab) | Modified OpenRAIL-M | Free only for personal/research use or organizations **under US$2M gross revenue and under US$2M total funding**. **Not allowed** for anyone offering a product or service that competes with Datalab's (Datalab sells document OCR). Requires attribution and passing on the license and its use restrictions; includes a share-alike clause that also names the output. Commercial licenses: datalab.to. |
| `chandra-ocr` package (code) | Apache-2.0 | Permissive. |
| **PyMuPDF** | AGPL-3.0 or Artifex commercial | Distributing it in a closed-source product requires a commercial license, or releasing the product's source under AGPL. |
| PySide6 (Qt) | LGPL-3.0 | Allowed in closed-source software if Qt stays dynamically linked and replaceable (it is, as installed by pip). Include the license notice. |
| PyTorch, transformers, accelerate, huggingface_hub | BSD-3 / Apache-2.0 | Permissive. |
| onnxruntime, BeautifulSoup | MIT | Permissive. |
| PaddleOCR orientation model | Apache-2.0 | Permissive. |
| Microsoft VC++ runtimes | Microsoft redistributable license | Redistribution allowed. |
| This project's own code | **No license file yet** | Decide on one before publishing or selling. |

Selling installation, support or a desktop product built on Chandra OCR 2 would most likely need a commercial agreement with Datalab, especially because a document-OCR product could be seen as competing with them. This table is a summary, not legal advice. Have the licenses reviewed.

Alternatives with permissive licenses that could replace the model, if needed, include PaddleOCR-VL and GLM-OCR (about 0.9B parameters, faster). They haven't been evaluated on handwriting here.

## 7. Known limitations

- Slow: about 3–4 minutes per page on a 16 GB card; CPU-only is minutes per page and needs 32 GB+ RAM.
- Windows only; installer tested on one PC.
- Output is a visual overlay, not a searchable text layer or editable document.
- No ground-truth accuracy measurement yet.
- When every retry loops, the page is kept with a warning; those pages need manual review.
- Unsigned installer (SmartScreen warning).

## 8. Possible next steps

1. Resolve model and PyMuPDF licensing (or switch components).
2. Build a small hand-transcribed test set and measure accuracy (character and word error rate).
3. Test on NVIDIA hardware, compare full precision against int8 there.
4. Add an invisible text layer so output PDFs are searchable; export to Word, CSV or electronic lab notebooks.
5. Review and correction workflow in the app.
6. Code signing; a hash-locked dependency list; GitHub Releases for distribution.
7. Evaluate faster OCR models for a quick first pass.

## 9. Questions for the reviewer

- Does the in-process network block plus offline mode meet the privacy bar for regulated customers, or is an OS-level firewall rule (added by the installer) needed?
- Is the licensing analysis complete, and what is the right path for commercial use of the model?
- Are there accuracy or validation claims that should not be made until a ground-truth test exists?
- Is the installer approach (download about 15 GB at install time) acceptable for the target customers, or is an offline installer bundle needed for air-gapped sites?
