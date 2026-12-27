"""Versões tratadas de uma foto, para o LLM olhar a mesma letra de outro jeito."""

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

LARGURA_MAXIMA = 3200


def clarear(foto: Path) -> bytes:
    """Remove a cor e estica o contraste: o papel fica mais branco, e a tinta, mais escura."""
    imagem = ImageOps.exif_transpose(Image.open(foto)).convert("L")
    return em_jpeg(ImageOps.autocontrast(imagem, cutoff=2))


def afiar(foto: Path) -> bytes:
    """Aumenta a foto e reforça a borda dos traços."""
    imagem = ImageOps.exif_transpose(Image.open(foto)).convert("RGB")
    escala = min(2, LARGURA_MAXIMA / imagem.width)
    if escala > 1:
        tamanho = (round(imagem.width * escala), round(imagem.height * escala))
        imagem = imagem.resize(tamanho, Image.Resampling.LANCZOS)
    return em_jpeg(imagem.filter(ImageFilter.UnsharpMask(radius=3, percent=180, threshold=2)))


def reduzir(foto: Path, largura: int = 1000) -> bytes:
    """Diminui a foto para caber na página do dossiê."""
    imagem = ImageOps.exif_transpose(Image.open(foto)).convert("RGB")
    imagem.thumbnail((largura, largura))
    return em_jpeg(imagem)


def em_jpeg(imagem: Image.Image) -> bytes:
    """Converte a imagem para os bytes de um arquivo JPG."""
    saida = BytesIO()
    imagem.save(saida, format="JPEG", quality=92)
    return saida.getvalue()
