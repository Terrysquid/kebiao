import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from ipaddress import IPv4Address, IPv4Network
import json
from pathlib import Path
from threading import Thread
from aiohttp import web
from config import APP_DIR, BIRTHDAY_MINUTES, DEFAULT_FONT, LAYOUT_LIMITS, REMOTE_PORT, Colors, Config, ConfigFile, Layout
from config import duty_table, file_version, load_config, save_config

WEB = Path(__file__).parent / "web"
SCHEDULE_FIELDS = ("periods", "week", "breaks", "visible_breaks", "overrides")
LAN = tuple(IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))

def local_address(address: str) -> bool:
    try:
        ip = IPv4Address(address)
    except ValueError:
        return False
    return ip.is_loopback or any(ip in net for net in LAN)

def error(status: int, message: str) -> web.Response:
    return web.json_response({"error": message}, status=status)

def available_fonts() -> list[str]:
    try:
        files = (APP_DIR / "fonts").glob("*.ttf", case_sensitive=False)
        return sorted((p.name for p in files if p.is_file()), key=str.casefold)
    except OSError:
        return []

def page_data(config: Config, key: str) -> Config:
    if key == "text":
        display = config.get("display", {})
        return {
            "extra_text": "\n".join(config.get("extra_text", [])),
            "note": display.get("note", ""),
            "before_school": display.get("before_school", "早上好"),
            "after_school": display.get("after_school", "没课了")
        }
    if key == "duty":
        return duty_table(config.get("duty", {}))
    if key == "schedule":
        return {field: config[field] for field in SCHEDULE_FIELDS}
    section = config.get(key, {})
    if key == "display":
        return {
            "colors": asdict(Colors(**section.get("colors", {}))),
            "layout": asdict(Layout(**section.get("layout", {}))),
            "font_file": section.get("font_file", DEFAULT_FONT),
            "schedule_side": section.get("schedule_side", "left"),
            "in_class": section.get("in_class", "time_range")
        }
    return {
        "enabled": section.get("enabled", False),
        "time": section.get("time", "07:45"),
        "duration_minutes": section.get("duration_minutes", BIRTHDAY_MINUTES),
        "students": [{"name": s["name"], "date": s["date"]} for s in section.get("students", [])]
    }

def update_page(config: Config, key: str, values: Config, current: Config) -> None:
    if key == "text":
        if not all(isinstance(value, str) for value in values.values()):
            raise ValueError("请填写文字")
        if "extra_text" in values:
            text = values.pop("extra_text")
            if len(text) > 4096:
                raise ValueError("请填写不超过 4096 个字符的文字")
            config["extra_text"] = text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if text else []
        if values:
            config.setdefault("display", {}).update(values)
        return
    if key == "duty":
        config["duty"] = values
        return
    if key == "schedule":
        config.update({field: values[field] for field in SCHEDULE_FIELDS})
        return
    if key == "display":
        colors = values["colors"]
        if not isinstance(colors, dict) or colors.keys() != current["colors"].keys():
            raise ValueError("请设置背景、正文、课间文字和描边颜色")
        layout = values["layout"]
        if not isinstance(layout, dict) or layout.keys() != current["layout"].keys():
            raise ValueError("请填写完整的字号和位置设置")
        font = values["font_file"]
        if font not in ("", current["font_file"]) and font not in available_fonts():
            raise ValueError("请从白板的 fonts 文件夹中选择字体")
    elif key == "birthdays":
        students = values["students"]
        if not isinstance(students, list) or any(not isinstance(s, dict) or s.keys() != {"name", "date"} for s in students):
            raise ValueError("每位同学只需填写姓名和生日月日")
        if students == current["students"] and key in config:
            values = {**values, "students": config[key]["students"]}
    config.setdefault(key, {}).update(values)

