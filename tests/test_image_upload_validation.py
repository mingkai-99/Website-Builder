import pytest

from test_app import client, login, make_client


@pytest.fixture
def owner(client):
    make_client(client, plan='basic')
    assert login(client, 'owner@kopi.test', 'OwnerPass123!').status_code == 200
    return client


PNG = b'\x89PNG\r\n\x1a\n' + b'image'
JPEG = b'\xff\xd8\xff' + b'image'
WEBP = b'RIFF\x10\x00\x00\x00WEBP' + b'image'


@pytest.mark.parametrize(('filename', 'data', 'suffix', 'media_type'), [
    ('cafe.jpeg', PNG, '.png', 'image/png'),
    ('cafe.png', JPEG, '.jpg', 'image/jpeg'),
    ('cafe.JPG', WEBP, '.webp', 'image/webp'),
    ('cafe.jpeg', JPEG, '.jpeg', 'image/jpeg'),
    ('cafe.png', PNG, '.png', 'image/png'),
    ('cafe.webp', WEBP, '.webp', 'image/webp'),
])
def test_supported_image_is_saved_and_served_as_its_actual_format(owner, filename, data, suffix, media_type):
    uploaded = owner.post('/api/client/upload', files={'file': (filename, data, 'application/octet-stream')})
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()['url']
    assert url.endswith(suffix)
    saved = owner.get(url)
    assert saved.content == data
    assert saved.headers['content-type'].startswith(media_type)


@pytest.mark.parametrize('length', [1_483_964, 5_000_000])
def test_images_up_to_five_decimal_megabytes_are_accepted(owner, length):
    data = PNG + b'\0' * (length - len(PNG))
    uploaded = owner.post('/api/client/upload', files={'file': ('cafe.jpeg', data, 'image/jpeg')})
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()['url'].endswith('.png')


def test_oversize_image_has_specific_size_error(owner):
    data = PNG + b'\0' * (5_000_001 - len(PNG))
    uploaded = owner.post('/api/client/upload', files={'file': ('large.png', data, 'image/png')})
    assert uploaded.status_code == 400
    assert uploaded.json()['detail'] == 'Image is too large. Upload an image up to 5 MB.'


@pytest.mark.parametrize(('filename', 'data'), [
    ('photo.jpg', b'not an image'),
    ('photo.webp', b'RIFF\x00\x00\x00\x00WAVEdata'),
    ('photo.png', b'GIF89a'),
    ('photo.png', b''),
])
def test_unsupported_contents_have_specific_format_error(owner, filename, data):
    uploaded = owner.post('/api/client/upload', files={'file': (filename, data, 'image/png')})
    assert uploaded.status_code == 400
    assert uploaded.json()['detail'] == 'File is not a supported image. Choose a PNG, JPG, or WebP image.'


def test_non_image_filename_is_still_rejected(owner):
    uploaded = owner.post('/api/client/upload', files={'file': ('photo.txt', PNG, 'image/png')})
    assert uploaded.status_code == 400
