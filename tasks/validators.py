from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


def validate_image_upload(upload):
    if upload.size > 5 * 1024 * 1024:
        raise ValidationError('Images must be 5 MB or smaller.')
    try:
        image = Image.open(upload)
        if image.format not in {'PNG', 'JPEG', 'GIF', 'WEBP'}:
            raise ValidationError('Choose a PNG, JPEG, GIF, or WebP image.')
        if image.width * image.height > 40_000_000:
            raise ValidationError('Images must be 40 megapixels or smaller.')
        image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValidationError('Choose a valid PNG, JPEG, GIF, or WebP image.') from error
    finally:
        upload.seek(0)
