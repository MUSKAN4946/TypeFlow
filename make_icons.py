from PIL import Image, ImageDraw
import os

A, B = (124, 92, 255), (34, 211, 238)


def make(size, path, rounded):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * (size - 1))
            px[x, y] = tuple(int(A[i] + (B[i] - A[i]) * t) for i in range(3))

    d = ImageDraw.Draw(img)
    s = size / 512

    def rect(x1, y1, x2, y2, color):
        d.rectangle([x1 * s, y1 * s, x2 * s, y2 * s], fill=color)

    rect(136, 150, 376, 206, "white")        # T ka upar wala hissa
    rect(228, 206, 284, 380, "white")        # T ka stem
    rect(318, 262, 334, 380, (251, 191, 36)) # caret

    if rounded:
        img = img.convert("RGBA")
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=int(size * 0.22), fill=255)
        img.putalpha(mask)
    img.save(path)


os.makedirs("static/icons", exist_ok=True)
make(192, "static/icons/icon-192.png", True)
make(512, "static/icons/icon-512.png", True)
make(512, "static/icons/icon-maskable-512.png", False)
make(180, "static/icons/apple-touch-icon.png", False)
print("Icons ready in static/icons")