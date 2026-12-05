"""Offline tests exercise the installed ADK Runner and nested AgentTool."""
import asyncio
import json
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from app.agents import investigate


class ScriptedModel(BaseLlm):
    async def generate_content_async(self, llm_request, stream=False):
        tools = llm_request.tools_dict
        responses = [p.function_response.name for c in llm_request.contents for p in c.parts or [] if p.function_response]
        name, args = None, {}
        if "tech" in tools:
            if "tech" not in responses:
                name, args = "tech", {"request": "Read official evidence"}
            elif "analyst" not in responses:
                name, args = "analyst", {"request": "Assess official evidence"}
        elif "search_sources" in tools and "search_sources" not in responses:
            name = "search_sources"
        elif "curator" in tools and "curator" not in responses:
            name, args = "curator", {"request": "Search and assess storage"}
        elif "search_brain" in tools:
            if "search_brain" not in responses:
                name, args = "search_brain", {"query": "SDK"}
            elif "save_candidate" in tools and "save_candidate" not in responses:
                name, args = "save_candidate", {"reason": "Official new change relevant to goal"}
        result = {"facts": ["Official change"], "analysis": "Observed change", "relevance": "SDK project", "recommendation": "Verify compatibility", "trade_offs": [], "uncertainties": ["Compatibility unverified"], "assessment": {"outcome": "candidate", "reason": "New evidence", "memory_ids": []}}
        result["fact_refs"] = [["official-tech"]]
        part = types.Part(function_call=types.FunctionCall(name=name, args=args)) if name else types.Part(text=json.dumps(result))
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def test_real_runner_nested_delegation_without_credentials():
    events = []
    evidence, result = asyncio.run(investigate("SDK change", lambda q: [], lambda *event: events.append(event), model=ScriptedModel(model="offline"), lookup=lambda: {"title": "Official", "url": "https://github.com/vercel/ai", "version_key": "test", "summary": "Official change"}))
    assert evidence["version_key"] == "test"
    assert result["candidate"]["reason"]
    started = [e[3] for e in events if e[1] == "started"]
    assert all(tool in started for tool in ["tech", "analyst", "curator", "search_sources", "search_brain", "save_candidate"])
    tool_starts = [e for e in events if e[1] == "started"]
    curator_call = next(e for e in tool_starts if e[3] == "curator")
    search_call = next(e for e in tool_starts if e[3] == "search_brain")
    assert search_call[5] == curator_call[4]


def test_budget_exhaustion_preserves_verified_evidence_without_candidate():
    _, result = asyncio.run(investigate("SDK change", lambda q: [], lambda *e: None, model=ScriptedModel(model="offline"), max_calls=2, lookup=lambda: {"summary": "Observed change", "version_key": "test"}))
    assert result["partial_errors"]
    assert result["candidate"] == {}
    assert result["assessment"]["outcome"] == "held"


class InvalidReferenceModel(ScriptedModel):
    async def generate_content_async(self, llm_request, stream=False):
        async for response in super().generate_content_async(llm_request, stream):
            for part in response.content.parts:
                if part.text:
                    result = json.loads(part.text)
                    result["fact_refs"] = [["invented-evidence"]]
                    part.text = json.dumps(result)
            yield response


def test_unknown_fact_reference_is_held_and_not_saved():
    _, result = asyncio.run(investigate("SDK change", lambda q: [], lambda *e: None, model=InvalidReferenceModel(model="offline"), lookup=lambda: {"summary": "Observed change"}))
    assert result["candidate"] == {}
    assert result["assessment"]["outcome"] == "held"


class RoutingModel(BaseLlm):
    async def generate_content_async(self, llm_request, stream=False):
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text='{"intent":"recall"}')]))


def test_orchestrator_routes_with_installed_adk():
    from app.agents import choose_intent
    events = []
    intent = asyncio.run(choose_intent("Find my saved SDK decision", lambda *e: events.append(e), model=RoutingModel(model="offline")))
    assert intent == "recall"
    assert [e[1] for e in events] == ["started", "returned"]


class DomainWebSearchModel(BaseLlm):
    async def generate_content_async(self, llm_request, stream=False):
        tools = llm_request.tools_dict
        responses = [p.function_response.name for c in llm_request.contents for p in c.parts or [] if p.function_response]
        if "tech" in tools:
            if "tech" not in responses:
                yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="tech", args={"request": "Search tech API and web"}))]))
                return
            if "analyst" not in responses:
                yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="analyst", args={"request": "Assess tech evidence"}))]))
                return
            result = {
                "facts": ["Official SDK change", "Latest AI web trend"],
                "fact_refs": [["official-tech"], ["official-tech"]],
                "analysis": "Observed official and web trend",
                "relevance": "Goal aligned",
                "recommendation": "Monitor updates",
                "trade_offs": [],
                "uncertainties": ["Web source verification"],
                "assessment": {"outcome": "candidate", "reason": "New tech and web finding", "memory_ids": []},
            }
            yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=json.dumps(result))]))
            return
        if "search_sources" in tools:
            if "search_sources" not in responses:
                yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="search_sources", args={"scope": "changes", "target": "vercel-ai"}))]))
                return
            if "search_web" in tools and "search_web" not in responses:
                yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="search_web", args={"query": "Vercel AI SDK", "domain": "tech"}))]))
                return
            yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text="Tech API and web search complete")]))
            return
        if "curator" in tools and "curator" not in responses:
            yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="curator", args={"request": "Check memory"}))]))
            return
        if "search_brain" in tools:
            if "search_brain" not in responses:
                yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="search_brain", args={"query": "AI"}))]))
                return
            if "save_candidate" in tools and "save_candidate" not in responses:
                yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="save_candidate", args={"reason": "New tech and web trend"}))]))
                return
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=json.dumps({"outcome": "candidate", "reason": "New tech and web trend", "memory_ids": []}))]))


def test_domain_agent_supports_api_and_web_search():
    events = []
    evidence, result = asyncio.run(
        investigate(
            "Latest AI SDK news",
            lambda q: [],
            lambda *e: events.append(e),
            model=DomainWebSearchModel(model="offline"),
            lookup=lambda scope="changes", target="vercel-ai": {"title": "Official", "url": "https://github.com/vercel/ai", "version_key": "test", "summary": "Official change"},
            web_lookup=lambda q, d: {"title": f"Web ({d}): AI News", "url": "https://example.org/ai-news", "version_key": "web:1", "topic_key": f"web/{d}/1", "summary": "Latest AI web trend"},
            enable_web_search=True,
        )
    )
    assert evidence["url"] == "https://github.com/vercel/ai"
    assert any(d["source_prefix"] == "web-search" and d["url"] == "https://example.org/ai-news" for d in result["domain_evidences"])
    assert result["candidate"]["reason"] == "New tech and web trend"
    assert any(e[0] == "tech" and e[3] == "search_web" for e in events if e[1] == "started")
    assert not any(e[3] == "web_search" for e in events)


def test_web_search_disabled_excludes_search_web_tool():
    events = []
    _, result = asyncio.run(
        investigate(
            "SDK change",
            lambda q: [],
            lambda *e: events.append(e),
            model=ScriptedModel(model="offline"),
            lookup=lambda: {"title": "Official", "url": "https://github.com/vercel/ai", "version_key": "test", "summary": "Official change"},
            enable_web_search=False,
        )
    )
    assert result["candidate"]["reason"]
    assert not any(e[3] == "search_web" for e in events)
