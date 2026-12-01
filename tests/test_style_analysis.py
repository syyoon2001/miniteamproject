import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import main


class StyleAnalysis(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name) / "store"
        self.profile = self.store / "style_profile.json"

    def test_request_keeps_prompt_and_samples_separate(self):
        prompt = (main.폴더 / "model_test/prompts/style_analysis.txt").read_text(encoding="utf-8")
        result = {item: "샘플에서 관찰한 문체입니다." for item in main.문체_분석_항목}
        with patch("openai.OpenAI") as client, patch.object(
            main, "환경설정_읽기", return_value={"OPENAI_API_KEY": "mock"}
        ):
            create = client.return_value.responses.create
            create.return_value = SimpleNamespace(output_text=json.dumps(result, ensure_ascii=False))
            self.assertEqual(main._문체_분석(["첫 번째 샘플", "두 번째 샘플"]), result)
        args = create.call_args.kwargs
        self.assertEqual(args["model"], "gpt-6-luna")
        self.assertEqual(args["reasoning"], {"effort": "medium"})
        self.assertTrue(args["instructions"].startswith(prompt))
        self.assertNotIn("첫 번째 샘플", args["instructions"])
        self.assertEqual(json.loads(args["input"]), {"자기소개서 샘플": ["첫 번째 샘플", "두 번째 샘플"]})
        self.assertEqual(len(args["text"]["format"]["schema"]["required"]), 12)
        self.assertNotIn("분석의 한계", args["instructions"])
        self.assertNotIn("분석의 한계", args["text"]["format"]["schema"]["properties"])

    def screen(self, samples, *, ready=True, analysis_fails=False, save_fails=False):
        return AppTest.from_string(
            "from contextlib import nullcontext\n"
            "from pathlib import Path\n"
            "from types import SimpleNamespace\n"
            "from unittest.mock import patch\n"
            "import main as ui\n"
            "state = ui.st.session_state\n"
            f"state.경험들 = [{{'제목': '경험'}}] if {ready!r} else []\n"
            "state.setdefault('사용모델', {})\n"
            "state.setdefault('호출샘플', [])\n"
            f"파일들 = [SimpleNamespace(name=name, getvalue=lambda data=data: data) for name, data in {(samples or [])!r}]\n"
            "def analyze(samples, *, 호출정보=None):\n"
            "    state.호출샘플.append(samples)\n"
            f"    if {analysis_fails!r}: raise RuntimeError('analysis failed')\n"
            "    return {key: '분석 결과입니다.' for key in ui.문체_분석_항목}\n"
            f"uploader = nullcontext() if {samples is None!r} else patch.object(ui.st, 'file_uploader', return_value=파일들)\n"
            "with uploader, "
            "patch.object(ui, '_문체_분석', side_effect=analyze), "
            f"patch.object(ui, '프로젝트_저장폴더', Path({str(self.store)!r})):\n"
            f"    if {save_fails!r}:\n"
            "        with patch.object(Path, 'replace', side_effect=OSError('save failed')):\n"
            "            ui._문체_분석_화면()\n"
            "    else:\n"
            "        ui._문체_분석_화면()\n"
        ).run()

    def test_single_upload_and_session_reuse(self):
        app = self.screen([("첫째.txt", "첫 문장입니다.".encode())])
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.text), 12)
        self.assertEqual(app.session_state["호출샘플"], [["첫 문장입니다."]])
        app.button[0].click().run()
        self.assertEqual(len(app.text), 12)
        self.assertEqual(len(app.session_state["호출샘플"]), 1)

    def test_persisted_profile_is_reused_in_new_session(self):
        first = self.screen([("샘플.txt", b"sample")])
        first.button[0].click().run()
        self.assertFalse(self.profile.exists())
        first.button(key="단계저장_문체분석").click().run()
        saved = json.loads(self.profile.read_text(encoding="utf-8"))
        self.assertEqual(set(saved), {"profile", "sample_hash", "model", "updated_at"})
        self.assertEqual(saved["model"], "gpt-6-luna")
        self.assertEqual(set(saved["profile"]), set(main.문체_분석_항목))
        self.assertNotIn("분석의 한계", saved["profile"])

        reopened = self.screen([("다른 파일명.txt", b"sample")])
        self.assertEqual(len(reopened.text), 12)
        reopened.button[0].click().run()
        self.assertEqual(reopened.session_state["호출샘플"], [])
        self.assertEqual(json.loads(self.profile.read_text(encoding="utf-8")), saved)

    def test_previous_profile_survives_analysis_and_save_failures(self):
        first = self.screen([("기존.txt", b"original")])
        first.button[0].click().run()
        self.assertFalse(self.profile.exists())
        first.button(key="단계저장_문체분석").click().run()
        saved = self.profile.read_bytes()
        for options in ({"analysis_fails": True}, {"save_fails": True}):
            with self.subTest(options=options):
                app = self.screen([("새 파일.txt", b"new")], **options)
                app.button[0].click().run()
                if options.get("save_fails"):
                    self.assertEqual(self.profile.read_bytes(), saved)
                    app.button(key="단계저장_문체분석").click().run()
                    self.assertIn("임시문체프로필", app.session_state)
                    self.assertNotIn("다음탭예약", app.session_state)
                    self.assertNotIn("화면알림", app.session_state)
                self.assertFalse(app.exception)
                self.assertTrue(app.error)
                self.assertEqual(len(app.text), 12)
                self.assertEqual(self.profile.read_bytes(), saved)
                self.assertEqual(list(self.store.iterdir()), [self.profile])

    def test_multiple_uploads(self):
        app = self.screen([("첫째.txt", b"first"), ("둘째.md", b"second")])
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["호출샘플"], [["first", "second"]])
        self.assertEqual(len(app.text), 12)

    def test_unreadable_file_prevents_request(self):
        app = self.screen([("정상.txt", b"sample"), ("손상.docx", b"not a document")])
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertIn("손상.docx", app.warning[0].value)
        self.assertEqual(app.session_state["호출샘플"], [])

    def test_upload_analyze_and_save_without_experience_cards(self):
        app = self.screen(None, ready=False)
        self.assertEqual(app.session_state["경험들"], [])
        self.assertFalse(app.info)
        self.assertTrue(app.button[0].disabled)
        app.file_uploader(key="문체분석파일").upload("샘플.txt", b"sample", "text/plain").run()
        self.assertFalse(app.button[0].disabled)
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["호출샘플"], [["sample"]])
        self.assertFalse(self.profile.exists())
        app.button(key="단계저장_문체분석").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(json.loads(self.profile.read_text(encoding="utf-8"))["profile"]), 12)
