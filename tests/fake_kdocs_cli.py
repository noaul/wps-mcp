#!/usr/bin/env python3
"""Stand-in for kdocs-cli used by the test-suite.

State lives in the JSON file named by $FAKE_KDOCS_STATE; every invocation is
appended to its "calls" list so tests can assert what the gateway sent.
"""

import json
import os
import sys
import time

STORE = os.path.join(os.environ.get("HOME", "/tmp"), ".config", "kdocs-cli", "token.enc")


def _store_token():
    try:
        with open(STORE, encoding="utf-8") as fh:
            return fh.read().strip() or None
    except FileNotFoundError:
        return None


def _auth(sub):
    """Mimics `kdocs-cli auth status|login|logout` (real 2.7.1 output shapes)."""
    env_token = os.environ.get("KINGSOFT_DOCS_TOKEN")
    if sub == "status":
        token = env_token or _store_token()
        source = "KINGSOFT_DOCS_TOKEN env" if env_token else ("encrypted file" if token else None)
        body = {"authenticated": bool(token), "token": (token[:4] + "...") if token else ""}
        if source:
            body["source"] = source
        print(json.dumps(body, ensure_ascii=False, indent=2))
        sys.exit(0)
    if sub == "login":
        print("  请在浏览器中打开以下链接确认登录：\n")
        print("  https://mcp-center.wps.cn/kdocs-auth/auth-guide?auth_code=FAKECODE\n", flush=True)
        print("等待登录... (最长 1 分钟)", flush=True)
        time.sleep(float(os.environ.get("FAKE_LOGIN_DELAY", "0.5")))
        if os.environ.get("FAKE_LOGIN_RESULT", "ok") != "ok":
            print("Error: login timed out", file=sys.stderr)
            sys.exit(1)
        os.makedirs(os.path.dirname(STORE), exist_ok=True)
        with open(STORE, "w", encoding="utf-8") as fh:
            fh.write("good-token")
        print("登录成功，Token 已保存到加密文件")
        sys.exit(0)
    if sub == "logout":
        if os.path.exists(STORE):
            os.unlink(STORE)
        sys.exit(0)


def main() -> None:
    argv = sys.argv[1:]
    params = {}
    token = os.environ.get("KINGSOFT_DOCS_TOKEN") or _store_token()
    if argv[:1] == ["auth"]:
        _auth(argv[1])
    cmd = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--file":
            with open(argv[i + 1], encoding="utf-8") as fh:
                params = json.load(fh)
            i += 2
        elif a in ("--timeout", "--token"):
            if a == "--token":
                raise SystemExit("gateway must not pass --token in argv")
            i += 2
        elif a.startswith("--"):
            i += 1
        else:
            cmd.append(a)
            i += 1

    state_path = os.environ["FAKE_KDOCS_STATE"]
    with open(state_path, encoding="utf-8") as fh:
        state = json.load(fh)
    tool = f"{cmd[0]}.{cmd[1]}"
    state.setdefault("calls", []).append({"tool": tool, "params": params, "env_token": "KINGSOFT_DOCS_TOKEN" in os.environ})

    def out(data=None, code=0, msg="ok"):
        with open(state_path, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False)
        body = {"code": code, "msg": msg, "data": data}
        # kdocs-cli 2.7.1 wraps many raw drive responses in its own envelope;
        # list_my_files is a CLI workflow and already returns unwrapped data.
        if os.environ.get("FAKE_KDOCS_NESTED") and tool != "drive.list_my_files":
            body = {"code": 0, "msg": "ok", "data": body}
        print(json.dumps(body, ensure_ascii=False))
        sys.exit(0 if code == 0 else 1)

    if token == "revoked-token":
        # what the real kdocs-cli 2.7.1 prints for a rejected token
        sys.stderr.write('Error: HTTP 401: {"code":401,"message":"Unauthorized"}\n')
        sys.exit(1)
    if token != state.get("token", "good-token"):
        out(code=400006, msg=f"token invalid ({token})")

    files = state.setdefault("files", {})
    fid = params.get("file_id")
    if not fid and (params.get("url") or params.get("link_id")):
        link = params.get("link_id") or params["url"].rstrip("/").rsplit("/", 1)[-1]
        fid = next((key for key, file in files.items() if file.get("link_id", key) == link), None)

    if tool == "drive.get_file_info":
        if fid not in files:
            out(code=404, msg="not found")
        out(files[fid])
    if tool == "drive.search_files":
        out({"items": [f for f in files.values() if params.get("keyword", "") in f["name"]]})
    if tool in ("drive.list_my_files", "drive.list_files"):
        parent = params.get("parent_id", "0")
        items = [dict(f, type=f.get("type", "file")) for f in files.values() if f.get("parent_id", "0") == parent]
        if params.get("filter_type"):
            items = [f for f in items if f["type"] == params["filter_type"]]
        out({"items": items})
    if tool == "drive.list_latest_items":
        out({"items": list(files.values())[: params.get("page_size", 20)]})
    if tool == "drive.read_file":
        if not params.get("task_id"):
            out({"status": "pending", "task_id": "t1"})
        out({"status": "done", "content": files.get(fid, {}).get("content", ""), "warnings": []})
    if tool == "drive.create_file_with_content" or tool == "drive.create_empty_file":
        new_id = f"f{len(files) + 1}"
        files[new_id] = {"id": new_id, "name": params["name"] + "." + params["file_extension"],
                         "parent_id": params.get("parent_id") or "0", "content": params.get("content", "")}
        out({"file_id": new_id, "link_url": f"https://www.kdocs.cn/l/{new_id}"})
    if tool == "wps.texts.count":
        out({"count": len(files[fid]["paragraphs"])})
    if tool == "wps.texts.content":
        paras = files[fid]["paragraphs"]
        idx = params.get("paragraph_index", 1) - 1
        if params["verb"] == "query":
            out({"content": paras[idx] + "\r"})
        if params["verb"] == "update":
            paras[idx] = params["content"]
            out({})
        if params["verb"] == "insert":
            paras.append(params["text"])
            out({})
    if tool == "wps.texts.replace":
        files[fid]["paragraphs"] = [p.replace(params["find_text"], params["replace_text"]) for p in files[fid]["paragraphs"]]
        out({})
    if tool == "sheet.get_sheets_info":
        cells = files[fid].setdefault("cells", {})
        max_row = max((int(k.split(",")[0]) for k in cells), default=-1)
        out({"sheetsInfo": [{"sheetId": 3, "sheetName": "Sheet1", "isEmpty": not cells, "rowFrom": 0, "rowTo": max(max_row, 0), "colFrom": 0, "colTo": 5}]})
    if tool == "sheet.update_range_data":
        cells = files[fid].setdefault("cells", {})
        for item in params["rangeData"]:
            cells[f"{item['rowFrom']},{item['colFrom']}"] = item["formula"]
        out({})
    if tool == "sheet.get_range_data":
        cells = files[fid].setdefault("cells", {})
        rng = params["range"]
        data = []
        for key, val in cells.items():
            r, c = map(int, key.split(","))
            if rng["rowFrom"] <= r <= rng["rowTo"] and rng["colFrom"] <= c <= rng["colTo"]:
                data.append({"rowFrom": r, "rowTo": r, "colFrom": c, "colTo": c, "cellText": val})
        out({"result": "ok", "detail": {"rangeData": data}})
    if tool == "otl.insert_content":
        files[fid]["content"] = files[fid].get("content", "") + params["content"]
        out({})
    out({"echo": tool})


if __name__ == "__main__":
    main()
