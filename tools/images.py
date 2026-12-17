"""Inspect static image containers before including them in the offline gallery."""
import re
import struct
import zlib

MAX_IMAGE_BYTES = 16_000_000
MAX_PIXELS = 40_000_000
IMAGE_CATEGORIES = [
    {"id": key, "label": label, "english": english}
    for key, label, english in [
        ("backgrounds", "背景贴图", "Backgrounds"), ("illustrations", "插画", "Illustrations"),
        ("banners", "横幅广告", "Banners"), ("textures", "纹理装饰", "Textures"),
        ("photos", "摄影图片", "Photos"), ("empty-states", "空状态", "Empty states"),
        ("logos", "品牌标识", "Logos"), ("other", "其他图片", "Other images")
    ]
]


def dimensions(w, h):
    if not (0 < w <= 16384 and 0 < h <= 16384 and w*h <= MAX_PIXELS):
        raise ValueError("图片尺寸超限，边长上限 16384，总像素上限 4000 万")
    return w, h


def png_size(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("PNG 文件头不匹配")
    pos = 8
    size = None
    stream = zlib.decompressobj()
    raw_bytes = 0
    while pos + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + length
        if end + 4 > len(data):
            break
        payload = memoryview(data)[pos+8:end]
        if zlib.crc32(payload, zlib.crc32(kind)) != int.from_bytes(data[end:end+4], "big"):
            raise ValueError("PNG 校验和错误")
        if kind == b"IHDR" and pos == 8 and length == 13:
            w,h,depth,color,compression,filtering,interlace = struct.unpack(">IIBBBBB",payload)
            size = dimensions(w,h)
            depths = {0:{1,2,4,8,16},2:{8,16},3:{1,2,4,8},4:{8,16},6:{8,16}}
            if depth not in depths.get(color, ()) or compression or filtering or interlace not in (0,1):
                raise ValueError("PNG 颜色或压缩格式无效")
            bits = {0:1,2:3,3:1,4:2,6:4}[color]*depth
            passes = [(0,0,1,1)] if not interlace else [
                (0,0,8,8),(4,0,8,8),(0,4,4,8),(2,0,4,4),(0,2,2,4),(1,0,2,2),(0,1,1,2)]
            expected = 0
            for x,y,dx,dy in passes:
                if x < w and y < h:
                    expected += (((w-x+dx-1)//dx*bits+7)//8+1)*((h-y+dy-1)//dy)
        elif not size or kind in (b"IHDR", b"acTL", b"fcTL", b"fdAT"):
            raise ValueError("PNG 需要单个静态画布")
        elif kind == b"IDAT":
            for start in range(0, length, 65536):
                pending = payload[start:start+65536]
                while pending:
                    raw_bytes += len(stream.decompress(pending, min(262144, expected-raw_bytes+1)))
                    if raw_bytes > expected or stream.unused_data:
                        raise ValueError("PNG 像素流超出画布")
                    pending = stream.unconsumed_tail
        elif kind == b"IEND":
            if not length and end+4 == len(data) and stream.eof and raw_bytes == expected:
                return size
            break
        pos = end+4
    raise ValueError("PNG 文件不完整")


JPEG_NEXT = re.compile(rb"\xff[^\xff\x00\xd0-\xd7]")


def jpeg_size(data):
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("JPG 文件头不匹配")
    size = None
    scan = False
    pos = 2
    while pos + 1 < len(data) and data[pos] == 255:
        while pos < len(data) and data[pos] == 255:
            pos += 1
        if pos >= len(data):
            break
        marker = data[pos]
        pos += 1
        if marker == 0xd9:
            if scan and size and pos == len(data):
                return size
            break
        if pos+2 > len(data):
            break
        length = int.from_bytes(data[pos:pos+2], "big")
        if length < 2 or pos+length > len(data):
            break
        if marker in (0xc0, 0xc1, 0xc2):
            if size or length < 11 or length != 8+3*data[pos+7]:
                break
            h,w = struct.unpack_from(">HH", data, pos+3)
            size = dimensions(w,h)
        if marker == 0xda:
            if not size or length < 8 or length != 6+2*data[pos+2]:
                break
            next_marker = JPEG_NEXT.search(data, pos+length)
            if not next_marker or next_marker.start() == pos+length:
                break
            scan = True
            pos = next_marker.start()
        else:
            pos += length
    raise ValueError("JPG 文件不完整或编码不支持")


def webp_size(data):
    if (data[:4] != b"RIFF" or data[8:12] != b"WEBP"
            or int.from_bytes(data[4:8], "little") != len(data)-8):
        raise ValueError("WebP 文件头或长度不匹配")
    pos = 12
    size = canvas = None
    while pos+8 <= len(data):
        kind, length = struct.unpack_from("<4sI", data, pos)
        start = pos+8
        pos = start+length+(length%2)
        if pos > len(data):
            break
        if kind == b"VP8X":
            if start != 20 or length != 10 or data[start] & 2:
                raise ValueError("WebP 需要单个静态画布")
            canvas = dimensions(int.from_bytes(data[start+4:start+7],"little")+1,
                                int.from_bytes(data[start+7:start+10],"little")+1)
        elif kind in (b"ANIM", b"ANMF"):
            raise ValueError("请将动画导出为静态 WebP")
        elif kind in (b"VP8 ", b"VP8L"):
            if size:
                break
            if kind == b"VP8L":
                if length < 6 or data[start] != 0x2f:
                    break
                packed = int.from_bytes(data[start+1:start+5],"little")
                if packed >> 29:
                    break
                size = dimensions((packed & 0x3fff)+1, ((packed >> 14) & 0x3fff)+1)
            else:
                if length < 11 or data[start] & 1 or data[start+3:start+6] != b"\x9d\x01\x2a":
                    break
                partition = int.from_bytes(data[start:start+3], "little") >> 5
                if partition+10 > length:
                    break
                w,h = struct.unpack_from("<HH", data, start+6)
                size = dimensions(w & 0x3fff, h & 0x3fff)
    else:
        if pos == len(data) and size and (not canvas or canvas == size):
            return size
    raise ValueError("WebP 文件不完整或尺寸不一致")


def image_dimensions(data: bytes, fmt: str):
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ValueError("单张图片不能为空或超过 16 MB")
    parsers = {"png":png_size, "jpg":jpeg_size, "webp":webp_size}
    if fmt not in parsers:
        raise ValueError("图片格式需为 png、jpg 或 webp")
    try:
        return parsers[fmt](data)
    except zlib.error as error:
        raise ValueError("PNG 压缩数据损坏") from error
