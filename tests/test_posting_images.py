import base64
from io import BytesIO
from textwrap import dedent
import unittest

from PIL import Image
from streamlit.testing.v1 import AppTest


POSTING_URL = "https://example.com/jobs/operations"
IMAGE_URL = "https://example.com/media/posting.png"
ROLE = "출고 운영"
BODY = "출고 운영 업무는 주문을 검토하고 배송 일정을 조율합니다. " * 5


def _png(color):
    output = BytesIO()
    Image.new("RGB", (500, 700), color).save(output, format="PNG")
    return output.getvalue()


class PostingImages(unittest.TestCase):
    def make_app(self, html, *, image=None, fail_gemini=False):
        encoded_image = base64.b64encode(image).decode() if image is not None else None
        app = AppTest.from_string(dedent(f"""\
            import base64
            from email.message import Message
            from io import BytesIO
            import json
            from types import SimpleNamespace
            from unittest.mock import patch
            from urllib.error import URLError

            import main as ui

            state = ui.st.session_state
            state.setdefault('공고URL', '')
            state.setdefault('지원직무', '')
            state.setdefault('공고요약', {{}})
            state.setdefault('검증주소', [])
            state.setdefault('다운로드주소', [])
            state.setdefault('모델요청', [])

            html = {html!r}
            encoded_image = {encoded_image!r}

            def validate(address):
                state.검증주소.append(address)
                return address

            def download(request, timeout):
                address = request.full_url
                state.다운로드주소.append(address)
                headers = Message()
                if address == {POSTING_URL!r}:
                    headers['Content-Type'] = 'text/html; charset=utf-8'
                    body = html.encode('utf-8')
                elif address == {IMAGE_URL!r} and encoded_image is not None:
                    headers['Content-Type'] = 'image/png'
                    body = base64.b64decode(encoded_image)
                else:
                    raise URLError('이미지를 읽을 수 없습니다.')
                headers['Content-Length'] = str(len(body))
                response = BytesIO(body)
                response.headers = headers
                response.geturl = lambda: address
                return response

            def gemini_request(**kwargs):
                contents = kwargs['contents']
                if isinstance(contents, str):
                    text, images = contents, []
                else:
                    parts = contents.parts
                    text = next(part.text for part in parts if part.text)
                    images = [(part.inline_data.mime_type, part.inline_data.data)
                              for part in parts if part.inline_data]
                if '\\n\\n작업 및 자료:\\n' in text:
                    text = text.split('\\n\\n작업 및 자료:\\n', 1)[1]
                state.모델요청.append((kwargs['model'], json.loads(text), images))
                if {fail_gemini!r}:
                    raise RuntimeError('Gemini 전송 실패')
                return SimpleNamespace(text='{{"회사명":"예시 기업","주요 업무":"출고 조율"}}',
                                       model_version='test-gemini')

            def luna_request(**kwargs):
                payload = kwargs['input']
                if isinstance(payload, str):
                    text, images = payload, []
                else:
                    content = payload[0]['content']
                    text = next(part['text'] for part in content if part['type'] == 'input_text')
                    images = []
                    for part in content:
                        if part['type'] == 'input_image':
                            prefix, encoded = part['image_url'].split(',', 1)
                            mime_type = prefix.removeprefix('data:').split(';', 1)[0]
                            images.append((mime_type, base64.b64decode(encoded)))
                request = json.loads(text)
                state.모델요청.append((kwargs['model'], request, images))
                result = {{'회사명': '예시 기업', '주요 업무': '출고 조율'}} if '공식자료' not in request['자료'] else {{'직무 개요': '출고 조율'}}
                return SimpleNamespace(output_text=json.dumps(result), model='test-luna',
                                       status='completed')

            with patch.object(ui, '_공고_URL_검증', side_effect=validate), patch.object(
                ui, 'build_opener', return_value=SimpleNamespace(open=download)
            ), patch.object(ui, '환경설정_읽기', return_value={{'GEMINI_API_KEY': 'mock', 'OPENAI_API_KEY': 'mock'}}), patch(
                'google.genai.Client'
            ) as gemini, patch('openai.OpenAI') as openai:
                gemini.return_value.models.generate_content.side_effect = gemini_request
                openai.return_value.responses.create.side_effect = luna_request
                ui._공고_화면()
        """)).run()
        self.assertFalse(app.exception)
        return app

    def analyze(self, app):
        app.text_input(key="공고입력주소").set_value(POSTING_URL)
        app.text_input(key="공고입력직무").set_value(ROLE)
        next(button for button in app.button if button.label == "채용 공고 분석하기").click().run()
        self.assertFalse(app.exception)

    def submit(self, app):
        self.analyze(app)
        self.assertFalse(app.error)
        self.assertEqual(next(field for field in app.text_area if field.label == "회사명").value, "예시 기업")

    def test_text_posting_keeps_existing_text_payload(self):
        app = self.make_app(f"<main><p>{BODY}</p></main>")
        self.submit(app)
        모델, 요청, 이미지 = app.session_state["모델요청"][0]
        self.assertEqual(모델, "gemini-3.5-flash-lite")
        self.assertIn(BODY.strip(), 요청["자료"]["공고본문"])
        self.assertEqual(요청["자료"]["지원직무"], ROLE)
        self.assertEqual(이미지, [])
        self.assertEqual(app.session_state["다운로드주소"], [POSTING_URL])

    def test_image_only_posting_validates_and_passes_body_image(self):
        이미지원본 = _png("navy")
        app = self.make_app("""
            <header><img src="/media/logo.png" alt="회사 로고"></header>
            <main>
                <img src="/media/posting.png" alt="채용공고">
                <img src="/media/ad.png" alt="광고">
            </main>
        """, image=이미지원본)
        self.submit(app)
        모델, 요청, 이미지 = app.session_state["모델요청"][0]
        self.assertEqual(모델, "gemini-3.5-flash-lite")
        self.assertEqual(요청["자료"]["지원직무"], ROLE)
        self.assert_image(이미지, "navy")
        self.assertEqual(app.session_state["다운로드주소"], [POSTING_URL, IMAGE_URL])
        self.assertIn(IMAGE_URL, app.session_state["검증주소"])
        self.assertEqual(next(field for field in app.text_area if field.label == "우대 조건").value, "")

    def test_mixed_posting_sends_same_text_and_image_to_luna(self):
        app = self.make_app(
            f'<article><p>{BODY}</p><img src="/media/posting.png" alt="채용 상세"></article>',
            image=_png("green"),
            fail_gemini=True,
        )
        self.submit(app)
        gemini, luna = app.session_state["모델요청"][:2]
        self.assertEqual((gemini[0], luna[0]), ("gemini-3.5-flash-lite", "gpt-6-luna"))
        self.assertEqual(gemini[1:], luna[1:])
        self.assertIn(BODY.strip(), luna[1]["자료"]["공고본문"])
        self.assert_image(luna[2], "green")

    def test_capture_is_used_when_posting_image_cannot_be_downloaded(self):
        app = self.make_app('<main><img src="/media/posting.png" alt="채용공고"></main>')
        app.file_uploader(key="공고캡처").upload("capture.png", _png("maroon"), "image/png")
        self.submit(app)
        self.assert_image(app.session_state["모델요청"][0][2], "maroon")
        self.assertIn(IMAGE_URL, app.session_state["다운로드주소"])

    def assert_image(self, images, expected_color):
        self.assertEqual(len(images), 1)
        mime, data = images[0]
        self.assertTrue(mime.startswith("image/"))
        with Image.open(BytesIO(data)).convert("RGB") as image:
            with Image.new("RGB", (1, 1), expected_color) as swatch:
                pixels = zip(image.getpixel((0, 0)), swatch.getpixel((0, 0)))
                self.assertTrue(all(abs(actual - expected) <= 2 for actual, expected in pixels))

