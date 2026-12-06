"""Ekstraksi nomor, gambar soal, dan kunci jawaban dari pasangan PDF."""
import base64
import math
from collections import Counter
from functools import lru_cache
import re
import pymupdf as fitz


def find_question_anchors(doc):
    """Temukan urutan nomor soal terpanjang dan konsisten posisinya pada PDF."""
    candidates = []
    for pno, page in enumerate(doc):
        if pno >= 500:
            break
        pw, ph = page.rect.width, page.rect.height
        words = page.get_text('words', sort=False)
        for w in words:
            x0, y0, x1, y1, token = w[:5]
            token = token.strip().replace('．', '.')
            m = re.fullmatch(r'(\d{1,3})[.)]', token)
            if not m:
                continue
            n = int(m.group(1))
            if n < 1 or n > 300 or y0 < 36 or y1 > ph - 39 or x0 > min(245, pw * 0.46):
                continue
            candidates.append({'number': n, 'page': pno, 'y': y0, 'x': x0, 'y1': y1})
    candidates.sort(key=lambda x: (x['page'], x['y'], x['x']))
    if not candidates:
        return []

    # Utamakan rantai panjang nomor berurutan, dengan margin kiri yang konsisten.
    runs = []
    for i, candidate in enumerate(candidates):
        if candidate['number'] not in (1, 2, 3):
            continue
        run = [candidate]
        last = candidate
        for c in candidates[i + 1:]:
            if c['number'] == last['number'] + 1 and abs(c['x'] - last['x']) < 30:
                run.append(c)
                last = c
            elif c['number'] == 1 and c['page'] > last['page']:
                break
            if len(run) >= 300:
                break
        runs.append(run)
    if not runs:
        return []
    best = max(runs, key=lambda run: (len(run), run[-1]['number'], run[0]['page']))
    if len(best) < 2:
        return []
    # Kunci urutan ketat: angka yang salah urut tidak diterima.
    clean = [best[0]]
    for item in best[1:]:
        if item['number'] == clean[-1]['number'] + 1 and (item['page'], item['y']) > (clean[-1]['page'], clean[-1]['y']):
            clean.append(item)
    return clean


