"""Read literal labels and selections from a gesture workbook, without Excel."""
from pathlib import Path
from tempfile import NamedTemporaryFile
import sys
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile
from zlib import error as CompressionError

from v41_hand_profile import DEFAULT_PATH, HandProfile, LABELS, MODES, POSES, SENSITIVITY


ROWS = {'mode': 'Số tay', 'sensitivity': 'Độ nhạy kéo', **LABELS}
CELLS = {f'{col}{row}' for row in range(6, 16) for col in 'BD'}


def _xml(book, path):
    if book.getinfo(path).file_size > 8 * 1024 * 1024:
        raise ValueError('Trang Excel quá lớn. Hãy dùng bản mẫu cử chỉ.')
    data = book.read(path)
    if b'<!DOCTYPE' in data or b'<!ENTITY' in data:
        raise ValueError('Tệp Excel chứa định nghĩa XML không hỗ trợ.')
    return ET.fromstring(data)


def _text(node):
    return ''.join(t.text or '' for t in node.iterfind('.//{*}t'))


def _cells(book):
    workbook = _xml(book, 'xl/workbook.xml')
    sheets = workbook.findall(".//{*}sheet[@name='DieuKhien']")
    if len(sheets) != 1:
        raise ValueError('Cần đúng một trang có tên DieuKhien.')
    rid = next((v for k, v in sheets[0].attrib.items() if k.endswith('}id')), None)
    rels = _xml(book, 'xl/_rels/workbook.xml.rels')
    rel = next((item for item in rels if rid and item.get('Id') == rid), None)
    if rel is None or rel.get('TargetMode') == 'External':
        raise ValueError('Không tìm thấy dữ liệu trang DieuKhien trong tệp.')
    path = rel.attrib['Target']
    sheet = _xml(book, path[1:] if path.startswith('/') else 'xl/' + path)
    shared = None
    values = {}
    for cell in sheet.iterfind('.//{*}sheetData/{*}row/{*}c'):
        addr = cell.get('r')
        if addr not in CELLS:
            continue
        if addr in values or cell.find('{*}f') is not None:
            raise ValueError(f'Ô {addr} cần một lựa chọn trực tiếp, không dùng công thức.')
        kind = cell.get('t')
        value = cell.findtext('{*}v', '')
        if kind == 'inlineStr':
            value = _text(cell)
        elif kind == 's':
            if shared is None:
                strings = _xml(book, 'xl/sharedStrings.xml')
                shared = [_text(si) for si in strings.findall('{*}si')]
            if not value.isdecimal() or int(value) >= len(shared):
                raise ValueError(f'Không đọc được lựa chọn ở ô {addr}.')
            value = shared[int(value)]
        elif kind != 'str':
            raise ValueError(f'Hãy chọn một giá trị ở ô {addr}.')
        values[addr] = value.strip()
    return values


def read_profile(path) -> dict:
    path = Path(path)
    if path.suffix.lower() != '.xlsx':
        raise ValueError('Hãy chọn tệp Excel có đuôi .xlsx.')
    try:
        with ZipFile(path) as book:
            values = _cells(book)
    except (BadZipFile, CompressionError, ET.ParseError, OSError, KeyError, RuntimeError, EOFError) as exc:
        raise ValueError('Không đọc được tệp Excel. Hãy lưu lại theo mẫu .xlsx rồi thử lại.') from exc

    profile, used = {}, {}
    for i, (key, label) in enumerate(ROWS.items(), 6):
        if values.get(f'B{i}') != label:
            raise ValueError(f'Ô B{i} phải là “{label}”. Hãy giữ nguyên thứ tự trong mẫu.')
        options = {'mode': MODES, 'sensitivity': SENSITIVITY}.get(key, POSES)
        code = next((k for k, name in options.items() if name == values.get(f'D{i}')), None)
        if code is None:
            raise ValueError(f'Ô D{i} chưa đúng. Chọn một giá trị trong danh sách của “{label}”.')
        if key in LABELS:
            other = used.get(code)
            if other and {other, key} != {'melee', 'interact'}:
                raise ValueError(f'Ô D{i} trùng cử chỉ với “{LABELS[other]}”. Chỉ Tương tác và Cận chiến được dùng chung.')
            used[code] = key
        profile[key] = code
    return profile


def apply_profile(path, destination=DEFAULT_PATH) -> dict:
    choices = read_profile(path)
    destination = Path(destination)
    profile = HandProfile(destination)
    profile.draft = choices.copy()
    if destination.exists():
        backup = destination.with_suffix('.json.bak')
        tmp = None
        try:
            with NamedTemporaryFile(dir=destination.parent, delete=False) as f:
                tmp = Path(f.name)
                f.write(destination.read_bytes())
            tmp.replace(backup)
        except OSError as exc:
            if tmp:
                tmp.unlink(missing_ok=True)
            raise ValueError('Không thể sao lưu cấu hình cũ. Chưa áp dụng thay đổi.') from exc
    if not profile.save():
        raise ValueError('Không thể ghi cấu hình cử chỉ. Kiểm tra quyền ghi thư mục game.')
    return choices


def main():
    if len(sys.argv) != 2:
        print('Kéo một tệp .xlsx vào ap_dung_cu_chi.bat để áp dụng.')
        return 1
    try:
        choices = apply_profile(sys.argv[1])
    except (ValueError, OSError) as exc:
        print(f'Chưa đổi cử chỉ. {exc}')
        return 1
    print('Đã lưu cử chỉ cho cả bảy dạng. Mở lại game để áp dụng.')
    if choices['melee'] == choices['interact']:
        print('Đứng yên gần trạm để tương tác. Ở xa, cùng cử chỉ sẽ đánh cận chiến.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
