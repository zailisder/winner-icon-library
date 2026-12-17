"""Inspect image and motion containers before including them in the offline gallery."""
from bisect import bisect_right
from itertools import islice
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


def gif_subblocks(data, pos, payload=None):
    while pos < len(data):
        length = data[pos]
        pos += 1
        if not length:
            return pos
        if pos + length > len(data):
            break
        if payload is not None:
            payload.extend(data[pos:pos+length])
        pos += length
    raise ValueError("GIF 数据块被截断")


def gif_pixels(data, minimum, expected, colors, lengths):
    # Count decoded pixels using dictionary entry lengths, without expanding frames.
    if not 2 <= minimum <= 8:
        raise ValueError("GIF LZW 码长无效")
    clear = 1 << minimum
    width, next_code, previous = minimum+1, clear+2, 0
    bits = buffer = count = 0
    for byte in data:
        buffer |= byte << bits
        bits += 8
        while bits >= width:
            code = buffer & ((1 << width)-1)
            buffer >>= width
            bits -= width
            if code == clear:
                width, next_code, previous = minimum+1, clear+2, 0
                continue
            if code == clear+1:
                if count != expected:
                    raise ValueError("GIF 帧像素数量不匹配")
                return
            if code >= next_code and not (code == next_code and previous):
                raise ValueError("GIF 压缩数据损坏")
            if code < clear and code >= colors:
                raise ValueError("GIF 调色板索引越界")
            length = 1 if code < clear else (previous+1 if code == next_code else lengths[code])
            count += length
            if count > expected:
                raise ValueError("GIF 帧像素超出画布")
            if previous and next_code < 4096:
                lengths[next_code] = previous+1
                next_code += 1
                if next_code == 1 << width and width < 12:
                    width += 1
            previous = length
    raise ValueError("GIF 帧缺少结束码")


def gif_size(data):
    if len(data) < 13 or data[:6] not in (b"GIF87a", b"GIF89a"):
        raise ValueError("GIF 文件头不匹配")
    canvas = dimensions(*struct.unpack_from("<HH", data, 6))
    global_colors = 2 << (data[10] & 7) if data[10] & 128 else 0
    pos = 13 + 3*global_colors
    frames = 0
    lengths = [0] * 4096
    while pos < len(data):
        kind = data[pos]
        pos += 1
        if kind == 0x3b:
            if frames and pos == len(data):
                return canvas
            break
        if kind == 0x21 and pos < len(data):
            if data[pos] == 0xf9 and (pos+7 > len(data) or data[pos+1] != 4 or data[pos+6] != 0):
                raise ValueError("GIF 帧控制块损坏")
            pos = gif_subblocks(data, pos+1)
            continue
        if kind != 0x2c or pos+9 > len(data):
            break
        x, y, w, h, packed = struct.unpack_from("<HHHHB", data, pos)
        if not w or not h or x+w > canvas[0] or y+h > canvas[1]:
            raise ValueError("GIF 帧尺寸或位置无效")
        local_colors = 2 << (packed & 7) if packed & 128 else 0
        pos += 9+3*local_colors
        if pos >= len(data) or not (local_colors or global_colors):
            break
        compressed = bytearray()
        minimum = data[pos]
        pos = gif_subblocks(data, pos+1, compressed)
        gif_pixels(compressed, minimum, w*h, local_colors or global_colors, lengths)
        frames += 1
    raise ValueError("GIF 文件不完整或缺少有效图像")


def mp4_boxes(data, start, end):
    """Yield type and absolute payload bounds for direct children of a box."""
    pos = start
    while pos < end:
        if pos+8 > end:
            raise ValueError("MP4 数据块头被截断")
        length, kind = struct.unpack_from(">I4s", data, pos)
        header = 8
        if length == 1:
            if pos+16 > end:
                raise ValueError("MP4 扩展长度被截断")
            length = struct.unpack_from(">Q", data, pos+8)[0]
            header = 16
        elif length == 0:
            length = end-pos
        if length < header or pos+length > end:
            raise ValueError("MP4 数据块长度无效")
        yield kind, pos+header, pos+length
        pos += length


