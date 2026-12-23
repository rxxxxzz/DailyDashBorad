#!/usr/bin/env python3
"""采集 GitHub 热点 AI 项目并生成静态数据文件。

只依赖 Python 标准库，可在 GitHub Actions 中直接运行。

用法：
    python scripts/update_data.py --data-dir data

环境变量：
    GITHUB_TOKEN    GitHub Token（强烈建议在 CI 中提供，提高 API 速率限制）
    LLM_API_KEY     可选，OpenAI 兼容接口的 API Key，用于生成中文简介
    LLM_BASE_URL    可选，默认 https://api.openai.com/v1
    LLM_MODEL       可选，默认 gpt-4o-mini
"""

import argparse
import json
import math
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GITHUB_API_URL = "https://api.github.com"
MAX_REPOS = 150
BREAKOUT_SLOTS = 30
HISTORY_KEEP_DAYS = 45
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")

# 核心 AI 主题（每个主题分别抓取近 60 天新晋 + 高星标热门）
AI_TOPICS = [
    "artificial-intelligence",
    "machine-learning",
    "deep-learning",
    "llm",
    "ai-agents",
    "agentic-ai",
    "generative-ai",
    "langchain",
    "rag",
    "mcp",
    "computer-vision",
    "nlp",
    "openai",
    "claude",
    "diffusion-models",
    "fine-tuning",
    "multimodal",
    "prompt-engineering",
]

# AI 产品 / 框架 / 配套 / 基础设施 / 新兴方向主题（单次查询按星标排序）
AI_CATEGORY_TOPICS = [
    "ai-tools",
    "ai-agent",
    "ai-framework",
    "agent-framework",
    "multi-agent",
    "ai-coding",
    "coding-agent",
    "llmops",
    "ai-infrastructure",
    "local-llm",
    "vector-database",
    "ai-assistant",
    "ai-product",
    "workflow-automation",
    "text-to-speech",
    "image-generation",
    "speech-recognition",
    "agent-memory",
    "context-engineering",
    "mcp-server",
    "model-context-protocol",
    "llm-inference",
    "evaluation",
    "observability",
]

# 关键词搜索：补全没有打 AI topic 标签的项目（AI 产品/框架/配套/术语）
AI_KEYWORDS = [
    "AI agent",
    "AI framework",
    "AI coding",
    "AI assistant",
    "AI product",
    "LLM",
    "large language model",
    "model context protocol",
    "RAG",
    "diffusion model",
    "context engineering",
    "agent memory",
    "agent harness",
    "computer use",
    "local LLM",
    "inference engine",
]

# 项目分类（可命中多个）
CATEGORY_RULES = [
    (
        "AI 框架",
        [
            "framework", "langchain", "llamaindex", "llama-index", "rag", "agent",
            "mcp", "orchestration", "sdk", "library", "dify", "autogen", "crewai",
            "semantic-kernel", "workflow", "multi-agent",
        ],
    ),
    (
        "AI 产品",
        [
            "assistant", "chatbot", "chat", "coding", "code", "ide", "productivity",
            "app", "application", "saas", "desktop", "browser", "search", "writing",
            "design", "video", "image", "music", "voice", "speech", "computer-use",
        ],
    ),
    (
        "AI 配套",
        [
            "tool", "tooling", "cli", "prompt", "context", "memory", "harness", "eval",
            "evaluation", "observability", "tracing", "benchmark", "dataset", "vector",
            "embedding", "plugin", "extension", "skill", "ops", "monitoring", "gateway",
            "proxy",
        ],
    ),
    (
        "基础设施",
        [
            "inference", "serving", "vllm", "ollama", "llama.cpp", "local-llm", "gpu",
            "cuda", "quantization", "deploy", "runtime", "engine", "cluster", "infra",
            "infrastructure", "fine-tuning", "lora", "distributed", "training",
        ],
    ),
    (
        "模型与研究",
        [
            "model", "transformer", "nlp", "machine-learning", "deep-learning", "research",
            "pretrain", "rlhf", "reasoning", "embedding", "dataset", "fine-tuning",
        ],
    ),
    (
        "多模态",
        [
            "multimodal", "vision", "image", "video", "audio", "speech", "voice",
            "diffusion", "stable-diffusion", "tts", "text-to-speech", "speech-recognition",
            "vlm", "vision-language",
        ],
    ),
]