def collect_answer_keys(doc):
    """Baca tabel kunci 2 kolom: nomor lalu huruf A-E dengan koordinat visual."""
    keys = {}
    for page in doc:
        words = sorted(page.get_text('words', sort=False), key=lambda w: (w[1] // 4, w[0]))
        rows = []
        for w in words:
            x0, y0, x1, y1 = w[:4]
            word = str(w[4]).strip().upper()
            center = (y0 + y1) / 2
            match = next((r for r in rows if abs(r[0] - center) < 3.6), None)
            if match:
                match[1].append((x0, word))
            else:
                rows.append([center, [(x0, word)]])
        for _, parts in rows:
            parts.sort(key=lambda t: t[0])
            for j, (x, token) in enumerate(parts):
                m = re.fullmatch(r'(\d{1,3})[.)]?', token)
                if m and j + 1 < len(parts):
                    n = int(m.group(1))
                    if not 1 <= n <= 300:
                        continue
                    x2, answer = parts[j + 1]
                    if x2 - x < 125 and re.fullmatch('[A-E]', answer):
                        keys[n] = answer
                # Tidak semua PDF memisahkan nomor dengan huruf.
                m2 = re.fullmatch(r'(\d{1,3})[.):-]?([A-E])', token)
                if m2:
                    keys[int(m2.group(1))] = m2.group(2)
        # Alternatif: tabel telah menjadi teks satu baris mis. "1 B 16 E".
        for line in page.get_text('text', sort=True).splitlines():
            for m in re.finditer(r'(?<!\w)(\d{1,3})\s*[.):-]?\s+([A-E])(?=\s|$)', line.upper()):
                keys.setdefault(int(m.group(1)), m.group(2))
    return keys


_PAGE_NUMBER = re.compile(r'^(?:(?:halaman|page)\s+)?\d+(?:\s*(?:dari|of|/)\s*\d+)?$', re.I)
_OPTION = re.compile(r'^[a-e][.)](?:\s|$)', re.I)
_LAST_OPTION = re.compile(r'^e[.)](?:\s|$)', re.I)
_APPENDIX = re.compile(r'^(?:lampiran|apendiks|appendix|kunci jawaban)(?:\s*[:.-].*|\s+[\dA-Z]+)?$', re.I)
_TABLE_TITLE = re.compile(r'^(?:tabel|table)\s+\d+\s*[:.]', re.I)
_INK = bytes([1] * 249 + [0] * 7)


def page_lines(page):
    for block in page.get_text('dict', flags=0)['blocks']:
        for line in block.get('lines', []):
            text = ''.join(span['text'] for span in line['spans']).strip()
            if text:
                yield fitz.Rect(line['bbox']), text


def margin_signature(box, text, height):
    if box.y1 < height * .12:
        edge = 'top'
    elif box.y0 > height * .88:
        edge = 'bottom'
    else:
        return None
    if _OPTION.match(text) or re.match(r'^\d+[.)]', text):
        return None
    if text.isdigit() and .05 < box.y0 / height < .95:
        return None
    # Allow running page numbers to change while matching the same margin.
    label = re.sub(r'\d+', '#', text.casefold())
    return edge, round(box.y0 / height * 100), label


def question_clips(doc, anchors):
    first_page = anchors[0]['page']
    first_on_page = {}
    for anchor in anchors:
        first_on_page.setdefault(anchor['page'], anchor['y'])

    lines = {}
    frequency = Counter()
    for pno in range(first_page, len(doc)):
        page = doc[pno]
        lines[pno] = list(page_lines(page))
        signatures = set()
        for box, text in lines[pno]:
            sig = margin_signature(box, text, page.rect.height)
            if sig and (sig[0] != 'top' or box.y1 < first_on_page.get(pno, math.inf)):
                signatures.add(sig)
        frequency.update(signatures)

    @lru_cache(maxsize=2)
    def page_body(pno):
        page = doc[pno]
        width, height = page.rect.width, page.rect.height
        if width * height > 3_000_000 or max(width, height) > 8000:
            raise ValueError('Ukuran halaman PDF tidak didukung.')
        # Raster rows also detect figures, bitmap equations and scanned continuations.
        preview = page.get_pixmap(colorspace=fitz.csGRAY, alpha=False)
        bits = preview.samples.translate(_INK)
        ink = [bits.count(b'\x01', y, y + preview.width)
               for y in range(0, len(bits), preview.width)]
        top, bottom = 0, len(ink)
        for box, text in lines[pno]:
            sig = margin_signature(box, text, height)
            if not sig:
                continue
            if sig[0] == 'top' and frequency[sig] >= 2 and box.y1 < first_on_page.get(pno, math.inf):
                top = max(top, math.ceil(box.y1))
            folio = _PAGE_NUMBER.fullmatch(text) and (not text.isdigit() or box.y0 > height * .95)
            if sig[0] == 'bottom' and (frequency[sig] >= 2 or folio):
                bottom = min(bottom, math.floor(box.y0))
        # A printed rule often directly adjoins the running title or folio.
        if top:
            for y in range(top, min(top + 8, bottom)):
                if ink[y] >= width * .45:
                    top = y + 1
        if bottom < len(ink):
            for y in range(bottom - 1, max(top - 1, bottom - 9), -1):
                if ink[y] >= width * .45:
                    bottom = y
        return top, bottom, ink

    def boundary(anchor):
        top, bottom, ink = page_body(anchor['page'])
        y = min(bottom - 1, max(top, math.floor(anchor['y'])))
        # Put the cut in whitespace above the number, allowing for superscripts.
        for row in range(y - 1, max(top - 1, y - 15), -1):
            if not ink[row]:
                return row
        return max(top, y - 3)

    for idx, anchor in enumerate(anchors):
        following = anchors[idx + 1] if idx + 1 < len(anchors) else None
        last_page = following['page'] if following else len(doc) - 1
        pieces = []
        seen_last_option = False
        for pno in range(anchor['page'], last_page + 1):
            top, bottom, ink = page_body(pno)
            if pno == anchor['page']:
                top = boundary(anchor)
            if following and pno == following['page']:
                bottom = boundary(following)
            appendix = False
            if not following:
                for box, text in sorted(lines[pno], key=lambda item: item[0].y0):
                    if not top <= (box.y0 + box.y1) / 2 < bottom:
                        continue
                    later_page = pno > anchor['page']
                    if ((later_page or seen_last_option) and _APPENDIX.fullmatch(text)
                            or seen_last_option and _TABLE_TITLE.match(text)):
                        bottom = min(bottom, max(top, math.floor(box.y0)))
                        appendix = True
                        break
                    if _LAST_OPTION.match(text):
                        seen_last_option = True
            first = next((y for y in range(top, bottom) if ink[y]), None)
            if first is not None:
                last = next(y for y in range(bottom - 1, first - 1, -1) if ink[y])
                clip = fitz.Rect(0, max(top, first - 6), doc[pno].rect.width, min(bottom, last + 7))
                pieces.append((pno, clip))
            if appendix:
                break
        if not pieces:
            raise ValueError(f"Gambar soal {anchor['number']} tidak dapat dibaca.")
        yield pieces


def render_card(doc, pieces):
    matrix = fitz.Matrix(1.95, 1.95)
    sizes = [(clip * matrix).irect for _, clip in pieces]
    gap = 12
    width = max(rect.width for rect in sizes)
    height = sum(rect.height for rect in sizes) + gap * (len(sizes) - 1)
    if width * height > 16_000_000 or max(width, height) > 32_000:
        raise ValueError('Gambar satu soal terlalu besar. Periksa nomor soal dan batas halaman PDF.')
    canvas = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, width, height), False)
    canvas.clear_with(255)
    offset = 0
    for pno, clip in pieces:
        pix = doc[pno].get_pixmap(matrix=matrix, clip=clip, colorspace=fitz.csRGB, alpha=False)
        pix.set_origin(0, offset)
        canvas.copy(pix, pix.irect)
        offset += pix.height + gap
    return canvas


