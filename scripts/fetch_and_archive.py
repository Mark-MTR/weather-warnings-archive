import hashlib
import json
import os
import sys
import time
import uuid
import subprocess  # 新增：调用系统原生命令
from datetime import datetime
import xml.etree.ElementTree as ET

# ---------- 配置（保持原样） ----------
APIS = {
    "szWarn_all": {
        "url": "https://weather.121.com.cn/data_cache/szWeather/warn/szWarn_all.json",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://weather.sz.gov.cn/",
            "Accept": "application/json, text/plain, */*",
        },
    },
    "szAlarm": {
        "url": "https://weather.121.com.cn/data_cache/szWeather/alarm/szAlarm.json",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://weather.sz.gov.cn/",
            "Accept": "application/json, text/plain, */*",
        },
    },
    "szImportantTips": {
        "url": "https://weather.121.com.cn/data_cache/szWeather/szImportantTips.json",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://weather.sz.gov.cn/",
            "Accept": "application/json, text/plain, */*",
        },
    },
    "szWarnPre": {
        "url": "https://tf.121.com.cn/weather/typhoonWeb/lwsWarnpre.txt",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://weather.sz.gov.cn/",
            "Accept": "application/json, text/plain, */*",
        },
    },
    "hk_swt": "https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=swt&lang=sc",
    "mo_specInfo_xml":   {"url": "https://xml.dsmg.gov.mo/specInfo.xml",       "method": "GET", "type": "xml"},
    "mo_specInfo2_xml":  {"url": "https://xml.dsmg.gov.mo/specInfo2.xml",      "method": "GET", "type": "xml"},
    "mo_specInfo3_xml":  {"url": "https://xml.dsmg.gov.mo/specInfo3.xml",      "method": "GET", "type": "xml"},
    "mo_specInfo4_xml":  {"url": "https://xml.dsmg.gov.mo/specInfo4.xml",      "method": "GET", "type": "xml"},
    "mo_SS_prob_xml":    {"url": "https://xml.dsmg.gov.mo/SS_prob.xml",        "method": "GET", "type": "xml"},
    "mo_TC_prob_xml":    {"url": "https://xml.dsmg.gov.mo/TC_prob.xml",        "method": "GET", "type": "xml"},
    "mo_hc_air_xml":     {"url": "https://xml.dsmg.gov.mo/hc_air.xml",         "method": "GET", "type": "xml"},
    "mo_tempDropAlert_xml":     {"url": "https://xml.dsmg.gov.mo/tempDropAlert.xml",     "method": "GET", "type": "xml"},
    "mo_temperatureAlert_xml":  {"url": "https://xml.dsmg.gov.mo/temperatureAlert.xml",  "method": "GET", "type": "xml"},
    "mo_fireRiskAlert_xml":     {"url": "https://xml.dsmg.gov.mo/fireRiskAlert.xml",     "method": "GET", "type": "xml"},
    "mo_rainstormWarning":    "https://cdn.dsmg.gov.mo/uploads/weather/zh-CN/rainstormWarning.json",
    "mo_thunderstormWarning": "https://cdn.dsmg.gov.mo/uploads/weather/zh-CN/thunderstormWarning.json",
    "mo_stormsurgeWarning":   "https://cdn.dsmg.gov.mo/uploads/weather/zh-CN/stormsurgeWarning.json",
    "mo_typhoonWarning":      "https://cdn.dsmg.gov.mo/uploads/weather/zh-CN/typhoonWarning.json",
    "mo_monsoonWarning":      "https://cdn.dsmg.gov.mo/uploads/weather/zh-CN/monsoonWarning.json",
    "mo_activeWarning":       "https://cdn.dsmg.gov.mo/uploads/weather/zh-CN/activeWarning.json",
    "mo_invalidWarning":      "https://cdn.dsmg.gov.mo/uploads/weather/zh-CN/invalidWarning.json",
    "mo_tsunamiWarning":      "https://cdn.dsmg.gov.mo/uploads/weather/zh-CN/tsunamiWarning.json",
    "mo_specialAlert":        "https://cdn.dsmg.gov.mo/uploads/weather/zh-CN/specialAlert.json",
}

