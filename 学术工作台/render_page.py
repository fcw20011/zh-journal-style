"""Render one allowed page of a local PDF in an isolated, time-limited process."""
from contextlib import closing
from io import BytesIO
import math
import sys

import pypdfium2 as pdfium


def render(filename, number, edge):
    if edge not in (296, 1550):
        raise ValueError
    with closing(pdfium.PdfDocument(filename)) as doc:
        if not 1 <= number <= len(doc):
            raise ValueError
        with closing(doc[number-1]) as page:
            w, h = page.get_size()
            if not (0.1 <= w <= 200000 and 0.1 <= h <= 200000 and math.isfinite(w+h)):
                raise ValueError
            with closing(page.render(scale=edge/max(w,h))) as surface:
                image = surface.to_pil()
                buffer = BytesIO()
                image.convert("RGB").save(buffer,"JPEG",quality=88 if edge < 500 else 87,subsampling=0)
                return buffer.getvalue()


if __name__ == "__main__":
    try:
        data=render(sys.argv[1],int(sys.argv[2]),int(sys.argv[3]))
        sys.stdout.buffer.write(data)
    except Exception:
        sys.exit(2)
