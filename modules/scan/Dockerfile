FROM debian:13-slim

# Everything comes from Debian's own packages rather than pip. sane-utils/libsane1 carry
# the `fujitsu` backend that drives the ScanSnap iX500, and ocrmypdf needs Ghostscript
# and Tesseract as system libraries pip cannot supply. python3-pil and python3-img2pdf
# are the two Python libraries app/pdf.py imports; everything else is standard library.
#
# OCR languages: English and French are the defaults (SCAN_OCR_LANGUAGES=fra+eng); German
# is included because documents are just as likely to be in it. For another language add
# its `tesseract-ocr-<code>` package here and name the code in SCAN_OCR_LANGUAGES.
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-pil python3-img2pdf \
        sane-utils \
        ocrmypdf unpaper \
        tesseract-ocr-eng tesseract-ocr-fra tesseract-ocr-deu tesseract-ocr-osd \
        tzdata \
    && rm -rf /var/lib/apt/lists/*

# Only the iX500's backend, so `scanimage -L` does not spend its time probing network
# and virtual backends on every check for a scanner that is powered off.
RUN echo fujitsu > /etc/sane.d/dll.conf

WORKDIR /app
COPY app/ ./app/

ENV PYTHONUNBUFFERED=1

ARG VERSION=dev
ARG GIT_SHA=unknown
ENV APP_VERSION=$VERSION
ENV GIT_SHA=$GIT_SHA

# Read-only /health for Admin (compose network only, never published).
EXPOSE 8007
CMD ["python3", "-m", "app"]
