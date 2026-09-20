# ADR-0030: Scan to the NAS — a Button-Driven Scanner Module

**Date:** 2026-09-20
**Status:** Accepted

**See also:** [ADR-0022](0022-pluggable-homework-provider-module.md) (the "optional module in
its own container" pattern this follows, without its HTTP contract) ·
[Enable scanning](../how-to/enable-scanning.md) (setup and settings reference)

## Context

A Fujitsu ScanSnap iX500 sits next to the NAS that already runs kids-tada, and the ask is
simple: **press its button, and a searchable PDF appears in a NAS folder.** Nothing else
should have to be running or clicked.

The iX500 cannot do that by itself. It is a 2013 device whose Wi-Fi talks only to a computer
running ScanSnap software or to Fujitsu's phone app; it has no SMB, FTP or "scan to folder"
output, and the newer cloud-relay features are not offered for it. Something always-on has to
sit between the button and the NAS. Two realistic options were considered:

1. **ScanSnap Home / Manager on an always-on PC.** Officially supported, but it means a
   second machine that must stay awake, and software for a device that is at the end of its
   support life.
2. **Drive the scanner from Linux with SANE.** The iX500 is supported by SANE's `fujitsu`
   backend, including its hardware button. The NAS is already running Docker.

Option 2 was tested before any code was written, on the actual NAS, with the scanner
plugged into its USB port. From inside a stock `debian:12-slim` container
(`--privileged`, `/dev/bus/usb` mounted) the scanner enumerated as
`fujitsu:ScanSnap iX500`, the `--scan` sensor flipped from `no` to `yes` on a button press,
and a duplex batch produced both sides of a sheet at 300 dpi.

## Decision

A new **`modules/scan`** container, in its own image, that polls the button and writes
finished PDFs to a NAS folder.

**It is a module in the ADR-0022 sense — optional, own container, own failure domain — but
it does not implement the homework HTTP contract and nothing in the backend or the
frontends knows about it.** Scanning has no data the kiosk needs. It is switched on with a
Compose *profile* (`COMPOSE_PROFILES=scan`) rather than being always-on, because unlike
Pronote it cannot be a harmless idle container: it needs a scanner in a USB port and an
existing output folder, and a household without either must not have `docker compose up`
fail on it.

- **`scanimage` on the command line, not native bindings.** That exact interface is what was
  proven on the hardware, and it keeps the image to Debian packages (no compiler, no
  `python-sane` wheel to build). Everything that touches SANE lives in `app/scanner.py`
  behind a small class, so replacing the polling with `scanbd` or `python-sane` later
  changes one file.
- **Polling the button, and coping with the scanner being absent.** The iX500 powers off
  when its cover closes and reappears on the USB bus when it is opened, so "no scanner" is
  the normal resting state. The watcher re-enumerates every 2 s while it is absent and reads
  the button every 0.5 s (configurable) once it is present. A failed read is reported as
  *unavailable*, never as *not pressed*.
- **Pages → JPEG → PDF, blank backs dropped.** Each page is converted from the scanner's
  ~25 MB raw image to JPEG once and embedded by `img2pdf` without re-encoding. Duplex mode
  scans both sides of every sheet, so the blank backs of single-sided sheets are removed by
  measuring how much of a page's interior is ink-dark (`SCAN_BLANK_PAGE_THRESHOLD`). If
  *every* page looks blank, all are kept — a mis-set threshold must not silently discard a
  whole scan.
- **OCR is best-effort and never costs the document.** `ocrmypdf` adds a text layer. If it
  fails or times out the plain PDF is delivered instead, with the failure logged.
- **Files appear atomically.** A PDF is built under a dot-name and renamed into place, so a
  folder-watching tool (or someone browsing the share) never opens a half-written file.
- **`privileged: true`.** Deliberately not a narrower `devices:` entry: the scanner gets a
  *new* `/dev/bus/usb` node each time it is powered on, and a static device mapping only
  contains the nodes that existed when the container started. This is the same
  configuration that was tested.
- **No shared `.env` and no secrets.** Unlike the backend and Pronote containers it takes
  no `env_file:` and mounts no `.env`; it receives only its own `SCAN_*` values through
  Compose interpolation. A privileged container should not also hold the household's
  Google and school credentials.
- **Defaults live in one place.** Compose passes an unset setting through as an empty
  string and `app/config.py` treats empty as "use the default", so the defaults are not
  duplicated in `compose.yml`.

## Consequences

**Good**

- One press produces one searchable PDF in a NAS folder, from hardware that has no such
  feature, using an NAS that was already running.
- Failures stay contained: a jam, a USB drop or an OCR crash keeps the watcher running and
  the pages already scanned are still delivered.
- The pure logic (button parsing, the polling state machine, blank detection, PDF assembly,
  OCR fallback) is covered by tests that need no scanner.

**Costs and risks**

- **A privileged container.** It can reach every device on the host. The mitigation is
  scope, not isolation: it holds no secrets and is opt-in.
- **Polling costs a process spawn per read.** Each 0.5 s button read runs `scanimage -A`,
  which opens and closes the scanner. Whether the button state is held long enough for that
  to never miss a press, and what the CPU cost is on the NAS, are **not yet measured**. If
  either matters in practice the fix is contained in `app/scanner.py` (a persistent handle).
- **Not verified end-to-end before merge.** The hardware steps above were run by hand; the
  container image build, `ocrmypdf` inside it, and file ownership on the Synology share
  were not, because CI only builds images after a merge to `main` and the development
  machine has no Docker. The how-to's first-run checklist exists for this.
- **Temporary disk use.** A page is ~25 MB raw at 300 dpi until it is converted, so a
  100-page batch briefly needs about that much in the container's temp space. Lower
  `SCAN_RESOLUTION` if that becomes a problem.
- **USB only.** SANE cannot reach the iX500 over its Wi-Fi, so the scanner must be cabled
  to the NAS.
- **Scoped to the iX500.** Other ScanSnap models are likely to work through the same SANE
  backend but the button sensor name and duplex source names are only confirmed for this one.