# 方向与术语雷达：canonical term, 展示名称, 匹配模式
TREND_TERMS = [
    ("harness", "Agent Harness", ["agent harness", "harness"]),
    ("memory", "Agent Memory", ["agent memory", "memory"]),
    ("context engineering", "Context Engineering", ["context engineering"]),
    ("mcp", "MCP", ["mcp", "model context protocol", "mcp-server"]),
    ("multi-agent", "Multi-Agent", ["multi-agent", "multi agent", "multiagent"]),
    ("coding agent", "Coding Agent", ["coding agent", "code agent", "ai coding"]),
    ("computer use", "Computer Use", ["computer use", "computer-use"]),
    ("rag", "RAG", ["rag", "retrieval augmented generation", "retrieval-augmented"]),
    ("agent framework", "Agent Framework", ["agent framework", "agent-framework"]),
    ("eval", "Eval", ["evals", "evaluation", "llm eval"]),
    ("observability", "Observability", ["observability", "tracing", "llm observability"]),
    ("tool use", "Tool Calling", ["tool use", "tool calling", "function calling"]),
    ("subagent", "Subagent", ["subagent", "sub-agent", "subagents"]),
    ("skills", "Agent Skills", ["agent skills", "agent skill", "skills"]),
    ("guardrails", "Guardrails", ["guardrail", "guardrails"]),
    ("inference", "Inference", ["inference engine", "llm inference", "vllm", "serving"]),
    ("quantization", "Quantization", ["quantization", "quantized", "gguf"]),
    ("reasoning", "Reasoning", ["reasoning model", "reasoning", "chain-of-thought", "test-time compute"]),
    ("voice", "Voice Agent", ["voice agent", "voice-ai", "voice ai", "text-to-speech", "tts"]),
    ("video", "Video Generation", ["text-to-video", "video generation", "video-gen"]),
    ("vlm", "VLM", ["vlm", "vision-language", "vision language"]),
    ("rl", "RL / RLHF", ["grpo", "rlhf", "reinforcement learning"]),
    ("workflow", "Workflow Automation", ["workflow automation", "ai workflow", "agent workflow"]),
    ("local llm", "Local LLM", ["local llm", "local-llm", "ollama", "llama.cpp"]),
]

_TERM_PATTERN_CACHE: Dict[str, "re.Pattern"] = {}


def matches_term(text: str, pattern: str) -> bool:
    key = pattern.lower()
    compiled = _TERM_PATTERN_CACHE.get(key)
    if compiled is None:
        compiled = re.compile(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])")
        _TERM_PATTERN_CACHE[key] = compiled
    return bool(compiled.search(text))


def log(message: str) -> None:
    print(f"[update_data] {message}", flush=True)


def http_json(
    url: str,
    headers: Dict[str, str],
    params: Optional[Dict[str, object]] = None,
    method: str = "GET",
    body: Optional[dict] = None,
    retries: int = 4,
    timeout: int = 30,
) -> Optional[dict]:
    """带重试的 JSON 请求。失败返回 None，不中断整个更新流程。"""
    if params:
        url = f"{url}?{urlencode(params)}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request_headers = dict(headers)
    if data is not None:
        request_headers.setdefault("Content-Type", "application/json")

    for attempt in range(retries):
        try:
            request = Request(url, data=data, headers=request_headers, method=method)
            with urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except HTTPError as error:
            status = error.code
            retry_after = error.headers.get("Retry-After") if error.headers else None
            if status in (403, 429, 500, 502, 503, 504):
                wait = 10 + attempt * 15
                if retry_after and retry_after.isdigit():
                    wait = min(int(retry_after), 120)
                if status == 403:
                    remaining = error.headers.get("X-RateLimit-Remaining") if error.headers else None
                    if remaining != "0" and attempt < retries - 1:
                        wait = 15
                log(f"请求失败 HTTP {status}，{wait}s 后重试 ({attempt + 1}/{retries})")
                time.sleep(wait)
                continue
            log(f"请求失败 HTTP {status}: {url}")
            return None
        except (URLError, TimeoutError, json.JSONDecodeError) as error:
            wait = 5 + attempt * 10
            log(f"请求异常 {error}，{wait}s 后重试 ({attempt + 1}/{retries})")
            time.sleep(wait)
    return None


def github_headers() -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "ai-project-star-map-collector",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def search_repositories(query: str, per_page: int, headers: Dict[str, str]) -> List[dict]:
    payload = http_json(
        f"{GITHUB_API_URL}/search/repositories",
        headers,
        params={
            "q": query,
            "sort": "stars",
            "order": "desc",
            "per_page": per_page,
        },
    )
    if not payload:
        return []
    return payload.get("items", []) or []


def parse_github_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None


def collect_repositories() -> Dict[int, dict]:
    """通过 GitHub Search API 采集候选 AI 项目，按 github_id 去重。"""
    headers = github_headers()
    sleep_seconds = 2.5 if headers.get("Authorization") else 6.5
    today = datetime.now(timezone.utc).date()
    created_since = (today - timedelta(days=60)).isoformat()

    queries: List[Tuple[str, int]] = []
    for topic in AI_TOPICS:
        # 近 60 天新晋热门项目
        queries.append((f"topic:{topic} created:>={created_since}", 50))
        # 长期热门项目（高星标的 AI 基础设施 / 明星项目）
        queries.append((f"topic:{topic} stars:>=1000", 30))

    # AI 产品 / 框架 / 配套 / 新兴方向主题
    for topic in AI_CATEGORY_TOPICS:
        queries.append((f"topic:{topic}", 50))

    # 关键词搜索，补全没有打 AI topic 标签的项目
    for keyword in AI_KEYWORDS:
        queries.append((f'"{keyword}" in:name,description created:>={created_since}', 50))
        queries.append((f'"{keyword}" in:name,description stars:>=1500', 30))

    repositories: Dict[int, dict] = {}
    for index, (query, per_page) in enumerate(queries):
        log(f"搜索 {index + 1}/{len(queries)}: {query}")
        items = search_repositories(query, per_page, headers)
        for item in items:
            repo_id = item.get("id")
            if not repo_id:
                continue
            existing = repositories.get(repo_id)
            if existing is None:
                repositories[repo_id] = item
            else:
                # 重复项目保留星标更高的记录
                if item.get("stargazers_count", 0) > existing.get("stargazers_count", 0):
                    repositories[repo_id] = item
        if index < len(queries) - 1:
            time.sleep(sleep_seconds)

    log(f"共采集到 {len(repositories)} 个去重仓库")
    return repositories


