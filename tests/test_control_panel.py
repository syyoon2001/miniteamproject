import unittest

from streamlit.testing.v1 import AppTest


class ControlPanel(unittest.TestCase):
    def test_toggle_recent_logs_and_clear_without_resetting_models(self):
        app = AppTest.from_string(
            "import main as ui\n"
            "state = ui.st.session_state\n"
            "if '사용모델' not in state:\n"
            "    ui._모델_기록('공고 분석', 'OpenAI', 'test-model')\n"
            "    for number in range(25):\n"
            "        ui._실행_기록(f'실행 {number}', number % 2 == 0, 0, 'test-model')\n"
            "ui._컨트롤_패널()\n"
        ).run()
        self.assertFalse(app.exception)
        self.assertEqual([button.label for button in app.button], ["<"])
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual([button.label for button in app.button], [r"\>", "↻"])
        self.assertEqual(app.expander[0].label, "실행 로그")
        self.assertFalse(app.expander[0].proto.expanded)
        self.assertEqual(app.button[1].proto.help, "실행 로그 지우기")
        self.assertEqual(len(app.session_state["실행로그"]), 20)
        self.assertEqual(app.session_state["실행로그"][0]["작업"], "실행 24")
        self.assertEqual(app.session_state["실행로그"][-1]["작업"], "실행 5")
        self.assertIn("공고 분석 · OpenAI · test-model", [item.value for item in app.caption])

        app.run()
        self.assertTrue(app.session_state["컨트롤패널열림"])
        self.assertEqual(app.button[0].label, r"\>")
        app.button[1].click().run()
        self.assertEqual(app.session_state["실행로그"], [])
        self.assertEqual(app.session_state["사용모델"]["공고 분석"], "OpenAI · test-model")
        app.button[0].click().run()
        self.assertEqual([button.label for button in app.button], ["<"])
