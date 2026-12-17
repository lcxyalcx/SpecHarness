"""Validated local configuration with optional process-only provider credentials."""

from __future__ import annotations

import copy
import json
import math
import os
import re
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit


def _provider(model):
    return {
        "base_url": "https://api.openai.com/v1",
        "model": model,
        "key_env": "OPENAI_API_KEY",
        "input_price": None,
        "output_price": None,
    }


DEFAULT = {
    "weak": _provider("gpt-5.4-mini"),
    "strong": _provider("gpt-5.4"),
    "task_routing": "local",
    "review_mode": "selective",
    "fallback_on_invalid": True,
    "sample_rate": 0.10,
    "escalate_after": 2,
    "readonly_tools": [
        "read",
        "glob",
        "grep",
        "list",
        "read_file",
        "list_files",
        "search_files",
        "search_code",
    ],
}


def validate(config):
    if isinstance(config, dict):
        config = {
            "review_mode": "broad",
            "fallback_on_invalid": True,
            "task_routing": DEFAULT["task_routing"],
            **config,
        }
    if not isinstance(config, dict) or set(config) != set(DEFAULT):
        raise ValueError("请提供完整的两个模型、抽查率、升级阈值和只读工具列表。")
    result = copy.deepcopy(config)
    if result["task_routing"] not in ("local", "llm", "off"):
        raise ValueError("任务路由请选择本地规则、小模型分类或关闭。")
    if result["review_mode"] not in ("broad", "selective"):
        raise ValueError("未知的审核策略。")
    if type(result["fallback_on_invalid"]) is not bool:
        raise ValueError("审核失败时接手的设置必须为布尔值。")
    for role in ("weak", "strong"):
        endpoint = result[role]
        if not isinstance(endpoint, dict) or set(endpoint) != set(DEFAULT[role]):
            raise ValueError(f"{role} 的端点配置字段不完整。")
        for key in ("base_url", "model", "key_env"):
            if not isinstance(endpoint[key], str):
                raise ValueError(f"{role}.{key} 应为文本。")
            endpoint[key] = endpoint[key].strip()
        url = urlsplit(endpoint["base_url"])
        if (
            url.scheme not in ("http", "https")
            or not url.hostname
            or url.username is not None
            or url.password is not None
            or url.query
            or url.fragment
        ):
            raise ValueError(f"{role}.base_url 应为服务根地址，例如 https://host/v1。")
        if not endpoint["model"] or len(endpoint["model"]) > 256:
            raise ValueError(f"{role}.model 应为有效的模型 ID。")
        if endpoint["key_env"] and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", endpoint["key_env"]):
            raise ValueError(f"{role}.key_env 请填写环境变量名，自托管无鉴权端点可留空。")
        for field in ("input_price", "output_price"):
            price = endpoint[field]
            if price is not None and (
                type(price) not in (int, float) or not math.isfinite(price) or price < 0
            ):
                raise ValueError("价格应为每百万 token 的非负美元数，未知时留空。")
    rate = result["sample_rate"]
    if type(rate) not in (float, int) or not 0 <= rate <= 1:
        raise ValueError("抽查率须介于 0 和 1 之间。")
    if type(result["escalate_after"]) is not int or not 1 <= result["escalate_after"] <= 100:
        raise ValueError("升级阈值须为 1 到 100 的整数。")
    names = result["readonly_tools"]
    if (
        not isinstance(names, list)
        or len(names) > 500
        or any(
            not isinstance(n, str) or not re.fullmatch(r"[a-zA-Z0-9_.:/-]{1,128}", n) for n in names
        )
    ):
        raise ValueError("只读工具列表包含无效的名称。")
    result["readonly_tools"] = list(dict.fromkeys(names))
    return result


class Settings:
    def __init__(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "config.json"
        self.lock = threading.RLock()
        self._session_keys = {}
        self.config = validate(
            json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else DEFAULT
        )

    def read(self):
        with self.lock:
            return copy.deepcopy(self.config)

    def runtime(self):
        with self.lock:
            return copy.deepcopy(self.config), self._session_keys.copy()

    def setup(self):
        with self.lock:
            return {
                "config": self.read(),
                "credentials": {
                    role: {
                        "session_key_set": role in self._session_keys,
                        "env_key_set": bool(os.environ.get(self.config[role]["key_env"])),
                    }
                    for role in ("weak", "strong")
                },
            }

    def save(self, incoming, *, api_keys=None):
        config = validate(incoming)
        updates = {} if api_keys is None else api_keys
        if not isinstance(updates, dict) or updates.keys() - {"weak", "strong"}:
            raise ValueError("无效的临时密钥字段。")
        for key in updates.values():
            if key is not None and (
                not isinstance(key, str)
                or not key
                or len(key) > 4096
                or not key.isascii()
                or any(ord(c) < 33 or ord(c) > 126 for c in key)
            ):
                raise ValueError("临时密钥必须为非空的可打印字符。")
        with self.lock:
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=self.path.parent, suffix=".tmp", delete=False
            ) as f:
                tmp = Path(f.name)
                json.dump(config, f, ensure_ascii=False, indent=2)
            try:
                os.replace(tmp, self.path)
            finally:
                tmp.unlink(missing_ok=True)
            for role in ("weak", "strong"):
                if config[role]["base_url"] != self.config[role]["base_url"] or role in updates:
                    self._session_keys.pop(role, None)
                if updates.get(role):
                    self._session_keys[role] = updates[role]
            self.config = config
        return copy.deepcopy(config)