def load_json(path: Path, default):
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return default


def compute_growth(
    repo_id: int,
    stars: int,
    today: date,
    prev_repos: Dict[int, dict],
    history: Dict[str, Dict[str, int]],
) -> Tuple[int, float]:
    """返回 (今日新增星标, 近 7 日日均新增星标)。"""
    prev = prev_repos.get(repo_id)
    if prev and isinstance(prev.get("stars"), (int, float)):
        daily_stars = max(0, int(stars - prev["stars"]))
    else:
        # 历史文件中找最近的快照作为兜底
        snapshots = history.get(str(repo_id), {})
        dates = sorted(snapshots.keys())
        if dates:
            daily_stars = max(0, int(stars - snapshots[dates[-1]]))
        else:
            daily_stars = 0

    snapshots = history.get(str(repo_id), {})
    newer_dates = [d for d in snapshots if d < today.isoformat()]
    weekly_avg = 0.0
    if newer_dates:
        # 优先取 7 天前附近的快照，否则取最早可用快照
        target = (today - timedelta(days=7)).isoformat()
        past_dates = [d for d in newer_dates if d <= target]
        baseline_date = max(past_dates) if past_dates else min(newer_dates)
        try:
            baseline = date.fromisoformat(baseline_date)
            span = max(1, (today - baseline).days)
            delta = max(0, int(stars - snapshots[baseline_date]))
            weekly_avg = delta / span
        except ValueError:
            weekly_avg = 0.0
    return daily_stars, weekly_avg


def compute_heat(
    stars: int,
    forks: int,
    daily_stars: int,
    weekly_avg: float,
    created_at: Optional[datetime],
    pushed_at: Optional[datetime],
    archived: bool,
    stars_per_day: float = 0.0,
    relative_growth: float = 0.0,
) -> float:
    """综合热度得分：兼顾体量、增长速度、相对增速、新鲜度与活跃度。"""
    total_score = (
        math.log10(max(stars, 0) + 1) * 8
        + math.log10(max(forks, 0) + 1) * 3
        + math.log10(max(stars_per_day, 0.0) + 1) * 16
        + min(max(relative_growth, 0.0), 10.0) * 2
    )
    velocity_score = daily_stars * 10 + weekly_avg * 4

    recency_score = 0.0
    if created_at is not None:
        age_days = max(0.0, (datetime.now(timezone.utc) - created_at).total_seconds() / 86400)
        if age_days <= 90:
            recency_score = (1 - age_days / 90) * 25

    active_score = 0.0
    if pushed_at is not None:
        pushed_days = max(0.0, (datetime.now(timezone.utc) - pushed_at).total_seconds() / 86400)
        if pushed_days <= 7:
            active_score = 8

    penalty = 0.6 if archived else 1.0
    return round(
        (total_score + velocity_score + recency_score + active_score) * penalty, 2
    )


def compute_breakout_score(
    stars: int,
    daily_stars: int,
    weekly_avg: float,
    age_days: float,
    stars_per_day: float,
    relative_growth: float,
    archived: bool,
) -> float:
    """黑马得分：偏好年轻且增长速度快的项目，避免被高星老项目完全遮蔽。"""
    young_bonus = max(0.0, 180.0 - age_days) / 180.0 * 30 if age_days <= 180 else 0.0
    score = (
        math.log10(max(stars_per_day, 0.0) + 1) * 18
        + young_bonus
        + min(max(relative_growth, 0.0), 20.0) * 3
        + daily_stars * 0.8
        + weekly_avg * 0.4
        + math.log10(max(stars, 0) + 1) * 2.5
    )
    if archived:
        score *= 0.6
    return round(score, 2)


def fallback_summary(repo: dict) -> str:
    """在没有 LLM 时保证每个项目都有中文简介。"""
    language = repo.get("language") or "多种语言"
    topics = repo.get("topics") or []
    topic_text = "、".join(topics[:4]) if topics else "人工智能"
    stars = repo.get("stars", 0)
    daily = repo.get("daily_stars", 0)
    created = repo.get("created_at") or ""
    created_year = created[:4] if len(created) >= 4 else "近期"
    grow_text = f"，今日新增 {daily} 个 Star" if daily else ""
    return (
        f"这是一个以 {language} 为主的热门 AI 项目，主要聚焦 {topic_text} 方向，"
        f"目前累计获得 {stars:,} 个 Star{grow_text}，创建于 {created_year} 年。"
    )


def has_cjk(text: str) -> bool:
    return bool(CJK_RE.search(text or ""))


