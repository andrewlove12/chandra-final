# Chandra Notebook OCR: Executive Summary

## The problem

Research labs keep years of work in handwritten lab notebooks. Once scanned, those pages are images: nobody can search them, copy from them or check them quickly, and the handwriting is often hard to read. Sending them to a cloud OCR service is usually not an option, because notebooks hold unpublished results, intellectual property and data that must stay in-house.

## The product

Chandra Notebook OCR is a Windows desktop application that reads scanned, handwritten notebook PDFs **entirely on the customer's own computer**. For each notebook it saves a copy with the transcription drawn in red on top of the original page, in the same place as the handwriting. Reviewers see the original and the machine reading side by side and can spot and correct mistakes at a glance.

- **Private by design.** After the one-time install, the program works with no internet connection. It loads the AI model only from the local disk, and while it runs it blocks every outgoing network connection. Notebook contents cannot leave the machine, even by accident.
- **Built for messy handwriting.** It uses Chandra OCR 2, a 5-billion-parameter vision-language model and the strongest openly available handwriting OCR model we found as of November 2026. It also reads page layout, so the text appears where it was written.
- **Handles real scans.** Pages scanned sideways or upside down are detected and turned upright automatically. A built-in safeguard notices when the AI gets stuck repeating itself, stops it and retries, so one bad page no longer costs 20+ minutes.
- **Simple to install and use.** A single installer sets everything up, including a private copy of Python, the right AI libraries for the computer's graphics card (NVIDIA, AMD or none) and the models. The user picks an input folder and an output folder and presses Start. The app shows progress per notebook and per page, an estimated time remaining, and a list of pages worth double-checking. Runs can be cancelled and resumed without redoing finished pages.
- **Supportable.** Every run writes a log file with timings, hardware details and errors, but never the transcribed text, so customers can send logs for support without sharing notebook content.

## Status (December 2026)

| Area | Status |
|---|---|
| OCR pipeline, overlay, orientation check, loop safeguard | Working; verified on a public sample and an 8-page real notebook |
| Desktop app | Working; verified end to end, including cancel and resume |
| Windows installer (v1.0.3) | Working; verified with test installs and uninstalls on an AMD GPU |
| NVIDIA graphics cards | Supported in the installer; first field install found a GPU-detection bug, fixed in v1.0.3, **retest pending** |
| Code signing | Not yet; Windows SmartScreen warns about the unsigned installer |

**Speed:** about 3–4 minutes per page on a 16 GB consumer graphics card (AMD RX 7600 XT). A 100-page notebook is an overnight job on one PC. Without a graphics card it is much slower (minutes per page, 32 GB+ RAM).

**Hardware needed:** Windows 10/11, a recent NVIDIA or AMD graphics card with 12 GB+ of video memory recommended, about 20 GB of disk space, and internet for the one-time setup only.

## Before commercial use

Two third-party licenses need to be resolved before this is sold or offered as a service (see the licensing section of PROJECT_DETAILS.md):

1. **The Chandra OCR 2 model weights** are free only for research, personal use and organizations under US$2M in revenue and under US$2M in funding. They may not be used by anyone offering a product or service that competes with the model's maker (Datalab). A commercial license is available from Datalab.
2. **PyMuPDF**, the PDF library, is AGPL-3.0. Shipping it inside a closed-source product requires a commercial license from Artifex, or the product's source must be released under the AGPL.

## Opportunities

- Labs and R&D companies with paper-notebook archives (pharma, biotech, chemistry, academic labs), plus other regulated settings with handwritten records that must stay on-site.
- Possible next steps: searchable-text PDFs (an invisible text layer, not only red overlays), export to Word or electronic lab notebooks, a review and correction workflow, batch processing across several GPUs, code signing, and testing smaller, faster OCR models for quick first passes.