class Remote:
    def __init__(self, settings: ConfigFile, port: int, host: str = "127.0.0.1") -> None:
        self.settings = settings
        self.loop = asyncio.new_event_loop()
        self.thread = Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        try:
            self.port = asyncio.run_coroutine_threadsafe(self.start(host, port), self.loop).result()
        except Exception:
            self.close()
            raise

    async def start(self, host: str, port: int) -> int:
        app = web.Application(middlewares=[self.check_request], client_max_size=65536)
        for name in ("index.html", "app.js", "display.js", "sheet.js", "schedule.js", "duty.js", "style.css"):
            app.router.add_get("/" if name == "index.html" else "/" + name, self.asset)
        route = "/api/{page:text|display|schedule|duty|birthdays}"
        app.router.add_get(route, self.settings_page)
        app.router.add_post(route, self.settings_page)
        self.runner = web.AppRunner(app, access_log=None, shutdown_timeout=0.3, keepalive_timeout=10)
        await self.runner.setup()
        await web.TCPSite(self.runner, host, port).start()
        return self.runner.addresses[0][1]

    def close(self) -> None:
        if self.loop.is_closed():
            return
        try:
            if hasattr(self, "runner"):
                asyncio.run_coroutine_threadsafe(self.runner.cleanup(), self.loop).result()
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.thread.join()
            self.loop.close()

    @web.middleware
    async def check_request(self, request: web.Request,
                            handler: Callable[[web.Request], Awaitable[web.StreamResponse]]) -> web.StreamResponse:
        if request.transport is None:
            return error(400, "连接已断开")
        address, port = request.transport.get_extra_info("sockname")[:2]
        hosts = {f"{address}:{port}"}
        if address == "127.0.0.1":
            hosts.add(f"localhost:{port}")
        origin = request.headers.get("Origin")
        if not local_address(request.remote) or not local_address(address) or request.host not in hosts:
            return error(403, "仅允许本机或局域网地址")
        if origin and origin != "http://" + request.host:
            return error(403, "请求来源不匹配")
        response = await handler(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        return response

    async def asset(self, request: web.Request) -> web.Response:
        name = request.path[1:] or "index.html"
        path = WEB / name
        mime = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}
        return web.Response(body=path.read_bytes(), content_type=mime[path.suffix], charset="utf-8")

    async def settings_page(self, request: web.Request) -> web.Response:
        key = request.match_info["page"]
        if request.method == "POST":
            if request.content_type != "application/json":
                return error(415, "请使用 JSON")
            try:
                if key in ("schedule", "duty"):
                    request = request.clone(client_max_size=1024 * 1024)
                data = json.loads((await request.read()).decode("utf-8"))
                if not isinstance(data, dict) or set(data) != {key, "previous"}:
                    return error(400, "只能修改当前页面的设置")
                json.dumps(data[key], ensure_ascii=False, allow_nan=False).encode("utf-8")
            except web.HTTPRequestEntityTooLarge:
                return error(413, "本次提交的内容过长")
            except (ValueError, RecursionError):
                return error(400, "数据格式错误")
        try:
            path = self.settings.path
            source = path if path.exists() else self.settings.source
            version = file_version(source)
            config = load_config(source)
            remote = config.get("remote", {})
            if not remote.get("enabled") or remote.get("port", REMOTE_PORT) != self.port:
                return error(503, "远程管理已关闭或地址已更改")
            current = page_data(config, key)
            if request.method == "POST":
                values, previous = data[key], data["previous"]
                if any(not isinstance(item, dict) or item.keys() != current.keys() for item in (values, previous)):
                    return error(400, "设置项不完整或包含未知字段")
                if key == "text":
                    values = {k: v for k, v in values.items() if v != previous[k]}
                if any(current[k] != previous[k] for k in values):
                    return error(409, "其他人已更新，请复制草稿后刷新页面")
                if values:
                    try:
                        update_page(config, key, values, current)
                        save_config(config, path, expected=version)
                    except ValueError as exc:
                        return error(400, str(exc))
                    current = page_data(config, key)
            result = {key: current}
            if key == "display":
                result["options"] = {"fonts": available_fonts(), "defaults": asdict(Layout()), "limits": LAYOUT_LIMITS}
            return web.json_response(result)
        except FileExistsError:
            return error(409, "配置已变化，请复制草稿后刷新页面")
        except (OSError, ValueError, RecursionError):
            return error(503, "无法读写配置，请在白板上检查 settings.json")
