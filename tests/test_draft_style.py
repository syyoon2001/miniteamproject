import json
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

import main


class DraftStyle(unittest.TestCase):
    def test_selected_cards_and_optional_profile_reach_both_requests(self):
        draft = "[안내]\n안내문을 정리했습니다."
        추론 = "참석자가 혼란을 겪지 않도록 돕고 싶었습니다."
        corrected = f"[안내]\n안내문을 정리했습니다. {추론}"
        corrected_response = f"[안내]\n안내문을 정리했습니다. <추론>{추론}</추론>[확인 필요]"
        prompt_dir = main.폴더 / "model_test" / "prompts"
        base_prompt = (prompt_dir / "essay_writing.txt").read_text(encoding="utf-8")
        style_prompt = (prompt_dir / "essay_style_addon.txt").read_text(encoding="utf-8")
        cards = [
            {"_id": "first", "제목": "행사 운영", "행동": "안내문 작성"},
            {"_id": "skip", "제목": "선택하지 않은 경험"},
            {"_id": "third", "제목": "참석자 안내", "행동": "문의 응답"},
        ]
        expected_cards = [{key: value for key, value in cards[i].items() if key != "_id"} for i in (0, 2)]
        profile = {key: "차분하고 간결한 문장" for key in main.문체_분석_항목}

        for profile_state in ("valid", "missing", "invalid"):
            with self.subTest(profile_state=profile_state), TemporaryDirectory() as folder:
                store = Path(folder)
                path = store / "style_profile.json"
                if profile_state == "valid":
                    path.write_text(json.dumps({
                        "profile": profile, "sample_hash": "test", "model": "gpt-6-luna",
                        "updated_at": "2026-11-30T00:00:00+09:00",
                    }), encoding="utf-8")
                elif profile_state == "invalid":
                    path.write_text("{", encoding="utf-8")

                state = MagicMock()
                session_values = {}
                state.setdefault.side_effect = session_values.setdefault
                state.__setitem__ = Mock()
                state.__getitem__ = Mock()
                state.문항들 = [{"질문": "경험을 설명하세요.", "제한": len(corrected)}]
                state.추천 = {0: cards}
                state.선택 = {0: [0, 2]}
                state.공고요약 = dict.fromkeys(main.공고분석_필드, "")
                state.공고요약.update({
                    "회사명": "테스트 회사", "주요 업무": "행사 운영", "직무 개요": "참가자 안내",
                    "요구 역량": "운영 일정 조율", "인재상": "문의에 신속히 대응하는 사람",
                })
                state.지원직무 = "운영"
                state.초안 = {}
                state.초안하이라이트 = {}
                ui = Mock(session_state=state)
                ui.spinner.side_effect = lambda *_: nullcontext()
                with patch.object(main, "st", ui), patch.object(main, "프로젝트_저장폴더", store), patch.object(
                    main, "환경설정_읽기", return_value={"OPENAI_API_KEY": "mock", "OPENAI_DEFAULT_MODEL": "mock"}
                ), patch("openai.OpenAI") as openai:
                    create = openai.return_value.responses.create
                    create.side_effect = [
                        SimpleNamespace(output_text=draft, model="initial-model"),
                        SimpleNamespace(output_text=corrected_response, model="correction-model"),
                    ]
                    main._문항별_초안_생성([0])
                self.assertEqual(state.초안[0], corrected)
                self.assertEqual(state.초안하이라이트[0], [추론])
                self.assertEqual(create.call_count, 2)
                (entry,) = session_values["실행로그"]
                self.assertEqual(entry["모델"], "OpenAI · correction-model")
                self.assertEqual(entry["문항"], "문항 1")
                self.assertEqual(entry["결과"], "성공")
                self.assertEqual(entry["문체"], {
                    "valid": "문체 프로필 전달됨",
                    "missing": "기본 문체",
                    "invalid": "프로필 읽기 실패로 기본 문체 사용",
                }[profile_state])
                for call, key, posting_key in zip(
                    create.call_args_list, ("선택된경험", "선택된모든경험"), ("채용공고분석", "공고분석")
                ):
                    self.assertEqual(call.kwargs["model"], "gpt-6.1-terra")
                    self.assertEqual(call.kwargs["reasoning"], {"effort": "medium"})
                    request = json.loads(call.kwargs["input"])
                    self.assertTrue(request["작업"].startswith(base_prompt))
                    self.assertIn("<추론>문장</추론>", request["작업"])
                    self.assertNotIn("[확인 필요]", call.kwargs["instructions"])
                    self.assertEqual(request["자료"][key], expected_cards)
                    self.assertEqual(request["자료"][posting_key], state.공고요약)
                    if profile_state == "valid":
                        self.assertIn(style_prompt, request["작업"])
                        self.assertEqual(request["자료"]["문체프로필"], profile)
                        self.assertIn("어휘, 어조, 문장 구조, 문단 구성에만", request["작업"])
                        self.assertIn("사실은 제공된 공고 정보와 선택 경험 카드에 근거", request["작업"])
                    else:
                        self.assertNotIn(style_prompt, request["작업"])
                        self.assertNotIn("문체프로필", request["자료"])
                if profile_state == "valid":
                    state.공고URL = "https://example.com/posting"
                    state.최종자소서들 = []
                    session_values["초안하이라이트"] = state.초안하이라이트
                    state.get.side_effect = session_values.get
                    저장경로 = store / "final_applications.json"
                    with patch.object(main, "st", ui), patch.object(main, "최종자소서_JSON_경로", 저장경로), patch.object(
                        main, "프로젝트_저장폴더", store
                    ), patch.object(main, "_사용자_저장폴더_경로", return_value=store):
                        main._최종자소서_저장()
                    (저장본,) = json.loads(저장경로.read_text(encoding="utf-8"))["applications"]
                    self.assertEqual(저장본["posting_analysis"], state.공고요약)