def single_box(data, span, name):
    found = None
    for kind, start, end in mp4_boxes(data, *span):
        if kind == name:
            if found is not None:
                raise ValueError("MP4 包含重复的 "+name.decode())
            found = (start, end)
    if found is None:
        raise ValueError("MP4 缺少 "+name.decode())
    return found


def track_info(data, span):
    media = single_box(data, span, b"mdia")
    begin, end = single_box(data, media, b"hdlr")
    if end-begin < 24 or data[begin+8:begin+12] != b"vide":
        return None
    begin, end = single_box(data, span, b"tkhd")
    if begin == end or data[begin] not in (0,1):
        raise ValueError("MP4 视频轨头无效")
    extra = 12 if data[begin] else 0
    if end-begin < 84+extra:
        raise ValueError("MP4 视频轨头被截断")
    track_id = struct.unpack_from(">I", data, begin+(20 if extra else 12))[0]
    w,h = struct.unpack_from(">II", data, begin+76+extra)
    canvas = dimensions((w+65535)//65536, (h+65535)//65536)
    a,b,_,c,d = struct.unpack_from(">iiiii", data, begin+40+extra)
    if not a and not d and b and c:
        canvas = canvas[::-1]
    table = single_box(data, single_box(data, media, b"minf"), b"stbl")
    begin, end = single_box(data, table, b"stsd")
    if end-begin < 8:
        raise ValueError("MP4 视频描述被截断")
    expected = struct.unpack_from(">I", data, begin+4)[0]
    entries = 0
    codecs = {b"avc1",b"avc2",b"avc3",b"avc4",b"hvc1",b"hev1",b"av01",
              b"vp08",b"vp09",b"mp4v",b"jpeg",b"mjp2",b"dvhe",b"dvh1",b"vvc1",b"vvi1"}
    for kind, start, stop in mp4_boxes(data, begin+8, end):
        if stop-start < 78 or kind not in codecs:
            raise ValueError("MP4 视频编码描述无效或不支持")
        dimensions(*struct.unpack_from(">HH", data, start+24))
        entries += 1
    if not track_id or not entries or entries != expected:
        raise ValueError("MP4 缺少有效视频轨道描述")
    return track_id, canvas, table


def sample_sizes(data, start, end, kind):
    if end-start < 12:
        raise ValueError("MP4 样本表被截断")
    fixed, count = struct.unpack_from(">II", data, start+4)
    payload = memoryview(data)[start+12:end]
    if kind == b"stsz":
        if len(payload) != (0 if fixed else 4*count):
            raise ValueError("MP4 样本表长度不匹配")
        return count, fixed, (n for n, in struct.iter_unpack(">I",payload))
    bits = data[start+7]
    if bits not in (4,8,16) or len(payload) != (count*bits+7)//8:
        raise ValueError("MP4 紧凑样本表无效")
    if bits == 4:
        sizes = (payload[i//2] & 15 if i%2 else payload[i//2] >> 4 for i in range(count))
    elif bits == 8:
        sizes = iter(payload)
    else:
        sizes = (n for n, in struct.iter_unpack(">H",payload))
    return count, 0, sizes


def video_samples(data, table, media_bounds):
    count = fixed = 0
    mappings = offsets = ()
    for kind, start, end in mp4_boxes(data, *table):
        if kind in (b"stsz",b"stz2"):
            count, fixed, sizes = sample_sizes(data,start,end,kind)
        elif kind in (b"stco", b"co64", b"stsc"):
            fmt = {b"stco":">I", b"co64":">Q", b"stsc":">III"}[kind]
            if end-start < 8:
                raise ValueError("MP4 视频索引被截断")
            number = struct.unpack_from(">I", data, start+4)[0]
            if end-start != 8+number*struct.calcsize(fmt):
                raise ValueError("MP4 视频索引长度不匹配")
            records = struct.iter_unpack(fmt, memoryview(data)[start+8:end])
            if kind == b"stsc":
                mappings = records
            else:
                offsets = records
    if not count:
        return False
    # Locate each complete chunk in an mdat box, including interleaved audio/video.
    starts = [lo for lo,hi in media_bounds]
    mappings = iter(mappings)
    following = next(mappings, None)
    per_chunk = consumed = 0
    for chunk,(offset,) in enumerate(offsets,1):
        if following and chunk == following[0]:
            _, per_chunk, desc = following
            following = next(mappings,None)
            if not desc or (following and following[0] <= chunk):
                raise ValueError("MP4 样本映射无效")
        if not per_chunk or consumed+per_chunk > count:
            raise ValueError("MP4 样本数量不匹配")
        length = fixed*per_chunk if fixed else sum(islice(sizes,per_chunk))
        box = bisect_right(starts, offset)-1
        if not length or box < 0 or offset+length > media_bounds[box][1]:
            raise ValueError("MP4 视频样本超出媒体数据")
        consumed += per_chunk
    if consumed != count or following:
        raise ValueError("MP4 视频样本不完整")
    return True


def fragment_samples(data, span, track_id):
    for kind, start, end in mp4_boxes(data, *span):
        if kind != b"traf":
            continue
        head, tail = single_box(data, (start,end), b"tfhd")
        if tail-head < 8:
            raise ValueError("MP4 分段轨道头被截断")
        if struct.unpack_from(">I", data, head+4)[0] != track_id:
            continue
        for name, left, right in mp4_boxes(data, start, end):
            if name != b"trun":
                continue
            if right-left < 8:
                raise ValueError("MP4 分段样本表被截断")
            flags, count = struct.unpack_from(">II", data, left)
            fields = sum(bool(flags & bit) for bit in (0x100,0x200,0x400,0x800))
            length = 8+4*(bool(flags & 1)+bool(flags & 4)+count*fields)
            if right-left != length:
                raise ValueError("MP4 分段样本表长度不匹配")
            if count:
                return True
    return False


def mp4_size(data):
    whole = (0,len(data))
    start,end = single_box(data, whole, b"ftyp")
    if end-start < 8 or (end-start) % 4:
        raise ValueError("MP4 文件类型描述无效")
    brands = {b"isom",b"mp41",b"mp42",b"avc1",b"hvc1",b"av01",b"M4V ",b"MSNV",b"dash",b"cmfc",b"cmfv"}
    recognized = any(data[i:i+4] in brands or re.fullmatch(rb"iso[2-9]",data[i:i+4])
                     for i in range(start,end,4) if i != start+4)
    if not recognized:
        raise ValueError("MP4 文件类型不匹配")
    moov = single_box(data, whole, b"moov")
    media = [(lo,hi) for kind,lo,hi in mp4_boxes(data, *whole) if kind == b"mdat" and hi>lo]
    if not media:
        raise ValueError("MP4 缺少媒体数据")
    for kind,begin,end in mp4_boxes(data, *moov):
        if kind != b"trak":
            continue
        track = track_info(data, (begin,end))
        if track is None:
            continue
        track_id, canvas, table = track
        if video_samples(data, table, media) or any(
                fragment_samples(data, (lo,hi), track_id)
                for name,lo,hi in mp4_boxes(data,*whole) if name == b"moof"):
            return canvas
    raise ValueError("MP4 缺少包含样本的视频轨道")


def image_dimensions(data: bytes, fmt: str):
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ValueError("单张图片不能为空或超过 16 MB")
    parsers = {"png":png_size, "jpg":jpeg_size, "webp":webp_size, "gif":gif_size, "mp4":mp4_size}
    if fmt not in parsers:
        raise ValueError("素材格式需为 png、jpg、webp、gif 或 mp4")
    try:
        return parsers[fmt](data)
    except zlib.error as error:
        raise ValueError("PNG 压缩数据损坏") from error