def render_questions(doc, anchors, keys):
    rendered = []
    total_bytes = 0
    for anchor, pieces in zip(anchors, question_clips(doc, anchors)):
        pix = render_card(doc, pieces)
        raw = pix.tobytes('jpeg', jpg_quality=87)
        total_bytes += len(raw)
        if total_bytes > 24 * 1024 * 1024:
            raise ValueError('Paket terlalu besar. Pisahkan PDF menjadi beberapa bagian.')
        rendered.append({
            'number': anchor['number'],
            'page': anchor['page'] + 1,
            'key': keys.get(anchor['number'], ''),
            'image': 'data:image/jpeg;base64,' + base64.b64encode(raw).decode('ascii'),
            'imageWidth': pix.width,
            'imageHeight': pix.height,
        })
    return rendered


def parse_files(soal_bytes, kunci_bytes):
    if not soal_bytes.startswith(b'%PDF-') or not kunci_bytes.startswith(b'%PDF-'):
        raise ValueError('File soal dan file kunci harus berformat PDF yang valid.')
    with fitz.open(stream=soal_bytes, filetype='pdf') as doc, fitz.open(stream=kunci_bytes, filetype='pdf') as answer_doc:
        if doc.needs_pass or answer_doc.needs_pass:
            raise ValueError('PDF dilindungi password. Gunakan PDF yang tidak terkunci.')
        if max(len(doc), len(answer_doc)) > 500:
            raise ValueError('Batas setiap dokumen adalah 500 halaman.')
        anchors = find_question_anchors(doc)
        if not anchors:
            raise ValueError('Tidak menemukan rangkaian nomor soal yang berurutan. Pastikan PDF punya teks yang bisa diseleksi (bukan scan murni).')
        keys = collect_answer_keys(answer_doc)
        if not keys:
            raise ValueError('Kunci jawaban A-E tidak terdeteksi. Pastikan tabel kunci dalam PDF berupa teks yang dapat diseleksi.')
        questions = render_questions(doc, anchors, keys)
    missing = [q['number'] for q in questions if not q['key']]
    return {
        'questions': questions, 'missing': missing,
        'total': len(questions), 'matched': len(questions) - len(missing),
        'keysFound': len(keys),
        'warnings': ([f'Kunci untuk nomor {", ".join(map(str, missing))} belum terdeteksi. Bisa diisi manual di web.'] if missing else []),
    }


