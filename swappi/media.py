"""Development-only media serving that honours Range requests.

Django's static() helper always sends the whole file, so videos cannot be
seeked and Safari will not play them. A real deployment should let the web
server or file storage do this instead.
"""
import mimetypes
import os
import re

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404, HttpResponse
from django.utils._os import safe_join


def serve_media(request, folder, path):
    try:
        full = safe_join(safe_join(settings.MEDIA_ROOT, folder), path)
    except SuspiciousFileOperation:
        raise Http404
    if not os.path.isfile(full):
        raise Http404
    size = os.path.getsize(full)
    kind = mimetypes.guess_type(full)[0] or "application/octet-stream"
    wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", ""))
    if not wanted or not any(wanted.groups()):
        response = FileResponse(open(full, "rb"), content_type=kind)
    else:
        first, last = wanted.groups()
        if first:
            start, end = int(first), min(int(last or size - 1), size - 1)
        else:
            start, end = max(size - int(last), 0), size - 1
        if start >= size or start > end:
            return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
        with open(full, "rb") as handle:
            handle.seek(start)
            response = HttpResponse(handle.read(end - start + 1), status=206, content_type=kind)
        response["Content-Range"] = f"bytes {start}-{end}/{size}"
    response["Accept-Ranges"] = "bytes"
    return response
