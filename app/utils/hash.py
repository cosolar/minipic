import hashlib


def md5_of_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def md5_of_fileobj(fileobj) -> str:
    h = hashlib.md5()
    for chunk in iter(lambda: fileobj.read(8192), b""):
        h.update(chunk)
    return h.hexdigest()