CACHE_DIR = ".cache"
CACHE_FILE = os.path.join(CACHE_DIR, "last_hash.json")
DATA_DIR = "data"

# === 防缓存配置 ===
DEFAULT_HEADERS = {
    "User-Agent": "GitHub-Actions-Archive/1.0 (+force-refresh)",
    "Cache-Control": "no-cache, no-store, max-age=0, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}

REQUEST_TIMEOUT = 30
MAX_RETRIES = 3          # 每个变体最多尝试次数
RETRY_BACKOFF = 2        # 重试退避基数（秒）


# ---------- 哈希（不变） ----------
def stable_hash_json(content: str) -> str:
    try:
        data = json.loads(content)
        def remove_dynamic(obj):
            if isinstance(obj, dict):
                for key in list(obj.keys()):
                    if key.lower() in {"updatetime", "pubtime", "timestamp", "fetchtime", "生成时间"}:
                        del obj[key]
                    else:
                        remove_dynamic(obj[key])
            elif isinstance(obj, list):
                for item in obj:
                    remove_dynamic(item)
        remove_dynamic(data)
        stable_str = json.dumps(data, sort_keys=True, ensure_ascii=False)
        return hashlib.md5(stable_str.encode("utf-8")).hexdigest()
    except Exception:
        return hashlib.md5(content.encode("utf-8")).hexdigest()


def stable_hash_xml(content: str) -> str:
    try:
        root = ET.fromstring(content)
        dynamic_tags = {"updatetime", "pubtime", "timestamp", "fetchtime", "生成时间"}
        def clean_node(node):
            for child in list(node):
                clean_node(child)
                tag = child.tag.split("}")[-1].lower()
                if tag in dynamic_tags:
                    node.remove(child)
        clean_node(root)
        stable_raw = ET.tostring(root, encoding="utf-8", method="xml")
        return hashlib.md5(stable_raw).hexdigest()
    except Exception:
        return hashlib.md5(content.encode("utf-8")).hexdigest()


def compute_hash(content: str, data_type: str = "json") -> str:
    if data_type == "xml":
        return stable_hash_xml(content)
    return stable_hash_json(content)


# ---------- 缓存工具（不变） ----------
def load_cache():
    if not os.path.exists(CACHE_FILE):
        return {}
    with open(CACHE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_cache(cache_dict):
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache_dict, f, indent=2)


def add_cache_buster(url: str) -> str:
    """加时间戳 + 随机数，绕过 CDN 缓存"""
    sep = "&" if "?" in url else "?"
    nonce = f"{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}"
    return f"{url}{sep}_nocache={nonce}"


# ---------- 抓取核心：改用 subprocess 调用原生 curl ----------
def fetch_content(url, method, headers, body, api_name):
    """
    抓取内容；使用系统原生的 curl 绕过 Python requests 指纹拦截。
    """
    variants = [("with-buster", True), ("url-only", False)] if method == "GET" \
               else [("url-only", False)]

    for variant_name, use_buster in variants:
        for attempt in range(1, MAX_RETRIES + 1):
            req_url = add_cache_buster(url) if use_buster else url
            
            # 构建 curl 命令：-s静默 -L跟随重定向 --compressed解压
            cmd = ["curl", "-s", "-L", "--compressed"]
            
            # 注入请求头
            for k, v in headers.items():
                cmd.extend(["-H", f"{k}: {v}"])
                
            # 处理 POST 请求
            if method == "POST":
                cmd.extend(["-X", "POST"])
                if body is not None:
                    if not any(k.lower() == 'content-type' for k in headers):
                        cmd.extend(["-H", "Content-Type: application/json"])
                    cmd.extend(["-d", json.dumps(body)])
            
            # 将 HTTP 状态码附加在输出末尾，用于后续切割判断
            cmd.extend(["-w", "\n---CURL_HTTP_CODE:%{http_code}---"])
            cmd.append(req_url)
            
            try:
                # 执行命令，超时控制
                process = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', timeout=REQUEST_TIMEOUT)
                
                if process.returncode != 0:
                    err = process.stderr.strip()
                    print(f"[错误] {api_name} 抓取失败（{variant_name} 第 {attempt}/{MAX_RETRIES} 次）: curl 退出码 {process.returncode} {err}", file=sys.stderr)
                    if attempt < MAX_RETRIES:
                        time.sleep(RETRY_BACKOFF * attempt)
                        continue
                    break
                
                output = process.stdout
                http_code = ""
                
                # 分离 HTTP 状态码和正文
                if "---CURL_HTTP_CODE:" in output:
                    content, code_part = output.rsplit("---CURL_HTTP_CODE:", 1)
                    http_code = code_part.replace("-", "").strip()
                    if content.endswith("\n"):
                        content = content[:-1]
                else:
                    content = output
                
                # 判断状态码（如果不是 2xx 说明失败了，比如 403/404/500）
                if http_code and not http_code.startswith("2"):
                    print(f"[错误] {api_name} 返回 HTTP {http_code}（{variant_name} 第 {attempt}/{MAX_RETRIES} 次）", file=sys.stderr)
                    if attempt < MAX_RETRIES:
                        time.sleep(RETRY_BACKOFF * attempt)
                        continue
                    break
                
                # 空内容检测
                if not content or not content.strip():
                    print(f"[警告] {api_name} 返回空内容（{variant_name} 第 {attempt} 次）")
                    if attempt < MAX_RETRIES:
                        time.sleep(RETRY_BACKOFF * attempt)
                        continue
                    break
                
                # 成功拿到正常数据，直接返回正文
                return content

            except subprocess.TimeoutExpired:
                print(f"[错误] {api_name} 请求超时（{variant_name} 第 {attempt}/{MAX_RETRIES} 次）", file=sys.stderr)
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_BACKOFF * attempt)
                    continue
                break
            except Exception as e:
                print(f"[错误] {api_name} 抓取异常 {e}（{variant_name} 第 {attempt}/{MAX_RETRIES} 次）", file=sys.stderr)
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_BACKOFF * attempt)
                    continue
                break

    print(f"[错误] {api_name} 所有变体均失败", file=sys.stderr)
    return None


