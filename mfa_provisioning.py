"""Local TOTP provisioning image; never send enrollment data to a third party."""
import base64
import io
import re
from urllib.parse import quote, urlencode

import qrcode
from qrcode.image.svg import SvgPathImage

ISSUER = 'DSIG Business Platform'


def provisioning_uri(username, secret):
    if not re.fullmatch(r'[A-Za-z0-9._-]{3,64}', username):
        raise ValueError('Invalid account label')
    if not re.fullmatch(r'[A-Z2-7]{32}', secret):
        raise ValueError('Invalid TOTP secret')
    label = quote(ISSUER, safe='') + ':' + quote(username, safe='')
    query = urlencode({'secret': secret, 'issuer': ISSUER,
                       'algorithm': 'SHA1', 'digits': '6', 'period': '30'})
    return 'otpauth://totp/' + label + '?' + query


def provisioning_image(username, secret):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,
                       box_size=8, border=4)
    qr.add_data(provisioning_uri(username, secret))
    qr.make(fit=True)
    stream = io.BytesIO()
    qr.make_image(image_factory=SvgPathImage).save(stream)
    return 'data:image/svg+xml;base64,' + base64.b64encode(stream.getvalue()).decode('ascii')
