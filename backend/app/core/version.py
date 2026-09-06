"""Build/deploy metadata for the running container, surfaced via GET /version.

VERSION and GIT_SHA are baked in at Docker build time (build args, set by CI's
version job / commit SHA — ADR-0015, see backend/Dockerfile). STARTED_AT is
captured once, the first time this module is imported — which happens once per
process start. In practice that's "when Watchtower last (re)started this
container," not when the image was originally built, which is what dashboards
actually want to know when checking that a deploy landed.
"""
import os
from datetime import UTC, datetime

VERSION = os.environ.get("APP_VERSION", "dev")
GIT_SHA = os.environ.get("GIT_SHA", "unknown")
STARTED_AT = datetime.now(UTC).isoformat()
