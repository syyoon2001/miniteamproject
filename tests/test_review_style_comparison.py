import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from streamlit.testing.v1 import AppTest

import main


class ReviewStyleComparison(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Path(folder.name)
        self.profile = {field: "짧고 차분하며 합니다체를 씁니다." for field in main.문체_분석_항목}

    def open_panel(self, *, has_profile):
        if has_profile:
            (self.store / "style_profile.json").write_text(json.dumps({
                "profile": self.profile, "sample_hash": "test", "model": "mock", "updated_at": "2026-11-30",
            }, ensure_ascii=False), encoding="utf-8")
        app = AppTest.from_string(
            "from pathlib import Path\n"
            "from unittest.mock import patch\n"
            "import main as ui\n"
            "state = ui.st.session_state\n"
            "state.setdefault('문항들', [{'질문': '경험을 설명하세요.', '제한': 0}])\n"
            "state.setdefault('초안', {0: '[제목]\\n이전 저장 본문입니다.'})\n"
            "state.setdefault('추천', {0: [{'제목': '행사 운영'}]})\n"
            "state.setdefault('선택', {0: [0]})\n"
            "state.setdefault('제안', {})\n"
            "state.setdefault('초안하이라이트', {})\n"
            "state.setdefault('공고요약', {})\n"
            "state.setdefault('지원직무', '운영')\n"
            "state.setdefault('호출', [])\n"
            "def mock_call(task, 자료, JSON출력=True, **kwargs):\n"
            "    state.호출.append((task, 자료, JSON출력, kwargs))\n"
            "    if not JSON출력:\n"
            "        return {'초안': '[수정]\\n최종 생성 본문입니다.'}\n"
            "    result = {'보완할 점': '행동 설명을 중심으로 보완하세요.'} if '관점' in 자료 else {}\n"
            "    if '문체프로필' in 자료:\n"
            "        result['문체 비교'] = {'종결 표현': {'차이': '프로필보다 종결 표현이 다양합니다.', "
            "                                      '개선 제안': '합니다체로 통일하세요.'}}\n"
            "    return result\n"
            f"with patch.object(ui, '프로젝트_저장폴더', Path({str(self.store)!r})), "
            "patch.object(ui, '_AI_호출', side_effect=mock_call):\n"
            "    ui._작성_화면()\n"
        ).run()
        self.assertFalse(app.exception)
        return app

    def review_current_edit(self, app):
        app.button(key="초안작업_0_관점별 검토").click().run()
        app.radio[0].set_value("실무자 관점").run()
        app.text_area(key="초안입력_0").set_value("직접 수정한 최신 본문입니다.")
        app.button(key="검토_0").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["초안"][0], "[제목]\n이전 저장 본문입니다.")

    def test_perspective_review_compares_latest_edit_against_saved_profile(self):
        app = self.open_panel(has_profile=True)
        self.review_current_edit(app)
        ((task, 자료, json_output, options),) = app.session_state["호출"]
        self.assertTrue(json_output)
        self.assertEqual(options["단계"], "초안 관점 검토")
        self.assertEqual(자료["초안"], "직접 수정한 최신 본문입니다.")
        self.assertEqual(자료["문체프로필"], self.profile)
        for 항목 in ("어휘", "어조", "문장 길이", "종결 표현", "문단 구성"):
            self.assertIn(항목, task)
        feedback = [item.value for item in app.markdown]
        self.assertIn("행동 설명을 중심으로 보완하세요.", feedback)
        self.assertIn("프로필보다 종결 표현이 다양합니다.", feedback)
        self.assertIn("합니다체로 통일하세요.", feedback)

    def test_applying_feedback_compares_result_instead_of_original(self):
        app = self.open_panel(has_profile=True)
        self.review_current_edit(app)
        app.button(key="제안반영_0").click().run()
        self.assertFalse(app.exception)
        _, 생성, 비교 = app.session_state["호출"]
        self.assertFalse(생성[2])
        self.assertEqual(생성[1]["기존초안"], "직접 수정한 최신 본문입니다.")
        style_prompt = (main.폴더 / "model_test" / "prompts" / "essay_style_addon.txt").read_text(encoding="utf-8")
        self.assertIn(style_prompt, 생성[0])
        self.assertEqual(생성[1]["문체프로필"], self.profile)
        self.assertTrue(비교[2])
        self.assertEqual(비교[3]["단계"], "초안 관점 검토")
        self.assertEqual(비교[1]["문체프로필"], self.profile)
        self.assertIn("최종 생성 본문입니다.", 비교[1]["초안"])
        self.assertNotIn("직접 수정한 최신 본문입니다.", 비교[1]["초안"])
        self.assertEqual(app.session_state["초안"][0], "[수정]\n최종 생성 본문입니다.")
        self.assertEqual(
            app.session_state["문체재검토결과"][0]["초안"],
            "[수정]\n최종 생성 본문입니다.",
        )
        feedback = [item.value for item in app.markdown]
        self.assertIn("#### 수정 후 문체 재검토", feedback)
        self.assertIn("합니다체로 통일하세요.", feedback)

    def test_missing_profile_keeps_general_review_and_revision(self):
        app = self.open_panel(has_profile=False)
        self.review_current_edit(app)
        feedback = [item.value for item in app.markdown]
        self.assertIn("행동 설명을 중심으로 보완하세요.", feedback)
        self.assertNotIn("합니다체로 통일하세요.", feedback)
        app.button(key="제안반영_0").click().run()
        self.assertFalse(app.exception)
        검토, 생성 = app.session_state["호출"]
        self.assertTrue(검토[2])
        self.assertFalse(생성[2])
        self.assertNotIn("문체프로필", 검토[1])
        self.assertNotIn("문체프로필", 생성[1])
        self.assertNotIn("#### 수정 후 문체 재검토", [item.value for item in app.markdown])

    def test_direct_edit_save_runs_style_rereview_and_hides_when_text_changes(self):
        app = self.open_panel(has_profile=True)
        app.text_area(key="초안입력_0").set_value("직접 수정해 저장할 본문입니다.").run()
        app.button(key="초안편집저장_0").click().run()
        self.assertFalse(app.exception)
        ((task, 자료, json_output, options),) = app.session_state["호출"]
        self.assertTrue(json_output)
        self.assertEqual(options["단계"], "초안 관점 검토")
        self.assertEqual(자료["초안"], "직접 수정해 저장할 본문입니다.")
        self.assertEqual(자료["문체프로필"], self.profile)
        self.assertIn("문체 비교", task)
        self.assertIn("#### 수정 후 문체 재검토", [item.value for item in app.markdown])
        self.assertIn("합니다체로 통일하세요.", [item.value for item in app.markdown])

        app.text_area(key="초안입력_0").set_value("다시 바꾼 미저장 본문입니다.").run()
        self.assertNotIn("#### 수정 후 문체 재검토", [item.value for item in app.markdown])

    def test_consistent_style_rereview_shows_consistency_message_and_passes_profile_to_shorten(self):
        (self.store / "style_profile.json").write_text(json.dumps({
            "profile": self.profile, "sample_hash": "test", "model": "mock", "updated_at": "2026-11-30",
        }, ensure_ascii=False), encoding="utf-8")
        app = AppTest.from_string(
            "from pathlib import Path\n"
            "from unittest.mock import patch\n"
            "import main as ui\n"
            "state = ui.st.session_state\n"
            "state.setdefault('문항들', [{'질문': '경험을 설명하세요.', '제한': 0}])\n"
            "state.setdefault('초안', {0: '[제목]\\n이전 저장 본문입니다.'})\n"
            "state.setdefault('추천', {0: [{'제목': '행사 운영'}]})\n"
            "state.setdefault('선택', {0: [0]})\n"
            "state.setdefault('제안', {})\n"
            "state.setdefault('초안하이라이트', {})\n"
            "state.setdefault('공고요약', {})\n"
            "state.setdefault('지원직무', '운영')\n"
            "state.setdefault('호출', [])\n"
            "def mock_call(task, 자료, JSON출력=True, **kwargs):\n"
            "    state.호출.append((task, 자료, JSON출력, kwargs))\n"
            "    if '작업' in 자료:\n"
            "        return {'분석 주제': '줄이기', '기존 초안에서 확인한 점': '확인', '수정 제안 내용': '줄여 보세요.'}\n"
            "    return {'문체 비교': {}}\n"
            f"with patch.object(ui, '프로젝트_저장폴더', Path({str(self.store)!r})), "
            "patch.object(ui, '_AI_호출', side_effect=mock_call):\n"
            "    ui._작성_화면()\n"
        ).run()
        app.button(key="초안작업_0_줄이기 / 강조").click().run()
        app.radio[0].set_value("줄이기").run()
        app.button(key="수정실행_0").click().run()
        self.assertFalse(app.exception)
        (_, 수정자료, _, 수정옵션), = app.session_state["호출"]
        self.assertEqual(수정옵션["단계"], "초안 수정·첨삭")
        self.assertEqual(수정자료["문체프로필"], self.profile)

        app.text_area(key="초안입력_0").set_value("일관된 문체로 저장할 본문입니다.").run()
        app.button(key="초안편집저장_0").click().run()
        self.assertFalse(app.exception)
        self.assertIn("#### 수정 후 문체 재검토", [item.value for item in app.markdown])
        self.assertIn("저장된 문체 프로필과 일관된 문체를 유지하고 있습니다.", [item.value for item in app.markdown])
