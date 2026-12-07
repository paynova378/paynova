
import qrcode
from io import BytesIO
import base64


def generate_qr(data: str) -> str:
    """
    Generate a QR code and return it as a Base64 image.
    """

    if not data:
        raise ValueError("QR data cannot be empty")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4
    )

    qr.add_data(data)
    qr.make(fit=True)

    image = qr.make_image(
        fill_color="black",
        back_color="white"
    )

    buffer = BytesIO()
    image.save(buffer, format="PNG")

    return base64.b64encode(
        buffer.getvalue()
    ).decode("utf-8")
  
