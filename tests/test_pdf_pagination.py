"""Regression tests for question images spanning page breaks."""
import unittest

import pymupdf as fitz

from backend.pdf_import import find_question_anchors, question_clips, render_card


class PaginatedQuestionsTest(unittest.TestCase):
    def setUp(self):
        self.doc = fitz.open()
        self.addCleanup(self.doc.close)

    def page(self):
        page = self.doc.new_page(width=340, height=480)
        page.insert_text((180, 22), 'Exam PAI')
        page.draw_line((20, 27), (320, 27), width=2)
        page.draw_line((20, 450), (320, 450), width=2)
        page.insert_text((180, 465), f'Halaman {len(self.doc)} dari 6')
        return page

    def test_continuations_keep_text_graphics_and_last_question(self):
        page = self.page()
        page.insert_text((32, 65), '1. Soal pertama')
        page.insert_text((58, 416), 'Awal pertanyaan')
        page = self.page()
        page.draw_rect((52, 120, 270, 220), fill=(1, 0, 0))
        self.page()  # Only a running title and footer.
        page = self.page()
        page.insert_text((58, 55), 'a. Pilihan pada halaman berikut')
        page.insert_text((58, 77), 'e. Pilihan terakhir')
        page.insert_text((32, 125), '2. Soal kedua')
        page.insert_text((58, 425), 'e. Pilihan yang berlanjut')
        page = self.page()
        page.insert_text((58, 55), 'lanjutan pilihan terakhir')
        page.draw_rect((52, 74, 270, 92), fill=(0, 0, 1))
        page = self.page()
        page.insert_text((40, 65), 'Tabel 1: Standard Normal Distribution')

        anchors = find_question_anchors(self.doc)
        first, second = list(question_clips(self.doc, anchors))
        self.assertEqual([p for p, _ in first], [0, 1, 3])
        self.assertEqual([p for p, _ in second], [3, 4])
        self.assertLessEqual(first[-1][1].y1, second[0][1].y0)
        self.assertTrue(first[0][1].contains(fitz.Point(60, 413)))
        self.assertTrue(first[-1][1].contains(fitz.Point(60, 74)))
        self.assertTrue(second[-1][1].contains(fitz.Point(60, 52)))
        for parts, color in ((first, (255, 0, 0)), (second, (0, 0, 255))):
            for _, rect in parts:
                self.assertGreater(rect.y0, 28)
                self.assertLess(rect.y1, 449)
            image = render_card(self.doc, parts)
            self.assertIn(bytes(color) * 100, image.samples)

    def test_clean_page_break_and_single_page_document(self):
        page = self.page()
        page.insert_text((32, 65), '1. Satu')
        page.insert_text((32, 88), '2. Dua')
        only = list(question_clips(self.doc, find_question_anchors(self.doc)))
        self.assertEqual([[p for p, _ in parts] for parts in only], [[0], [0]])
        page = self.page()
        page.insert_text((32, 65), '3. Tiga')
        parts = list(question_clips(self.doc, find_question_anchors(self.doc)))
        self.assertEqual([[p for p, _ in piece] for piece in parts], [[0], [0], [1]])
