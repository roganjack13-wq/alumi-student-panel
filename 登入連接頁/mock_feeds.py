# -*- coding: utf-8 -*-
"""
券商／資料源連線槽骨架（Mock Feed Clients）。
僅模擬連線流程，不含真實 DLL、COM、帳密存檔或外部 API。
"""
import time

ST_IDLE = "未連線"
ST_BUSY = "連線中"
ST_OK = "已連線"
ST_ERR = "錯誤"


class BaseConnector:
    """所有連線來源的共同介面。學員換成真實轉接器時，覆寫 connect()／disconnect() 即可。"""

    key = ""
    name = ""
    REQUIRED = ()  # ((欄位 key, 顯示名稱), ...)

    def __init__(self):
        self.status = ST_IDLE
        self.connected = False

    def validate(self, params):
        for k, label in self.REQUIRED:
            if not str(params.get(k, "")).strip():
                return "%s：%s不可空白" % (self.name, label)
        return None

    def connect(self, params):
        err = self.validate(params)
        if err:
            self.status = ST_ERR
            self.connected = False
            return ST_ERR, err
        time.sleep(0.12)
        self.status = ST_OK
        self.connected = True
        return ST_OK, "模擬連線完成（骨架模式，未串接真實 API）"

    def disconnect(self):
        time.sleep(0.05)
        self.status = ST_IDLE
        self.connected = False
        return ST_IDLE, "已中斷（模擬）"

    def poll_events(self):
        return []


class GroupCfdMockConnector(BaseConnector):
    key = "cgcfd"
    name = "群益CFD"
    REQUIRED = (("account", "帳號"), ("password", "密碼"))


class SnowOwlMockConnector(BaseConnector):
    key = "snow"
    name = "雪鴞"
    REQUIRED = (("account", "帳號（Email）"), ("password", "密碼"))


class IbMockConnector(BaseConnector):
    key = "ib"
    name = "IB"
    REQUIRED = (("account", "帳號"), ("password", "密碼"),
                ("host", "Host"), ("port", "Port"), ("client_id", "Client ID"))


class GroupSkcomMockConnector(BaseConnector):
    key = "cgsk"
    name = "群益證券／期貨"
    REQUIRED = (("account", "身分證字號"), ("password", "密碼"))


# ---------------------------------------------------------------- 真實資料連線槽（ALUMI_REAL=1）
def _real():
    import os
    import sys
    if os.environ.get("ALUMI_REAL") != "1":
        return None
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "真實資料"))
    import real_data
    return real_data


class SnowOwlRealConnector(BaseConnector):
    """填 Email／密碼 → 真的線上登入雪鴞；兩欄都留空 → 讀本機每日匯出資料。"""
    key = "snow"
    name = "雪鴞"
    REQUIRED = ()
    mock = False

    def validate(self, params):
        a, p = str(params.get("account", "")).strip(), str(params.get("password", ""))
        if bool(a) != bool(p):
            return "雪鴞：帳號與密碼要都填（線上登入），或都留空（讀本機資料）"
        return None

    def connect(self, params):
        rd = _real()
        user, pwd = str(params.get("account", "")).strip(), str(params.get("password", ""))
        params.clear()
        if user:
            ok, msg = rd.login_owl(user, pwd)
            del user, pwd
        else:
            ok, msg = rd.owl_ready()
            msg = "已連線：雪鴞本機資料，" + msg if ok else msg
        self.connected = ok
        self.status = ST_OK if ok else ST_ERR
        return self.status, msg

    def disconnect(self):
        try:
            _real().logout("owl")
        except Exception:  # noqa: BLE001
            pass
        self.status, self.connected = ST_IDLE, False
        return ST_IDLE, "已中斷雪鴞"


class GroupSkcomRealConnector(BaseConnector):
    """填身分證字號／密碼 → 真的登入群益 SKCOM（國內行情，唯讀不下單）；都留空 → 走 skcom_bot 行情中樞。"""
    key = "cgsk"
    name = "群益證券／期貨"
    REQUIRED = ()
    mock = False

    def validate(self, params):
        a, p = str(params.get("account", "")).strip(), str(params.get("password", ""))
        if bool(a) != bool(p):
            return "群益：身分證字號與密碼要都填（登入群益），或都留空（走行情中樞）"
        return None

    def connect(self, params):
        rd = _real()
        user, pwd = str(params.get("account", "")).strip(), str(params.get("password", ""))
        symbols = str(params.get("symbols", ""))
        params.clear()
        if user:
            ok, msg = rd.login_skcom(user, pwd)
            del user, pwd
        else:
            ok, msg = rd.skcom_ready()
            if ok:
                sent = []
                for code in symbols.replace("，", ",").split(","):
                    kind, sym = rd.classify(code)
                    if kind == "tw" and rd.request_minutes(sym, 5):
                        sent.append(sym)
                msg = "已連線：群益行情中樞（未登入），" + msg + ("；已請中樞預抓 5 分 K：" + "、".join(sent) if sent else "")
        self.connected = ok
        self.status = ST_OK if ok else ST_ERR
        return self.status, msg

    def disconnect(self):
        try:
            _real().logout("skcom")
        except Exception:  # noqa: BLE001
            pass
        self.status, self.connected = ST_IDLE, False
        return ST_IDLE, "已登出群益"


class GroupCfdRealConnector(BaseConnector):
    """填群益CFD 帳號／密碼 → 真的登入 TE API，美股 CFD／外匯／黃金可回補歷史 K 線（唯讀不下單）。"""
    key = "cgcfd"
    name = "群益CFD"
    REQUIRED = (("account", "帳號"), ("password", "密碼"))
    mock = False

    def connect(self, params):
        err = self.validate(params)
        if err:
            self.status, self.connected = ST_ERR, False
            return ST_ERR, err
        user, pwd = str(params.get("account", "")).strip(), str(params.get("password", ""))
        params.clear()
        ok, msg = _real().login_cfd(user, pwd)
        del user, pwd
        self.connected = ok
        self.status = ST_OK if ok else ST_ERR
        return self.status, msg

    def disconnect(self):
        try:
            _real().logout("cfd")
        except Exception:  # noqa: BLE001
            pass
        self.status, self.connected = ST_IDLE, False
        return ST_IDLE, "已登出群益CFD"


def build_connectors():
    conns = {
        "cgcfd": GroupCfdMockConnector(),
        "snow": SnowOwlMockConnector(),
        "ib": IbMockConnector(),
        "cgsk": GroupSkcomMockConnector(),
    }
    try:
        rd = _real()
        if rd is not None:
            rd.bridge()                     # 先開中繼，之後開的戰情室才拿得到 ALUMI_BRIDGE
            conns["snow"] = SnowOwlRealConnector()
            conns["cgsk"] = GroupSkcomRealConnector()
            conns["cgcfd"] = GroupCfdRealConnector()
    except Exception as exc:  # noqa: BLE001
        print("[真實資料] 連線槽載入失敗，維持模擬：%s" % exc)
    return conns