def llm_config() -> Tuple[str, str, str]:
    """读取 LLM 配置。优先使用 GitHub Secret 中的 DEEPSEEK_API_KEY。"""
    deepseek_key = (os.getenv("DEEPSEEK_API_KEY") or "").strip()
    legacy_key = (os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or "").strip()
    if deepseek_key:
        api_key = deepseek_key
        default_base = "https://api.deepseek.com"
        default_model = "deepseek-chat"
    else:
        api_key = legacy_key
        default_base = "https://api.openai.com/v1"
        default_model = "gpt-4o-mini"
    base_url = (
        os.getenv("DEEPSEEK_BASE_URL") or os.getenv("LLM_BASE_URL") or default_base
    ).rstrip("/")
    model = os.getenv("DEEPSEEK_MODEL") or os.getenv("LLM_MODEL") or default_model
    return api_key, base_url, model


def chat_completion(
    messages: List[dict],
    api_key: str,
    base_url: str,
    model: str,
    temperature: float = 0.3,
    timeout: int = 90,
) -> Optional[str]:
    response = http_json(
        f"{base_url.rstrip('/')}/chat/completions",
        {
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "ai-project-star-map-collector",
        },
        method="POST",
        body={
            "model": model,
            "temperature": temperature,
            "messages": messages,
        },
        retries=2,
        timeout=timeout,
    )
    if not response:
        return None
    try:
        content = response["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None
    return str(content).strip() if content else None


def call_llm_batch(
    items: List[dict], api_key: str, base_url: str, model: str
) -> Dict[str, str]:
    """调用 OpenAI 兼容接口，为一批项目生成简洁中文简介。"""
    payload_items = [
        {"full_name": item["full_name"], "description": item.get("description", "")}
        for item in items
    ]
    system_prompt = (
        "你是一个技术编辑，负责把 GitHub 热门项目的英文简介概括为简洁、准确、自然的中文简介。"
        "每条简介控制在 60 个汉字以内，说明项目是什么、能做什么，不要编造信息。"
        "只输出一个 JSON 对象，格式为 {\"summaries\": [{\"full_name\": \"...\", \"summary\": \"...\"}]}。"
    )
    user_prompt = (
        "请为以下 GitHub 项目生成中文简介：\n"
        + json.dumps(payload_items, ensure_ascii=False)
    )
    content = chat_completion(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        api_key=api_key,
        base_url=base_url,
        model=model,
        temperature=0.2,
        timeout=60,
    )
    if not content:
        return {}
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, re.S)
        if not match:
            return {}
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}
    summaries = parsed.get("summaries", []) if isinstance(parsed, dict) else []
    result: Dict[str, str] = {}
    for entry in summaries:
        if isinstance(entry, dict):
            full_name = entry.get("full_name")
            summary = entry.get("summary")
            if full_name and summary:
                result[full_name] = str(summary).strip()
    return result


def apply_chinese_summaries(repos: List[dict], prev_repos: Dict[int, dict]) -> None:
    api_key, base_url, model = llm_config()

    to_translate: List[dict] = []
    for repo in repos:
        description = (repo.get("description") or "").strip()
        repo_id = repo.get("github_id")
        previous = prev_repos.get(repo_id, {})
        prev_zh = previous.get("description_zh")

        if description and has_cjk(description):
            repo["description_zh"] = description
        elif description and prev_zh and previous.get("description") == description:
            repo["description_zh"] = prev_zh
        elif not description:
            repo["description_zh"] = fallback_summary(repo)
        elif api_key and repo.get("rank", 999) <= 100:
            to_translate.append(repo)
        else:
            repo["description_zh"] = fallback_summary(repo)

    if not to_translate:
        return

    log(f"使用 LLM ({model}) 生成 {len(to_translate)} 条中文简介")
    batch_size = 20
    generated: Dict[str, str] = {}
    for start in range(0, len(to_translate), batch_size):
        batch = to_translate[start : start + batch_size]
        batch_result = call_llm_batch(batch, api_key, base_url, model)
        if batch_result:
            generated.update(batch_result)
        else:
            log("LLM 批量生成失败，使用模板中文简介兜底")

    for repo in to_translate:
        summary = generated.get(repo.get("full_name"))
        repo["description_zh"] = (summary and summary.strip()) or fallback_summary(repo)


def classify_categories(repo: dict) -> List[str]:
    haystack = " ".join(
        [
            repo.get("full_name") or "",
            repo.get("name") or "",
            repo.get("description") or "",
            " ".join(repo.get("topics") or []),
        ]
    ).lower()
    categories = []
    for category, patterns in CATEGORY_RULES:
        if any(matches_term(haystack, pattern) for pattern in patterns):
            categories.append(category)
    if not categories:
        categories.append("AI 应用")
    return categories


