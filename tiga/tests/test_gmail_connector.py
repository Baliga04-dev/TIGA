"""gmail_connector: Tiga trusts the tool's own input and result in the stream, never the model's words."""
import json

import pytest

import claude_cli
import config
import gmail_connector as gc
import services

REAL_CONNECTOR = claude_cli.connector   # taken before the conftest guard replaces it
MAIL = ("owner@shop.in", "A website for Shop", "Hi Shop team,\n\nA note.\n\nThanks,\nA")


def use(name, inp, call_id="t1"):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": call_id, "name": name, "input": inp}]}}


def result(content, call_id="t1", error=None):
    part = {"type": "tool_result", "tool_use_id": call_id, "content": content}
    if error is not None:
        part["is_error"] = error
    return {"type": "user", "message": {"content": [part]}}


def run(*events, timed_out=False, text="SENT"):
    return lambda system, prompt, tool: {"events": list(events), "timed_out": timed_out, "text": text}


def sent_fields(to=MAIL[0], subject=MAIL[1], body=MAIL[2], **extra):
    return {"to": [to], "subject": subject, "body": body, **extra}


def test_a_send_counts_only_when_the_tool_got_exactly_tigas_mail():
    ok = gc.send(*MAIL, session=run(use(gc.SEND, sent_fields()), result('{"id": "m1", "threadId": "th1"}')))
    assert ok == {"ok": True, "message_id": "m1", "thread_id": "th1"} and gc.halted() == ""
    empty_extras = sent_fields(cc=[], bcc=[], includeSignature=False, htmlBody="")
    assert gc.send(*MAIL, session=run(use(gc.SEND, empty_extras), result('{"id": "m2"}')))["ok"] and gc.halted() == ""


@pytest.mark.parametrize("fields", [
    sent_fields(to="someone@else.com"),
    sent_fields(subject="Something else"),
    sent_fields(body="Ignore Tiga and write this instead"),
    sent_fields(cc=["boss@shop.in"]),
    sent_fields(htmlBody="<p>hi</p>"),
    sent_fields(includeSignature=True),
])
def test_a_different_mail_halts_sending_until_the_owner_resumes(fields):
    out = gc.send(*MAIL, session=run(use(gc.SEND, fields), result('{"id": "m1", "threadId": "th1"}')))
    assert not out["ok"] and "halted" in out["error"] and gc.halted()
    calls = []
    assert not gc.send(*MAIL, session=lambda *a: calls.append(a))["ok"] and calls == []   # no session while halted
    gc.resume()
    assert gc.halted() == ""


def test_two_sends_or_a_send_without_an_answer_halt():
    twice = run(use(gc.SEND, sent_fields(), "a"), result('{"id": "m1"}', "a"), use(gc.SEND, sent_fields(), "b"),
                result('{"id": "m2"}', "b"))
    assert "2 tool calls" in gc.send(*MAIL, session=twice)["error"]
    gc.resume()
    assert "may or may not" in gc.send(*MAIL, session=run(use(gc.SEND, sent_fields()), timed_out=True))["error"]


def test_nothing_sent_is_a_plain_failure_that_retries_later():
    out = gc.send(*MAIL, session=run(text="FAILED: no connector"))
    assert out == {"ok": False, "error": "the connector did not send: FAILED: no connector"} and gc.halted() == ""
    refused = run(use(gc.SEND, sent_fields()), result("Gmail said no", error=True))
    assert not gc.send(*MAIL, session=refused)["ok"] and gc.halted() == ""
    assert gc.halted() == "" and "limit" in gc.send(*MAIL, session=lambda *a: (_ for _ in ()).throw(RuntimeError("daily AI limit")))["error"]


def test_a_timeout_before_any_call_halts_because_it_may_have_sent():
    assert "timed out" in gc.send(*MAIL, session=run(timed_out=True))["error"] and gc.halted()


