"""Minimal Groq tool-calling transport and deterministic mock. No agent SDK."""
import json

import httpx

GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
# Listed on Groq's public free-plan table at implementation time; never auto-switch.
FREE_MODELS = {"qwen/qwen3.8-27b", "openai/gpt-oss-20b", "openai/gpt-oss-120b"}
MAX_LLM_CALLS = 4
MAX_COMPLETION_TOKENS = 900


class ReviewLLMError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class GroqReviewClient:
    def __init__(self, api_key, model, enabled=False, transport=None):
        self.api_key, self.model, self.enabled = api_key, model, enabled
        self.transport = transport
        self.calls = 0
        self.usage = []

    def complete(self, messages, tools):
        if not self.enabled:
            raise ReviewLLMError("live_disabled")
        if not self.api_key:
            raise ReviewLLMError("missing_key")
        if self.model not in FREE_MODELS:
            raise ReviewLLMError("unsupported_free_model")
        if self.calls >= MAX_LLM_CALLS:
            raise ReviewLLMError("request_budget_exhausted")
        payload = {"model": self.model, "messages": messages, "tools": tools,
                   "tool_choice": "auto", "temperature": 0,
                   "max_completion_tokens": MAX_COMPLETION_TOKENS}
        if len(json.dumps(payload).encode("utf-8")) > 18000:
            raise ReviewLLMError("context_budget_exceeded")
        self.calls += 1
        try:
            with httpx.Client(timeout=httpx.Timeout(10, connect=3), follow_redirects=False,
                              trust_env=False, transport=self.transport) as client:
                response = client.post(GROQ_ENDPOINT, json=payload,
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"})
            if response.status_code != 200:
                raise ReviewLLMError("rate_limited" if response.status_code == 429 else "provider_error")
            if len(response.content) > 100000:
                raise ReviewLLMError("provider_response_too_large")
            body = response.json()
            message = body["choices"][0]["message"]
            usage = body.get("usage") or {}
            if not isinstance(usage, dict):
                usage = {}
            self.usage.append({key: usage[key] for key in ("prompt_tokens", "completion_tokens", "total_tokens")
                               if type(usage.get(key)) is int and usage[key] >= 0})
            return message
        except ReviewLLMError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
            # Do not return provider bodies, keys or exception text to the UI/logs.
            raise ReviewLLMError("provider_unavailable") from error


class MockReviewClient:
    """Exercises the same tool-call loop; only LLM decisions are simulated."""
    def __init__(self):
        self.calls = 0
        self.usage = []

    def complete(self, messages, tools):
        self.calls += 1
        names = [message.get("name") for message in messages if message["role"] == "tool"]
        missing = [name for name in ("run_prediction", "get_top_five_files", "get_shap_explanations") if name not in names]
        if missing:
            selected = missing[:1] if missing[0] == "run_prediction" else missing
            return {"role": "assistant", "content": None, "tool_calls": [
                {"id": f"mock_{name}", "type": "function", "function": {"name": name, "arguments": "{}"}}
                for name in selected]}
        evidence = {m["name"]: json.loads(m["content"]) for m in messages if m["role"] == "tool"}
        reviews = []
        for row in evidence["get_top_five_files"]:
            shap = evidence["get_shap_explanations"][row["file_id"]]
            features = [factor["feature"] for factor in shap.get("factors", [])[:2]]
            reviews.append({"file_id": row["file_id"], "focus_features": features,
                            "review_actions": ["inspect_logic", "check_recent_changes"],
                            "testing_actions": ["boundary_tests", "regression_tests"]})
        return {"role": "assistant", "content": json.dumps({"file_reviews": reviews})}