def extract_topic_counts(records: List[dict]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for repo in records:
        for topic in repo.get("topics") or []:
            counts[topic] = counts.get(topic, 0) + 1
    return counts


def extract_term_counts(records: List[dict]) -> Tuple[Dict[str, int], Dict[str, List[str]]]:
    counts: Dict[str, int] = {}
    samples: Dict[str, List[str]] = {}
    for repo in records:
        text = " ".join(
            [
                repo.get("full_name") or "",
                repo.get("name") or "",
                repo.get("description") or "",
                " ".join(repo.get("topics") or []),
            ]
        ).lower()
        for term, _label, patterns in TREND_TERMS:
            if any(matches_term(text, pattern) for pattern in patterns):
                counts[term] = counts.get(term, 0) + 1
                samples.setdefault(term, [])
                if len(samples[term]) < 4 and repo.get("full_name"):
                    samples[term].append(repo["full_name"])
    return counts, samples


def compute_trends(all_records: List[dict], today: date, data_dir: Path) -> dict:
    """统计热门方向与术语升温，并与上一次趋势快照对比。"""
    trend_file = data_dir / "trend_history.json"
    history = load_json(trend_file, {})
    if not isinstance(history, dict):
        history = {}
    today_str = today.isoformat()

    topic_counts = extract_topic_counts(all_records)
    term_counts, term_samples = extract_term_counts(all_records)

    previous_dates = sorted(d for d in history if d < today_str)
    has_baseline = bool(previous_dates)
    baseline = history[previous_dates[-1]] if has_baseline else {}
    if not isinstance(baseline, dict):
        baseline = {}
    base_topics = baseline.get("topics", {}) if isinstance(baseline.get("topics"), dict) else {}
    base_terms = baseline.get("terms", {}) if isinstance(baseline.get("terms"), dict) else {}

    hot_topics = []
    for name, count in sorted(topic_counts.items(), key=lambda item: (-item[1], item[0]))[:10]:
        prev = int(base_topics.get(name, 0) or 0)
        hot_topics.append({"name": name, "count": count, "delta": count - prev if has_baseline else 0})
    rising_topics = (
        sorted(
            [item for item in hot_topics if item["delta"] > 0],
            key=lambda item: (-item["delta"], -item["count"]),
        )[:8]
        if has_baseline
        else []
    )

    terms = []
    for term, label, _patterns in TREND_TERMS:
        count = term_counts.get(term, 0)
        if count <= 0:
            continue
        prev = int(base_terms.get(term, 0) or 0)
        delta = count - prev if has_baseline else 0
        terms.append(
            {
                "term": term,
                "label": label,
                "count": count,
                "delta": delta,
                "is_new": bool(has_baseline and prev == 0 and count > 0),
                "samples": term_samples.get(term, []),
            }
        )
    hot_terms = sorted(terms, key=lambda item: (-item["count"], -item["delta"], item["term"]))[:12]
    rising_terms = (
        sorted(
            [item for item in terms if item["delta"] > 0 or item["is_new"]],
            key=lambda item: (-item["delta"], -item["count"]),
        )[:10]
        if has_baseline
        else []
    )

    history[today_str] = {"topics": topic_counts, "terms": term_counts}
    cutoff = (today - timedelta(days=HISTORY_KEEP_DAYS)).isoformat()
    history = {key: value for key, value in history.items() if key >= cutoff}
    temp_file = trend_file.with_suffix(".json.tmp")
    with temp_file.open("w", encoding="utf-8") as handle:
        json.dump(history, handle, ensure_ascii=False, separators=(",", ":"))
    temp_file.replace(trend_file)

    log(
        f"趋势统计完成：{len(hot_terms)} 个术语，"
        f"升温术语 {', '.join(item['label'] for item in rising_terms[:5]) or '无'}"
    )
    return {
        "hot_topics": hot_topics[:8],
        "rising_topics": rising_topics,
        "hot_terms": hot_terms,
        "rising_terms": rising_terms,
    }


def build_template_daily_brief(
    repos: List[dict],
    fast_growing: List[dict],
    growth_mode: str,
    new_repos: int,
    top_topics: List[str],
    dark_horses: Optional[List[dict]] = None,
    trends: Optional[dict] = None,
) -> str:
    parts: List[str] = []
    total_stars = sum(int(repo.get("stars") or 0) for repo in repos)
    if repos:
        top = repos[0]
        top_desc = (top.get("description_zh") or "").strip()
        if len(top_desc) > 48:
            top_desc = top_desc[:48] + "…"
        intro = f"，{top_desc}" if top_desc else ""
        parts.append(
            f"今日共收录 {len(repos)} 个 GitHub 热门 AI 项目，累计 {total_stars:,} Stars。"
            f"热度最高的是 {top['full_name']}{intro}。"
        )
    if fast_growing:
        items = "、".join(
            f"{repo['full_name']}（+{int(repo.get('daily_stars') or 0):,} Stars）"
            if growth_mode == "daily"
            else f"{repo['full_name']}（日均 +{float(repo.get('weekly_avg_stars') or 0):,.0f} Stars）"
            for repo in fast_growing[:3]
        )
        prefix = "今日 Star 增长最快的是" if growth_mode == "daily" else "近 7 日日均增长最快的是"
        parts.append(f"{prefix} {items}。")
    if dark_horses:
        items = "、".join(
            f"{repo['full_name']}（累计 {int(repo.get('stars') or 0):,} Stars，日均 {float(repo.get('stars_per_day') or 0):,.0f} Stars）"
            for repo in dark_horses[:2]
        )
        parts.append(f"值得关注的黑马项目包括 {items}。")
    topic_text = "、".join(top_topics[:3]) or "人工智能"
    parts.append(f"近 30 天新晋项目 {new_repos} 个，热门方向集中在 {topic_text}。")
    if trends:
        term_source = trends.get("rising_terms") or trends.get("hot_terms") or []
        if term_source:
            term_text = "、".join(
                f"{item['label']}（{item['count']} 个项目"
                + (f"，+{item['delta']}" if item.get("delta", 0) > 0 else "")
                + "）"
                for item in term_source[:4]
            )
            parts.append(f"术语热度显示：{term_text}，相关方向正在升温。")
    if growth_mode == "none":
        parts.append("当前为首次采集基线，明日开始统计每日增长。")
    return "".join(parts)


def generate_daily_report(
    repos: List[dict], today: date, trends: Optional[dict] = None
) -> dict:
    """生成 AI 日报：优先调用 DeepSeek，失败或未配置时回退到中文模板。"""
    total_stars = sum(int(repo.get("stars") or 0) for repo in repos)
    total_daily_stars = sum(int(repo.get("daily_stars") or 0) for repo in repos)
    total_weekly_stars = sum(float(repo.get("weekly_avg_stars") or 0) for repo in repos)
    recent_cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    new_repos = 0
    for repo in repos:
        created = parse_github_datetime(repo.get("created_at"))
        if created is not None and created >= recent_cutoff:
            new_repos += 1

    fast_daily = sorted(
        [repo for repo in repos if int(repo.get("daily_stars") or 0) > 0],
        key=lambda repo: (-int(repo.get("daily_stars") or 0), -int(repo.get("stars") or 0)),
    )
    fast_weekly = sorted(
        [repo for repo in repos if float(repo.get("weekly_avg_stars") or 0) > 0],
        key=lambda repo: (
            -float(repo.get("weekly_avg_stars") or 0),
            -int(repo.get("stars") or 0),
        ),
    )
    if fast_daily:
        growth_mode = "daily"
        fast_growing = fast_daily[:5]
    elif fast_weekly:
        growth_mode = "weekly"
        fast_growing = fast_weekly[:5]
    else:
        growth_mode = "none"
        fast_growing = []

    breakout_projects = sorted(
        [repo for repo in repos if float(repo.get("breakout_score") or 0) > 0],
        key=lambda repo: (
            -float(repo.get("breakout_score") or 0),
            -int(repo.get("stars") or 0),
        ),
    )[:5]

    topic_counts: Dict[str, int] = {}
    language_counts: Dict[str, int] = {}
    for repo in repos:
        for topic in repo.get("topics") or []:
            topic_counts[topic] = topic_counts.get(topic, 0) + 1
        language = repo.get("language")
        if language and language != "Unknown":
            language_counts[language] = language_counts.get(language, 0) + 1
    top_topics = [
        topic for topic, _ in sorted(topic_counts.items(), key=lambda item: -item[1])[:5]
    ]
    top_languages = [
        language for language, _ in sorted(language_counts.items(), key=lambda item: -item[1])[:5]
    ]

    fast_growing_payload = [
        {
            "full_name": repo.get("full_name"),
            "url": repo.get("url"),
            "stars": int(repo.get("stars") or 0),
            "daily_stars": int(repo.get("daily_stars") or 0),
            "weekly_avg_stars": round(float(repo.get("weekly_avg_stars") or 0), 2),
            "language": repo.get("language") or "Unknown",
        }
        for repo in fast_growing
    ]

    dark_horses_payload = [
        {
            "full_name": repo.get("full_name"),
            "url": repo.get("url"),
            "stars": int(repo.get("stars") or 0),
            "daily_stars": int(repo.get("daily_stars") or 0),
            "weekly_avg_stars": round(float(repo.get("weekly_avg_stars") or 0), 2),
            "stars_per_day": round(float(repo.get("stars_per_day") or 0), 2),
            "breakout_score": float(repo.get("breakout_score") or 0),
            "language": repo.get("language") or "Unknown",
            "categories": repo.get("categories") or [],
            "description_zh": repo.get("description_zh") or "",
        }
        for repo in breakout_projects
    ]

    fallback = build_template_daily_brief(
        repos,
        fast_growing,
        growth_mode,
        new_repos,
        top_topics,
        dark_horses=breakout_projects,
        trends=trends,
    )
    api_key, base_url, model = llm_config()
    summary = None
    source = "template"

    if api_key and repos:
        hot_repos = [
            {
                "rank": repo.get("rank"),
                "full_name": repo.get("full_name"),
                "stars": int(repo.get("stars") or 0),
                "daily_stars": int(repo.get("daily_stars") or 0),
                "weekly_avg_stars": round(float(repo.get("weekly_avg_stars") or 0), 2),
                "language": repo.get("language") or "Unknown",
                "topics": (repo.get("topics") or [])[:6],
                "description_zh": (repo.get("description_zh") or "")[:100],
            }
            for repo in repos[:10]
        ]
        facts = {
            "date": today.isoformat(),
            "repo_count": len(repos),
            "total_stars": total_stars,
            "total_daily_stars": total_daily_stars,
            "total_weekly_avg_stars": round(total_weekly_stars, 2),
            "new_repos_last_30_days": new_repos,
            "growth_mode": growth_mode,
            "hot_repos": hot_repos,
            "fast_growing": fast_growing_payload,
            "breakout_projects": dark_horses_payload,
            "top_topics": top_topics,
            "top_languages": top_languages,
            "trends": trends or {},
        }
        system_prompt = (
            "你是一位专业的中文科技编辑，为 GitHub AI 项目看板撰写每日简报。要求："
            "1. 只依据提供的数据，不得编造任何数字或项目；"
            "2. 输出一段 160-260 字的中文纯文本，不要 Markdown、标题或列表；"
            "3. 必须点名当日热度最高的项目；"
            "4. 如果 growth_mode 为 daily，必须点名 Star 今日增长最快的 2-3 个项目并写出新增 Star 数；"
            "如果 growth_mode 为 weekly，必须点名近 7 日日均增长最快的 2-3 个项目并写出日均新增；"
            "5. 概括当前热门方向（top_topics）和主要语言；"
            "6. 如果 growth_mode 为 none，说明当前是首次采集基线；"
            "7. 如果存在 breakout_projects（黑马项目），点名 1-2 个并说明其特点或增速；"
            "8. 结合 trends 中的 hot_topics / hot_terms / rising_terms 指出当前 GitHub AI 社区"
            "正在发力的方向（例如 harness、memory、context engineering、mcp 等，仅在数据中出现时提及），"
            "并点名正在升温的术语与对应项目数量，不得编造。"
        )
        user_prompt = "请根据以下数据生成今日 AI 日报：\n" + json.dumps(facts, ensure_ascii=False)
        result = chat_completion(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            api_key=api_key,
            base_url=base_url,
            model=model,
            temperature=0.4,
            timeout=90,
        )
        if result:
            summary = re.sub(r"\s+", " ", result).strip()
            source = "deepseek" if (os.getenv("DEEPSEEK_API_KEY") or "").strip() else "llm"
            log(f"已使用 {model} 生成 AI 日报（{len(summary)} 字）")
        else:
            log("AI 日报生成失败，使用中文模板兜底")

    return {
        "date": today.isoformat(),
        "source": source,
        "model": model if source != "template" else None,
        "summary": summary or fallback,
        "growth_mode": growth_mode,
        "fast_growing": fast_growing_payload,
        "dark_horses": dark_horses_payload,
        "top_repo": {
            "full_name": repos[0].get("full_name"),
            "url": repos[0].get("url"),
        }
        if repos
        else None,
        "top_topics": top_topics,
        "top_languages": top_languages,
    }


def build_repo_record(
    item: dict,
    today: date,
    prev_repos: Dict[int, dict],
    history: Dict[str, Dict[str, int]],
) -> dict:
    repo_id = int(item["id"])
    stars = int(item.get("stargazers_count") or 0)
    forks = int(item.get("forks_count") or 0)
    daily_stars, weekly_avg = compute_growth(repo_id, stars, today, prev_repos, history)
    created_dt = parse_github_datetime(item.get("created_at"))
    pushed_dt = parse_github_datetime(item.get("pushed_at"))
    now = datetime.now(timezone.utc)
    age_days = (
        max(1.0, (now - created_dt).total_seconds() / 86400)
        if created_dt is not None
        else 365.0 * 3
    )
    stars_per_day = stars / age_days
    relative_growth = (daily_stars / max(stars, 1)) * 100.0
    archived = bool(item.get("archived"))
    heat = compute_heat(
        stars=stars,
        forks=forks,
        daily_stars=daily_stars,
        weekly_avg=weekly_avg,
        created_at=created_dt,
        pushed_at=pushed_dt,
        archived=archived,
        stars_per_day=stars_per_day,
        relative_growth=relative_growth,
    )
    breakout_score = compute_breakout_score(
        stars=stars,
        daily_stars=daily_stars,
        weekly_avg=weekly_avg,
        age_days=age_days,
        stars_per_day=stars_per_day,
        relative_growth=relative_growth,
        archived=archived,
    )
    created_iso = created_dt.astimezone(timezone.utc).isoformat() if created_dt else item.get("created_at")
    pushed_iso = pushed_dt.astimezone(timezone.utc).isoformat() if pushed_dt else item.get("pushed_at")
    license_info = item.get("license") or {}
    record = {
        "github_id": repo_id,
        "name": item.get("name"),
        "full_name": item.get("full_name"),
        "owner": (item.get("owner") or {}).get("login"),
        "description": (item.get("description") or "").strip(),
        "url": item.get("html_url"),
        "homepage": item.get("homepage") or "",
        "stars": stars,
        "forks": forks,
        "daily_stars": daily_stars,
        "weekly_avg_stars": round(weekly_avg, 2),
        "heat": heat,
        "trending_score": heat,
        "language": item.get("language") or "Unknown",
        "topics": item.get("topics") or [],
        "license": (license_info.get("spdx_id") if isinstance(license_info, dict) else "") or "",
        "created_at": created_iso,
        "pushed_at": pushed_iso,
        "archived": archived,
        "stars_per_day": round(stars_per_day, 2),
        "breakout_score": breakout_score,
    }
    record["categories"] = classify_categories(record)
    return record


def prune_history(history: Dict[str, Dict[str, int]], today: date, active_ids: set) -> Dict[str, Dict[str, int]]:
    cutoff = (today - timedelta(days=HISTORY_KEEP_DAYS)).isoformat()
    stale_cutoff = (today - timedelta(days=HISTORY_KEEP_DAYS * 2)).isoformat()
    pruned: Dict[str, Dict[str, int]] = {}
    for repo_id, snapshots in history.items():
        kept = {d: int(v) for d, v in snapshots.items() if d >= cutoff}
        if not kept:
            continue
        latest_date = max(kept.keys())
        if repo_id not in active_ids and latest_date < stale_cutoff:
            continue
        pruned[repo_id] = kept
    return pruned


def update_data(data_dir: Path, collect: bool = True) -> dict:
    data_dir.mkdir(parents=True, exist_ok=True)
    data_file = data_dir / "repos.json"
    history_file = data_dir / "history.json"

    prev_payload = load_json(data_file, {})
    prev_repos: Dict[int, dict] = {}
    for repo in prev_payload.get("repos", []) if isinstance(prev_payload, dict) else []:
        if isinstance(repo, dict) and repo.get("github_id") is not None:
            prev_repos[int(repo["github_id"])] = repo
    history = load_json(history_file, {})
    if not isinstance(history, dict):
        history = {}

    if collect:
        raw_repositories = collect_repositories()
    else:
        raw_repositories = {}
        for repo in prev_repos.values():
            if repo.get("github_id") is None:
                continue
            repo_id = int(repo["github_id"])
            raw_repositories[repo_id] = {
                "id": repo_id,
                "name": repo.get("name"),
                "full_name": repo.get("full_name"),
                "description": repo.get("description"),
                "html_url": repo.get("url"),
                "homepage": repo.get("homepage"),
                "stargazers_count": repo.get("stars", 0),
                "forks_count": repo.get("forks", 0),
                "created_at": repo.get("created_at"),
                "pushed_at": repo.get("pushed_at"),
                "topics": repo.get("topics") or [],
                "language": repo.get("language"),
                "license": {"spdx_id": repo.get("license") or ""},
                "archived": bool(repo.get("archived")),
                "owner": {"login": repo.get("owner")},
            }
        log(f"跳过采集，使用已有 {len(raw_repositories)} 个仓库")

    if not raw_repositories:
        if prev_payload.get("repos"):
            log("本次未采集到任何数据，保留上一次的数据文件")
            return prev_payload
        raise RuntimeError("未采集到任何 GitHub 项目数据")

    today = datetime.now(timezone.utc).date()
    today_str = today.isoformat()

    all_records = [
        build_repo_record(item, today, prev_repos, history)
        for item in raw_repositories.values()
    ]
    all_records.sort(key=lambda repo: (-repo["heat"], -repo["stars"], repo["full_name"] or ""))

    # 为所有采集到的项目记录星标快照，避免项目暂时掉出榜单后丢失历史
    for repo in all_records:
        repo_id = str(repo["github_id"])
        snapshots = history.setdefault(repo_id, {})
        snapshots[today_str] = repo["stars"]
    active_ids = {str(repo["github_id"]) for repo in all_records}
    history = prune_history(history, today, active_ids)

    # 热度榜保留大部分位置，同时为黑马项目预留名额，避免有闪光点的新项目被完全遮蔽
    breakout_ranked = sorted(
        all_records,
        key=lambda repo: (
            -float(repo.get("breakout_score") or 0),
            -repo["heat"],
            -repo["stars"],
        ),
    )
    selected: List[dict] = []
    selected_ids = set()
    heat_quota = max(0, MAX_REPOS - BREAKOUT_SLOTS)
    for repo in all_records[:heat_quota]:
        if repo["github_id"] in selected_ids:
            continue
        selected.append(repo)
        selected_ids.add(repo["github_id"])
    for repo in breakout_ranked:
        if len(selected) >= MAX_REPOS:
            break
        if repo["github_id"] in selected_ids:
            continue
        selected.append(repo)
        selected_ids.add(repo["github_id"])
    for repo in all_records:
        if len(selected) >= MAX_REPOS:
            break
        if repo["github_id"] not in selected_ids:
            selected.append(repo)
            selected_ids.add(repo["github_id"])

    selected.sort(key=lambda repo: (-repo["heat"], -repo["stars"], repo["full_name"] or ""))
    records = selected[:MAX_REPOS]
    breakout_top_ids = {repo["github_id"] for repo in breakout_ranked[:20]}
    for index, repo in enumerate(records, start=1):
        repo["rank"] = index
        repo["is_breakout"] = repo["github_id"] in breakout_top_ids and repo["breakout_score"] > 0

    apply_chinese_summaries(records, prev_repos)
    trends = compute_trends(all_records, today, data_dir)
    daily_report = generate_daily_report(records, today, trends=trends)

    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    payload = {
        "updated_at": generated_at,
        "repo_count": len(records),
        "daily_report": daily_report,
        "trends": trends,
        "repos": records,
    }

    temp_file = data_file.with_suffix(".json.tmp")
    with temp_file.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    temp_file.replace(data_file)

    temp_history = history_file.with_suffix(".json.tmp")
    with temp_history.open("w", encoding="utf-8") as handle:
        json.dump(history, handle, ensure_ascii=False, separators=(",", ":"))
    temp_history.replace(history_file)

    log(f"已写入 {data_file}（{len(records)} 个项目），中文简介缺失数: "
        f"{sum(1 for r in records if not r.get('description_zh'))}")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="采集 GitHub 热点 AI 项目数据")
    parser.add_argument(
        "--data-dir",
        default="data",
        help="数据输出目录（默认 data，可指定为 frontend/public/data 便于本地开发）",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="不请求 GitHub API，仅基于已有数据重算（用于调试）",
    )
    args = parser.parse_args()
    try:
        update_data(Path(args.data_dir), collect=not args.offline)
        return 0
    except Exception as error:  # noqa: BLE001
        log(f"更新失败: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