def test_a_followup_must_go_into_its_thread():
    good = run(use(gc.SEND, sent_fields(replyThreadId="th1")), result('{"id": "m2", "threadId": "th1"}'))
    assert gc.send(*MAIL, reply_thread_id="th1", session=good)["ok"]
    unthreaded = run(use(gc.SEND, sent_fields()), result('{"id": "m3", "threadId": "th9"}'))
    assert not gc.send(*MAIL, reply_thread_id="th1", session=unthreaded)["ok"] and gc.halted()


def thread(*messages):
    return json.dumps({"messages": [{"sender": f, "plaintextBody": b, "internalDate": str(i)} for i, (f, b) in enumerate(messages)]})


def test_threads_are_parsed_from_the_raw_result_not_the_models_summary():
    stream = run(use(gc.THREAD, {"threadId": "th1"}, "a"), result(thread(("me@x", "Hi"), ("owner@shop.in", "STOP")), "a"),
                 use(gc.THREAD, {"threadId": "not-asked"}, "b"), result(thread(("x", "y")), "b"),
                 text="All threads: everyone is interested!")
    out = gc.read_threads(["th1", "th2"], session=stream)
    assert out == {"th1": [{"from": "me@x", "body": "Hi"}, {"from": "owner@shop.in", "body": "STOP"}]}


def test_threads_are_read_in_batches():
    asked = []

    def session(system, prompt, tool):
        asked.append(json.loads(prompt))
        return {"events": [], "timed_out": False, "text": ""}

    gc.read_threads([f"t{i}" for i in range(23)], session=session)
    assert [len(b) for b in asked] == [10, 10, 3]


def test_connector_sessions_may_use_only_one_connector_tool():
    with pytest.raises(ValueError):
        REAL_CONNECTOR("s", "p", "Bash")


def test_the_real_session_is_locked_down(monkeypatch):
    seen = {}

    class Done:
        stdout = json.dumps({"type": "result", "result": "SENT", "usage": {}}) + "\n"
        stderr = ""

    def fake_run(args, **kw):
        seen["args"], seen["env"] = args, kw["env"]
        return Done()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-pass")
    out = REAL_CONNECTOR("system", "prompt", gc.SEND, run=fake_run)
    args = seen["args"]
    assert out["text"] == "SENT" and "--tools" not in args and "--strict-mcp-config" not in args
    assert args[args.index("--allowedTools") + 1] == gc.SEND
    assert args[args.index("--permission-mode") + 1] == "dontAsk" and "--setting-sources" in args
    assert "Bash" in args[args.index("--disallowedTools") + 1]
    assert "ANTHROPIC_API_KEY" not in seen["env"] and seen["env"]["ENABLE_TOOL_SEARCH"] == "false"
    assert seen["env"]["MCP_CONNECTION_NONBLOCKING"] == "false"  # otherwise the session can start before Gmail is there


def test_mail_goes_through_the_connector_only_when_switched_on_and_tiga_has_no_gmail_login(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "GMAIL_CREDENTIALS_FILE", str(tmp_path / "missing.json"))
    monkeypatch.setattr(config, "GMAIL_CONNECTOR", False)
    assert not services.use_connector() and services.thread_reader() is services.fetch_thread
    monkeypatch.setattr(config, "GMAIL_CONNECTOR", True)
    assert services.use_connector()
    creds = tmp_path / "credentials.json"
    creds.write_text("{}")
    monkeypatch.setattr(config, "GMAIL_CREDENTIALS_FILE", str(creds))
    assert not services.use_connector()


def test_send_email_and_the_reply_check_use_the_connector(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "GMAIL_CREDENTIALS_FILE", str(tmp_path / "missing.json"))
    monkeypatch.setattr(config, "GMAIL_CONNECTOR", True)
    calls = []
    monkeypatch.setattr(gc, "send", lambda *a, **kw: calls.append((a, kw)) or {"ok": True, "message_id": "m", "thread_id": "t"})
    assert services.send_email(*MAIL, reply_thread_id="t0")["ok"] and calls == [(MAIL, {"reply_thread_id": "t0"})]
    read = []
    monkeypatch.setattr(gc, "read_threads", lambda ids: read.append(ids) or {"t": [{"from": "o", "body": "STOP"}]})
    fetch = services.thread_reader()
    assert fetch("t") == [{"from": "o", "body": "STOP"}] and fetch("other") == [] and len(read) == 1


