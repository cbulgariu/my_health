"""One place that builds a PDF response (download or view), used by documents and prescriptions."""

from collections.abc import Iterator
from urllib.parse import quote

from fastapi import HTTPException, status
from fastapi.responses import StreamingResponse

from app.services.storage import FileStorage

CHUNK_SIZE = 64 * 1024


def pdf_download(
    storage: FileStorage, storage_key: str, filename: str, size_bytes: int, inline: bool = False
) -> StreamingResponse:
    try:
        file = storage.open(storage_key)
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File is missing")

    def stream() -> Iterator[bytes]:
        with file:
            while chunk := file.read(CHUNK_SIZE):
                yield chunk

    return StreamingResponse(
        stream(),
        media_type="application/pdf",
        headers={
            # "attachment" makes the browser download the file; "inline" lets it show the PDF in
            # its own viewer (the "view" links). Either way the type is fixed to application/pdf
            # and nosniff stops the browser from treating the bytes as anything else (like HTML).
            # filename* (RFC 5987) safely carries any characters in the original name.
            "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(filename)}",
            "Content-Length": str(size_bytes),
            "X-Content-Type-Options": "nosniff",  # the browser must not guess another type
        },
    )
