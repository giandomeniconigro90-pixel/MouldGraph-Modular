"""Logo dei report PDF.

Il logo scelto dal pulsante "Logo" della scheda Grafici viene copiato in
~/.mouldgraph/logo.png e da quel momento compare in tutti i PDF.
Se non e' stato scelto, si cerca lamborghini_logo.png (o .jpg) accanto
all'exe, nella cartella dell'app o del CSV; altrimenti si usa il logo
incluso nell'app (mouldgraph/assets/lamborghini_logo.png).
"""
import os
import sys

# logo Lamborghini incluso nell'app (usato se non se ne sceglie un altro)
BUILTIN_LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "lamborghini_logo.png")
USER_LOGO = os.path.join(os.path.expanduser("~"), ".mouldgraph", "logo.png")
_APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _candidates(near=None):
    dirs = []
    if getattr(sys, "frozen", False):
        dirs.append(os.path.dirname(sys.executable))       # accanto all'exe
        dirs.append(getattr(sys, "_MEIPASS", ""))          # incluso nell'exe
    dirs.append(_APP_DIR)
    if near:
        dirs.append(os.path.dirname(os.path.abspath(near)))
    for d in dirs:
        for name in ("lamborghini_logo.png", "lamborghini_logo.jpg"):
            yield os.path.join(d, name)


def find_logo(explicit=None, near=None):
    """Percorso del logo da usare, o None."""
    for p in [explicit, USER_LOGO, *_candidates(near), BUILTIN_LOGO]:
        if p and os.path.exists(p):
            return p
    return None


def _cropped(img):
    """Toglie il bordo bianco/trasparente attorno al logo."""
    from PIL import ImageChops, Image
    rgba = img.convert("RGBA")
    bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    flat = Image.alpha_composite(bg, rgba).convert("RGB")
    diff = ImageChops.difference(flat, Image.new("RGB", flat.size, (255, 255, 255)))
    box = diff.point(lambda v: 255 if v > 18 else 0).getbbox()
    return rgba.crop(box) if box else rgba


def save_user_logo(src):
    """Salva il logo scelto dall'utente (ritagliato) come logo permanente."""
    from PIL import Image
    os.makedirs(os.path.dirname(USER_LOGO), exist_ok=True)
    img = _cropped(Image.open(src))
    img.thumbnail((800, 800))
    img.save(USER_LOGO, "PNG")
    return USER_LOGO


def draw_logo(fig, rect, path, anchor="C"):
    """Disegna il logo dentro rect=[x, y, w, h] (frazioni della pagina)
    mantenendo le proporzioni. Ritorna True se disegnato."""
    if not path or not os.path.exists(path):
        return False
    try:
        import numpy as np
        from PIL import Image
        img = np.array(_cropped(Image.open(path)))
        ax = fig.add_axes(rect, frameon=False)
        ax.imshow(img, aspect="equal", interpolation="lanczos")
        ax.set_anchor(anchor)
        ax.axis("off")
        return True
    except Exception:
        return False
