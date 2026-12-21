"""Read and apply temporary gesture spreadsheets without Excel or a live profile."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ap_dung_cu_chi import apply_profile, read_profile


LABELS = ('Số tay', 'Độ nhạy kéo', 'Biến hình', 'Bắn', 'Chiêu riêng', 'Đỡ đòn',
          'Lướt', 'Cận chiến', 'Tương tác', 'Nhật ký / bảng tập')
VALUES = ('Một tay', 'Nhạy', 'Rock', 'Tay súng', 'Chữ L', 'Xòe', 'Cái lên', 'OK', 'Chụm', 'Hi')
PROFILE = dict(mode='one', sensitivity='high', transform='rock', shoot='gun', special='ell',
               guard='open', dash='thumb', melee='ok', interact='pinch', journal='hi')
SS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG = 'http://schemas.openxmlformats.org/package/2006'


def workbook(path, edits=None, *, shared=False, sheet='DieuKhien'):
    # Put the editable sheet second to exercise lookup by name and relationship.
    strings, rows = [], []
    for n, pair in enumerate(zip(LABELS, VALUES), 6):
        cells = []
        for col, value in zip('BD', pair):
            ref = f'{col}{n}'
            value = (edits or {}).get(ref, value)
            if value is None:
                continue
            if shared:
                if value not in strings:
                    strings.append(value)
                cells.append(f'<c r="{ref}" t="s"><v>{strings.index(value)}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(value)}</t></is></c>')
        rows.append(f'<row r="{n}">{"".join(cells)}</row>')
    parts = [('workbook.xml', 'sheet.main'), ('worksheets/sheet1.xml', 'worksheet'),
             ('worksheets/sheet2.xml', 'worksheet')]
    if shared:
        parts.append(('sharedStrings.xml', 'sharedStrings'))
    overrides = ''.join(f'<Override PartName="/xl/{name}" ContentType="application/vnd.'
                        f'openxmlformats-officedocument.spreadsheetml.{kind}+xml"/>' for name, kind in parts)
    links = ''.join(f'<Relationship Id="rId{i}" Type="{REL}/{kind}" Target="{name}"/>'
                    for i, (name, kind) in enumerate(parts[1:], 1))
    with ZipFile(path, 'w', ZIP_DEFLATED) as book:
        book.writestr('[Content_Types].xml', f'<Types xmlns="{PKG}/content-types">'
                      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                      f'<Default Extension="xml" ContentType="application/xml"/>{overrides}</Types>')
        book.writestr('_rels/.rels', f'<Relationships xmlns="{PKG}/relationships">'
                      f'<Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        book.writestr('xl/workbook.xml', f'<workbook xmlns="{SS}" xmlns:r="{REL}"><sheets>'
                      '<sheet name="HuongDan" sheetId="1" r:id="rId1"/>'
                      f'<sheet name="{sheet}" sheetId="2" r:id="rId2"/></sheets></workbook>')
        book.writestr('xl/_rels/workbook.xml.rels', f'<Relationships xmlns="{PKG}/relationships">{links}</Relationships>')
        book.writestr('xl/worksheets/sheet1.xml', f'<worksheet xmlns="{SS}"><sheetData/></worksheet>')
        book.writestr('xl/worksheets/sheet2.xml', f'<worksheet xmlns="{SS}"><sheetData>{"".join(rows)}</sheetData></worksheet>')
        if shared:
            table = ''.join(f'<si><t>{escape(s)}</t></si>' for s in strings)
            book.writestr('xl/sharedStrings.xml', f'<sst xmlns="{SS}">{table}</sst>')


class GestureExcelTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.book = Path(folder.name) / 'cu_chi.xlsx'
        self.dest = self.book.with_name('gesture-overrides.json')
        self.backup = self.dest.with_suffix('.json.bak')
        self.old = json.dumps(dict(PROFILE, mode='two')).encode()
        self.dest.write_bytes(self.old)

    def assert_rejected(self):
        with self.assertRaises(ValueError):
            read_profile(self.book)
        with self.assertRaises(ValueError):
            apply_profile(self.book, destination=self.dest)
        self.assertEqual(self.dest.read_bytes(), self.old)
        self.assertFalse(self.backup.exists())

    def test_inline_cells_and_custom_swapped_poses(self):
        workbook(self.book)
        self.assertEqual(read_profile(self.book), PROFILE)
        self.assertEqual(self.dest.read_bytes(), self.old)
        self.assertEqual(apply_profile(self.book, destination=self.dest), PROFILE)
        self.assertEqual(json.loads(self.dest.read_text(encoding='utf8')), PROFILE)
        self.assertEqual(self.backup.read_bytes(), self.old)

    def test_shared_strings_and_other_hand_modes(self):
        for mode, key, speed, level in [('Hai tay', 'two', 'Chậm', 'low'), ('Tự động', 'auto', 'Vừa', 'normal')]:
            with self.subTest(mode=mode):
                workbook(self.book, {'D6': mode, 'D7': speed}, shared=True)
                self.assertEqual(read_profile(self.book), dict(PROFILE, mode=key, sensitivity=level))

    def test_melee_and_interact_can_share_a_pose(self):
        workbook(self.book, {'D14': 'OK'}, shared=True)
        expected = dict(PROFILE, interact='ok')
        self.dest.unlink()
        self.assertEqual(apply_profile(self.book, destination=self.dest), expected)
        self.assertEqual(json.loads(self.dest.read_text(encoding='utf8')), expected)

    def test_all_other_duplicate_pairs_are_rejected(self):
        for first in range(8, 15):
            for second in range(first + 1, 16):
                if (first, second) == (13, 14):
                    continue
                with self.subTest(first=first, second=second):
                    workbook(self.book, {f'D{second}': VALUES[first - 6]})
                    self.assert_rejected()
        workbook(self.book, {'D13': 'Rock', 'D14': 'Rock'})
        self.assert_rejected()

    def test_wrong_sheet_missing_cells_bad_labels_and_invalid_choices(self):
        workbook(self.book, sheet='DieuKhienCu')
        self.assert_rejected()
        for change in [{'B6': 'Độ nhạy kéo'}, {'B15': None}, {'D12': None}, {'D6': 'Một'},
                       {'D7': 'Rất nhanh'}, {'D8': 'Trỏ'}, {'D13': 'Nắm'}, {'D14': ''}]:
            with self.subTest(change=change):
                workbook(self.book, change)
                self.assert_rejected()


    @staticmethod
    def gesture(profile, solo, context, pose):
        return profile.adapt(dict(has_L=True, has_R=True, warning=False, solo=solo,
                                  left_gesture=pose if solo else 'none', right_gesture=pose,
                                  gesture_context=context))

    def test_shared_ok_requires_release_on_context_change(self):
        from v41_hand_profile import HandProfile
        for solo, mode in ((True, 'Một tay'), (False, 'Hai tay')):
            workbook(self.book, {'D6': mode, 'D14': 'OK'}, shared=True)
            expected = apply_profile(self.book, destination=self.dest)
            for start, end, first, second in [('COMBAT', 'INTERACTION', 'fist', 'pinch'),
                                              ('INTERACTION', 'COMBAT', 'pinch', 'fist')]:
                with self.subTest(solo=solo, start=start):
                    profile = HandProfile(self.dest)
                    self.assertEqual(profile.draft, expected)
                    event = self.gesture(profile, solo, start, 'ok')
                    self.assertEqual(event['right_gesture'], first)
                    for _ in range(5):
                        held = self.gesture(profile, solo, end, 'ok')
                        self.assertEqual(held['right_gesture'], 'none')
                        self.assertNotIn(held['left_gesture'], ('pinch', 'fist'))
                    self.gesture(profile, solo, end, 'open')
                    self.assertEqual(self.gesture(profile, solo, end, 'ok')['right_gesture'], second)

    def test_default_gestures_with_no_import(self):
        from v41_hand_profile import HandProfile
        for solo, punch in ((True, 'ok'), (False, 'fist')):
            with self.subTest(solo=solo):
                profile = HandProfile(self.book.with_name('not-imported.json'))
                attack = self.gesture(profile, solo, 'COMBAT', punch)
                self.assertEqual(attack['right_gesture'], 'fist')
                use = self.gesture(profile, solo, 'INTERACTION', 'pinch')
                self.assertEqual(use['right_gesture'], 'pinch')

