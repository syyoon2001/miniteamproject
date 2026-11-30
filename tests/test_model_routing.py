from types import SimpleNamespace
import unittest
from unittest.mock import patch

from google.genai import types

import main


class ModelRouting(unittest.TestCase):
    def setUp(self):
        settings = patch.object(main, "환경설정_읽기", return_value={
            "OPENAI_API_KEY": "mock", "OPENAI_DEFAULT_MODEL": "shared-openai",
            "GEMINI_API_KEY": "mock", "GEMINI_DEFAULT_MODEL": "shared-gemini",
        })
        settings.start()
        self.addCleanup(settings.stop)

    @patch("openai.OpenAI")
    @patch("google.genai.Client")
    def test_posting_uses_gemini_medium_and_reports_provider_model(self, gemini, openai):
        generate = gemini.return_value.models.generate_content
        generate.return_value = SimpleNamespace(text='{"회사명":"예시"}', model_version="gemini-actual")
        _, provider, model = main.ai_요청("공고 추출", {}, 지정모델=main.공고_추출_모델)
        request = generate.call_args.kwargs
        self.assertEqual(request["model"], "gemini-3.5-flash-lite")
        self.assertEqual(request["config"].thinking_config.thinking_level, types.ThinkingLevel.MEDIUM)
        self.assertEqual(request["config"].response_mime_type, "application/json")
        self.assertEqual((provider, model), ("Gemini", "gemini-actual"))
        openai.assert_not_called()

    @patch("openai.OpenAI")
    @patch("google.genai.Client")
    def test_fixed_models_do_not_fall_back(self, gemini, openai):
        for fixed, other, method in (
            (main.공고_추출_모델, openai, gemini.return_value.models.generate_content),
            (main.자소서_작성_모델, gemini, openai.return_value.responses.create),
        ):
            with self.subTest(model=fixed[1]):
                gemini.reset_mock()
                openai.reset_mock()
                method.side_effect = RuntimeError("provider unavailable")
                with self.assertRaisesRegex(RuntimeError, fixed[1]):
                    main.ai_요청("mock", {}, 지정모델=fixed)
                other.assert_not_called()

    @patch("openai.OpenAI")
    @patch("google.genai.Client")
    def test_common_settings_still_fall_back_without_fixed_reasoning(self, gemini, openai):
        create = openai.return_value.responses.create
        create.side_effect = RuntimeError("provider unavailable")
        generate = gemini.return_value.models.generate_content
        generate.return_value = SimpleNamespace(text='{"의견":"검토"}')
        _, provider, model = main.ai_요청("관점 검토", {})
        self.assertEqual(create.call_args.kwargs["model"], "shared-openai")
        self.assertNotIn("reasoning", create.call_args.kwargs)
        self.assertEqual(provider, "Gemini")
        self.assertEqual(model, "shared-gemini")
        self.assertIsNone(generate.call_args.kwargs["config"].thinking_config)

    @patch("openai.OpenAI")
    def test_apply_revision_uses_terra_and_records_actual_model(self, openai):
        from contextlib import nullcontext
        from unittest.mock import MagicMock

        state = MagicMock()
        stored = {}
        state.setdefault.side_effect = stored.setdefault
        state.get.side_effect = lambda key, default=None: stored.get(key, default)
        state.제안 = {0: {"수정 제안 내용": "경험을 구체적으로 표현"}}
        state.초안 = {0: "[초안]\n안내문을 만들었습니다."}
        state.초안하이라이트 = {}
        state.지원직무 = "운영"
        state.공고요약 = {}
        ui = MagicMock(session_state=state)
        ui.spinner.side_effect = lambda *_: nullcontext()
        create = openai.return_value.responses.create
        create.return_value = SimpleNamespace(
            output_text="[첨삭]\n참석자 안내문을 작성했습니다.", model="terra-actual"
        )
        with patch.object(main, "st", ui), patch.object(main, "_문체_프로필_불러오기", return_value=None):
            main._초안_제안_처리(0, {"질문": "경험을 설명하세요."}, [{"행동": "안내문 작성"}])
        request = create.call_args.kwargs
        self.assertEqual(request["model"], "gpt-6.1-terra")
        self.assertEqual(request["reasoning"], {"effort": "medium"})
        self.assertEqual(stored["사용모델"]["초안 수정·첨삭"], "OpenAI · terra-actual")