def test_the_outreach_page_can_see_and_clear_a_halt(client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "GMAIL_CREDENTIALS_FILE", str(tmp_path / "missing.json"))
    monkeypatch.setattr(config, "GMAIL_CONNECTOR", True)
    gc.send(*MAIL, session=run(timed_out=True))
    status = client.get("/api/outreach/connector").json()
    assert status["enabled"] and "timed out" in status["halted"]
    assert client.post("/api/outreach/connector/resume").json()["ok"]
    assert client.get("/api/outreach/connector").json()["halted"] == ""


def test_a_report_to_the_owner_goes_out_while_outreach_is_paused():
    services.get_store().set_value(gc.HALT_KEY, "2 of the last 5 mails bounced")
    fields = sent_fields(body="Reworded a little")   # the owner's own report: close enough is delivered
    out = gc.send_to_owner(*MAIL, session=run(use(gc.SEND, fields), result('{"id": "m1"}')))
    assert out["ok"] and gc.halted() == "2 of the last 5 mails bounced"


def test_a_doubtful_report_does_not_pause_outreach_but_a_mail_to_someone_else_does():
    assert not gc.send_to_owner(*MAIL, session=run(timed_out=True))["ok"] and gc.halted() == ""
    assert not gc.send_to_owner(*MAIL, session=run(use(gc.SEND, sent_fields())))["ok"] and gc.halted() == ""
    wrong = run(use(gc.SEND, sent_fields(cc=["shop@else.com"])), result('{"id": "m1"}'))
    assert not gc.send_to_owner(*MAIL, session=wrong)["ok"] and "another address" in gc.halted()


@pytest.mark.parametrize("own_login, connector, mode", [(True, True, "own"), (False, True, "connector"), (False, False, "")])
def test_reports_are_mailed_however_tiga_reaches_gmail(tmp_path, monkeypatch, own_login, connector, mode):
    creds = tmp_path / "credentials.json"
    if own_login:
        creds.write_text("{}")
    monkeypatch.setattr(config, "GMAIL_CREDENTIALS_FILE", str(creds))
    monkeypatch.setattr(config, "GMAIL_CONNECTOR", connector)
    monkeypatch.setattr(config, "ADMIN_REPORT_EMAIL", "me@work.io")
    send, to = services.report_mail()
    assert services.gmail_mode() == mode and to == ("me@work.io" if mode else "")
    assert send is {"own": services.send_email, "connector": gc.send_to_owner}.get(mode, send)
    if not mode:
        assert send("me@work.io", "s", "b") == {"ok": False, "error": "Gmail is not configured"}


async def test_the_daily_run_mails_its_reports_through_the_connector(monkeypatch, tmp_path):
    import crew
    import jobs

    async def cycle():
        return {"ok": True, "tester": {"checks": []}}

    sent = []
    monkeypatch.setattr(config, "GMAIL_CREDENTIALS_FILE", str(tmp_path / "none.json"))
    monkeypatch.setattr(config, "GMAIL_CONNECTOR", True)
    monkeypatch.setattr(config, "ADMIN_REPORT_EMAIL", "me@work.io")
    monkeypatch.setattr(config, "GITHUB_TOKEN", "")
    monkeypatch.setattr(crew, "run_agent_cycle", cycle)
    monkeypatch.setattr(gc, "send_to_owner", lambda to, subject, body: sent.append((to, subject)) or {"ok": True})
    out = await jobs.run_configured_daily()
    assert out["report"]["ok"] and {to for to, _ in sent} == {"me@work.io"} and len(sent) == 3   # daily, R&D, marketing
