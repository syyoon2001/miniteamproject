import unittest

from streamlit.testing.v1 import AppTest


class PostingFallback(unittest.TestCase):
    def analysis(self, *, gemini_response=None, gemini_error=False, luna_error=False):
        app = AppTest.from_string(
            "import json\n"
            "from types import SimpleNamespace\n"
            "from unittest.mock import patch\n"
            "import main as ui\n"
            "state = ui.st.session_state\n"
            "state.setdefault('공고URL', '')\n"
            "state.setdefault('지원직무', '')\n"
            "state.setdefault('공고요약', {})\n"
            "state.setdefault('호출', [])\n"
            "state.setdefault('컨트롤패널열림', True)\n"
            "설정 = {'GEMINI_API_KEY': 'mock', 'OPENAI_API_KEY': 'mock'}\n"
            "def gemini_request(**kwargs):\n"
            "    시스템, payload = kwargs['contents'].split('\\n\\n작업 및 자료:\\n', 1)\n"
            "    요청 = {**json.loads(payload), '시스템': 시스템}\n"
            "    state.호출.append((kwargs['model'], kwargs['config'].thinking_config.thinking_level.value, 요청))\n"
            f"    if {gemini_error!r}: raise RuntimeError('mock transport error')\n"
            f"    return SimpleNamespace(text={gemini_response!r}, model_version='gemini-response-model')\n"
            "def openai_request(**kwargs):\n"
            "    요청 = {**json.loads(kwargs['input']), '시스템': kwargs['instructions']}\n"
            "    state.호출.append((kwargs['model'], kwargs['reasoning']['effort'], 요청))\n"
            "    if '공식자료' in 요청['자료']:\n"
            "        결과 = {'직무 개요': '출고 일정을 조율합니다.'}\n"
            "        모델 = 'luna-insight-model'\n"
            "    else:\n"
            f"        if {luna_error!r}: raise RuntimeError('mock transport error')\n"
            "        결과 = {'회사명': 'Luna 추출 기업', '지원 직무': '운영', '주요 업무': '출고 일정 조율', '자격 요건': '', '우대 조건': ''}\n"
            "        모델 = 'luna-response-model'\n"
            "    return SimpleNamespace(output_text=json.dumps(결과), model=모델, status='completed')\n"
            "with patch.object(ui, '공고_본문_가져오기', return_value='예시 공고 본문'), "
            "patch.object(ui, '환경설정_읽기', return_value=설정), "
            "patch('google.genai.Client') as gemini, patch('openai.OpenAI') as openai:\n"
            "    gemini.return_value.models.generate_content.side_effect = gemini_request\n"
            "    openai.return_value.responses.create.side_effect = openai_request\n"
            "    ui._공고_화면()\n"
            "    ui._컨트롤_패널()\n"
        ).run()
        app.text_input(key="공고입력주소").set_value("https://example.com/posting")
        app.text_input(key="공고입력직무").set_value("운영")
        next(버튼 for 버튼 in app.button if 버튼.label == "채용 공고 분석하기").click().run()
        self.assertFalse(app.exception)
        return app

    def test_uses_gemini_extraction_when_its_response_is_valid(self):
        app = self.analysis(
            gemini_response='{"회사명":"Gemini 추출 기업","지원 직무":"운영","주요 업무":"","자격 요건":"","우대 조건":""}',
        )
        self.assertFalse(app.error)
        self.assertEqual(next(편집 for 편집 in app.text_area if 편집.label == "회사명").value, "Gemini 추출 기업")
        호출 = app.session_state["호출"]
        self.assertEqual(len(호출), 2)
        self.assertEqual(호출[0][:2], ("gemini-3.5-flash-lite", "MEDIUM"))
        self.assertIn("공식자료", 호출[1][2]["자료"])
        self.assertEqual(app.session_state["사용모델"]["공고 분석"], "Gemini · gemini-response-model")

    def test_reuses_exact_extraction_request_once_with_luna(self):
        for 설정 in (
            {"gemini_error": True},
            {"gemini_response": "JSON이 아닌 응답"},
            {"gemini_response": '{"예상하지 않은 항목":"다른 형식"}'},
        ):
            with self.subTest(설정=설정):
                app = self.analysis(**설정)
                self.assertFalse(app.error)
                (gemini, luna, 인사이트) = app.session_state["호출"]
                self.assertEqual(gemini[:2], ("gemini-3.5-flash-lite", "MEDIUM"))
                self.assertEqual(luna[:2], ("gpt-6-luna", "medium"))
                self.assertEqual(gemini[2], luna[2])
                self.assertEqual(luna[2]["자료"]["공고본문"], "예시 공고 본문")
                self.assertEqual(luna[2]["자료"]["지원직무"], "운영")
                self.assertIn("공식자료", 인사이트[2]["자료"])
                self.assertEqual(next(편집 for 편집 in app.text_area if 편집.label == "회사명").value, "Luna 추출 기업")
                self.assertEqual(app.session_state["사용모델"]["공고 분석"], "OpenAI · luna-response-model")
                로그 = [항목 for 항목 in app.session_state["실행로그"] if 항목["작업"] == "공고 분석"]
                self.assertTrue(any(항목.get("전환 사유") for 항목 in 로그))
                self.assertTrue(any(
                    항목["모델"] == "OpenAI · luna-response-model" and 항목["결과"] == "성공"
                    for 항목 in 로그
                ))
                패널 = " ".join(항목.value for 항목 in [*app.caption, *app.markdown])
                self.assertIn("전환 사유", 패널)
                self.assertIn("luna-response-model", 패널)

    def test_shows_existing_posting_error_after_both_models_fail(self):
        app = self.analysis(gemini_error=True, luna_error=True)
        self.assertTrue(any(오류.value.startswith("공고 분석 실패") for 오류 in app.error))
        self.assertNotIn("임시공고", app.session_state)
        gemini, luna = app.session_state["호출"]
        self.assertEqual(gemini[2], luna[2])
        self.assertEqual(luna[:2], ("gpt-6-luna", "medium"))
        로그 = [항목 for 항목 in app.session_state["실행로그"] if 항목["작업"] == "공고 분석"]
        self.assertTrue(any(항목.get("전환 사유") for 항목 in 로그))
        self.assertTrue(any(
            항목["모델"] == "OpenAI · gpt-6-luna" and 항목["결과"] == "실패"
            for 항목 in 로그
        ))
