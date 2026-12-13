# -*- coding: utf-8 -*-
"""風控警示「行動訊號」燈號／開關沙盒（不開視窗、不連 Telegram）。"""
from __future__ import print_function
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import open_risk_window as orw


class TestMobileSignalLogic(unittest.TestCase):
    def test_green_only_when_armed_and_ok(self):
        self.assertTrue(orw.signal_is_green(True, True))
        self.assertFalse(orw.signal_is_green(True, False))
        self.assertFalse(orw.signal_is_green(False, True))
        self.assertFalse(orw.signal_is_green(False, False))

    def test_next_action_toggle(self):
        self.assertEqual(orw.next_mobile_action(True, True), "send_then_off")
        self.assertEqual(orw.next_mobile_action(True, False), "reconnect_test")
        self.assertEqual(orw.next_mobile_action(False, False), "reconnect_test")

    def test_layout_rightmost_of_left_row(self):
        with open(os.path.join(HERE, "open_risk_window.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('right_tools.pack(side="right"', src)
        self.assertIn('self.signal_light', src)
        self.assertIn('text="行動訊號"', src)
        self.assertIn('self.btn_mobile_signal.pack(side="left")', src)
        idx_tools = src.find("right_tools = tk.Frame")
        idx_code = src.find("self.code_ent.pack(side=\"left\"")
        self.assertGreater(idx_tools, 0)
        self.assertGreater(idx_code, 0)
        # 代碼框先 pack 靠左，工具列後 pack 靠右
        self.assertGreater(idx_tools, idx_code)

    def test_uses_shared_push_not_hardcoded_token(self):
        with open(os.path.join(HERE, "open_risk_window.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("import push", src)
        self.assertNotIn("TELEGRAM_BOT_TOKEN =", src)
        self.assertIn("set_push_enabled", src)
        self.assertIn("probe_connection", src)

    def test_green_click_disables_state(self):
        fake = mock.Mock()
        fake.connection_status.return_value = (True, True, "已連線")
        fake.set_push_enabled.return_value = (False, "disabled")
        with mock.patch.object(orw, "_tg_mod", return_value=fake):
            with mock.patch.object(orw, "_father_bot_notify", return_value=True) as n:
                p = orw._tg_mod()
                armed, ok, _ = p.connection_status()
                self.assertEqual(orw.next_mobile_action(armed, ok), "send_then_off")
                sent = orw._father_bot_notify("成交價>=", "2330", "500", "500")
                p.set_push_enabled(False)
                self.assertTrue(sent)
                n.assert_called_once()
                fake.set_push_enabled.assert_called_once_with(False)

    def test_red_click_reconnects_then_test_message(self):
        fake = mock.Mock()
        fake.connection_status.return_value = (False, False, "已關閉")
        fake.set_push_enabled.return_value = (True, "ok")
        with mock.patch.object(orw, "_tg_mod", return_value=fake):
            with mock.patch.object(orw, "_father_bot_notify", return_value=True) as n:
                p = orw._tg_mod()
                armed, ok, _ = p.connection_status()
                self.assertEqual(orw.next_mobile_action(armed, ok), "reconnect_test")
                re_ok, _msg = p.set_push_enabled(True)
                self.assertTrue(re_ok)
                orw._father_bot_notify("連線測試", "2330", "--", "尚未加入條件", extra="getMe 成功")
                fake.set_push_enabled.assert_called_once_with(True)
                n.assert_called_once()
                self.assertEqual(n.call_args[0][0], "連線測試")


if __name__ == "__main__":
    unittest.main(verbosity=2)