# ---------- 抓取 + 存档（保持原样） ----------
def fetch_and_save(api_name, api_config, cache):
    if isinstance(api_config, str):
        url = api_config
        method = "GET"
        headers = {}
        body = None
        data_type = "json"
    else:
        url = api_config["url"]
        method = api_config.get("method", "GET").upper()
        headers = api_config.get("headers", {})
        body = api_config.get("body", None)
        data_type = api_config.get("type", "json")

    req_headers = {**DEFAULT_HEADERS, **headers}
    content = fetch_content(url, method, req_headers, body, api_name)
    if content is None:
        return False

    new_hash = compute_hash(content, data_type)
    old_hash = cache.get(api_name, "")
    print(f"[哈希] {api_name}  旧: {old_hash or '(空)'}  新: {new_hash}")

    if new_hash == old_hash:
        print(f"[跳过] {api_name} 无更新")
        return False

    now = datetime.now()
    dir_path = os.path.join(DATA_DIR, str(now.year), f"{now.month:02d}")
    os.makedirs(dir_path, exist_ok=True)

    timestamp = now.strftime("%Y%m%d_%H%M%S")
    ext = "xml" if data_type == "xml" else "json"
    filepath = os.path.join(dir_path, f"{api_name}_{timestamp}.{ext}")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)

    cache[api_name] = new_hash
    print(f"[存档] {filepath}")
    return True


def main():
    cache = load_cache()
    any_updated = False
    for api_name, api_config in APIS.items():
        if fetch_and_save(api_name, api_config, cache):
            any_updated = True

    if any_updated:
        save_cache(cache)
        print("检测到更新，已保存新文件并更新缓存。")
    else:
        print("所有 API 均无更新。")


if __name__ == "__main__":
    main()
