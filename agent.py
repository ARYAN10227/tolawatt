"""A field surveyor's agent: one answer in everyday words in, one ISCO-08 occupation code out.

Qwen3-4B runs on the laptop itself. Every model call and tool call is a Sentry span
that carries its tokens, its seconds and the battery energy it used.
"""
import json
import re
from dataclasses import dataclass

import mlx.core as mx
import sentry_sdk
import sentry_sdk.traces
from mlx_lm import load, stream_generate
from mlx_lm.models.cache import can_trim_prompt_cache, make_prompt_cache, trim_prompt_cache
from mlx_lm.sample_utils import make_sampler

from codes import CodeBook, british, full, short
from meter import Meter

MODEL = "mlx-community/Qwen3-4B-4bit"
AGENT = "Occupation Coder"
MAX_CALLS, MAX_TOKENS = 8, 1500
LIMIT_MWH = 40.0  # with guard: past this, leave the person for the office

SYSTEM = """You code occupations for a household survey. The villager describes their work in everyday words.
Find the one 4-digit ISCO-08 unit group that fits, then call save_answer with it.
Search with job words (what the person does or is called). Check that the group fits before you save.
Only save a code that a tool has shown you."""


def tool(name, description, arg, about):
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": {arg: {"type": "string", "description": about}}, "required": [arg]}}}


TOOLS = [tool("search_codes", "Search the ISCO-08 code book. Returns the five closest unit groups.", "query", "job words"),
         tool("read_code", "Read the full entry of one unit group.", "code", "4-digit code"),
         tool("save_answer", "Save the final code for this person. Ends the task.", "code", "4-digit code")]

# The same tools, but search asks for the name of the job. Without this the model, when it does
# not reason first, searches for the villager's own words ("wedding, gold, interest").
NAMED = [tool("search_codes", "Search the ISCO-08 code book. Returns the five closest unit groups.", "query",
              "What this job is called in English: two or three occupation names, such as 'fishmonger, fish seller'. "
              "Never the person's own words."), *TOOLS[1:]]


@dataclass(frozen=True)
class Setup:
    name: str
    short_results: bool = False   # search returns one line per group, not the whole entry
    think: str = "always"         # Qwen3 writes its reasoning: "always", "first" call only, or "never"
    keep_cache: bool = False      # keep what the model has already read between calls
    named: bool = False           # the search tool asks for the name of the job
    guard: bool = False           # both spellings, useful refusals, and a battery limit per person

    def thinks(self, step):
        return self.think == "always" or (self.think == "first" and step == 0)

    @property
    def tools(self):
        return NAMED if self.named else TOOLS


SETUPS = {s.name: s for s in (
    Setup("v1"),
    Setup("short", short_results=True),
    Setup("nothink", think="never"),
    Setup("cache", keep_cache=True),
    Setup("all", short_results=True, think="never", keep_cache=True),
    # added after reading the traces of the first dev run
    Setup("once", short_results=True, think="first", keep_cache=True, guard=True),
    Setup("name", short_results=True, think="never", keep_cache=True, named=True, guard=True))}


def parse_call(text):
    """The first tool call in the reply as (name, arguments), or None."""
    found = re.search(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", text, re.S)
    if not found:
        return None
    try:
        call = json.loads(found.group(1))
        args = call.get("arguments", {})
        return str(call["name"]), args if isinstance(args, dict) else {}
    except (ValueError, KeyError):
        return None


def shared_prefix(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


class Brain:
    """The local model, plus the cache of what it has already read."""

    def __init__(self):
        self.model, self.tok = load(MODEL)
        self.meter = Meter()
        self.forget()

    def forget(self):
        self.cache, self.seen = make_prompt_cache(self.model), []

    def reply(self, messages, setup, seed, step=0):
        think = setup.thinks(step)
        ids = self.tok.apply_chat_template(messages, tools=setup.tools, add_generation_prompt=True,
                                           enable_thinking=think)
        kept = 0
        if setup.keep_cache and can_trim_prompt_cache(self.cache):
            kept = min(shared_prefix(self.seen, ids), len(ids) - 1)
            trim_prompt_cache(self.cache, len(self.seen) - kept)
        else:
            self.forget()
        mx.random.seed(seed)
        sampler = make_sampler(temp=0.6, top_p=0.95) if think else make_sampler(temp=0.7, top_p=0.8)
        start, first, out, text = self.meter.read(), None, [], ""
        for part in stream_generate(self.model, self.tok, ids[kept:], max_tokens=MAX_TOKENS,
                                    sampler=sampler, prompt_cache=self.cache):
            first = first or self.meter.read()
            out.append(part.token)
            text += part.text
        end = self.meter.read()
        # the cache holds every token that was fed back in; the last one may not have been
        self.seen = (ids + out)[: self.cache[0].offset]
        return Reply(text, len(ids), kept, len(out), part.finish_reason, first - start, end - first)


@dataclass
class Reply:
    text: str
    tokens_in: int
    tokens_kept: int
    tokens_out: int
    finish: str
    reading: object
    writing: object

    @property
    def mwh(self):
        return self.reading.mwh + self.writing.mwh


class Tools:
    def __init__(self, book, setup):
        self.book, self.setup, self.shown, self.saved, self.tried = book, setup, set(), None, set()

    def choices(self):
        seen = "; ".join(f"{c} {self.book.by_code[c]['title']}" for c in sorted(self.shown))
        return f"Save one of these if it fits: {seen}. If none fits, search for another name of this job."

    def run(self, name, args):
        """Returns (text for the model, error or None)."""
        if self.setup.guard:
            this = (name, json.dumps(args, sort_keys=True))
            if this in self.tried:
                return "You already did exactly this. " + self.choices(), "Repeated"
            self.tried.add(this)
        if name == "search_codes":
            query = str(args.get("query", ""))
            hits = self.book.search(british(query) if self.setup.guard else query)
            self.shown.update(h["code"] for h in hits)
            show = short if self.setup.short_results else full
            return ("\n\n".join(show(h) for h in hits), None) if hits else ("No match. Try other job words.", "NoMatch")
        code = str(args.get("code", "")).strip()
        if name == "read_code":
            if code not in self.book.by_code:
                return f"There is no unit group {code!r}.", "UnknownCode"
            self.shown.add(code)
            return full(self.book.by_code[code]), None
        if name == "save_answer":
            if code not in self.shown:
                if self.setup.guard:
                    return f"{code!r} is not a code from the book. " + self.choices(), "UnseenCode"
                return f"{code!r} was never shown by a tool. Search first.", "UnseenCode"
            self.saved = code
            return "saved", None
        return f"There is no tool {name!r}.", "UnknownTool"


def message(role, text):
    return json.dumps([{"role": role, "parts": [{"type": "text", "content": text}]}])


def code_person(brain, book, person, setup, seed=7, run_id="local"):
    """Work out one person's code. Returns a flat record of what happened and what it cost."""
    tools, calls, tool_errors = Tools(book, setup), [], 0
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": person["answer"]}]
    common = {"gen_ai.agent.name": AGENT, "setup": setup.name, "person": person["id"], "run_id": run_id}
    with sentry_sdk.new_scope() as scope:
        sentry_sdk.traces.new_trace()  # parent_span=None starts a new root but keeps the old trace id
        scope.set_attribute("gen_ai.conversation.id", f"{run_id}-{setup.name}-{person['id']}")
        with sentry_sdk.start_span(name=f"invoke_agent {AGENT}", parent_span=None, attributes={
                **common, "sentry.op": "gen_ai.invoke_agent", "gen_ai.operation.name": "invoke_agent",
                "gen_ai.request.model": MODEL, "gen_ai.input.messages": message("user", person["answer"])}) as root:
            begin = brain.meter.read()
            stopped = None
            for step in range(MAX_CALLS):
                if setup.guard and (brain.meter.read() - begin).mwh > LIMIT_MWH:
                    stopped = "battery limit"
                    break
                with sentry_sdk.start_span(name=f"chat {MODEL}", attributes={
                        **common, "sentry.op": "gen_ai.chat", "gen_ai.operation.name": "chat",
                        "gen_ai.provider.name": "mlx", "gen_ai.request.model": MODEL, "step": step, "reasoning": setup.thinks(step),
                        "gen_ai.input.messages": message(messages[-1]["role"], messages[-1]["content"]),
                        "gen_ai.system_instructions": SYSTEM}) as span:
                    r = brain.reply(messages, setup, seed + step, step)
                    calls.append(r)
                    span.set_attributes({
                        "gen_ai.response.model": MODEL, "gen_ai.output.messages": message("assistant", r.text),
                        "gen_ai.response.finish_reasons": json.dumps([r.finish]),
                        "gen_ai.usage.input_tokens": r.tokens_in, "gen_ai.usage.output_tokens": r.tokens_out,
                        "gen_ai.usage.total_tokens": r.tokens_in + r.tokens_out,
                        "gen_ai.usage.cache_read.input_tokens": r.tokens_kept,
                        "gen_ai.response.time_to_first_chunk": r.reading.seconds,
                        "energy.mwh": r.mwh, "energy.reading_mwh": r.reading.mwh, "energy.writing_mwh": r.writing.mwh})
                messages.append({"role": "assistant", "content": r.text})
                call = parse_call(r.text)
                if not call:
                    tool_errors += 1
                    messages.append({"role": "user", "content": "Call one tool."})
                    continue
                name, args = call
                with sentry_sdk.start_span(name=f"execute_tool {name}", attributes={
                        **common, "sentry.op": "gen_ai.execute_tool", "gen_ai.operation.name": "execute_tool",
                        "gen_ai.tool.name": name, "gen_ai.tool.call.arguments": json.dumps(args)}) as span:
                    before = brain.meter.read()
                    result, error = tools.run(name, args)
                    used = brain.meter.read() - before
                    span.set_attributes({"gen_ai.tool.call.result": result, "energy.mwh": used.mwh})
                    if error:
                        tool_errors += 1
                        span.status = "error"
                        span.set_attribute("error.type", error)
                messages.append({"role": "tool", "content": result})
                if tools.saved:
                    break
            total = brain.meter.read() - begin
            record = {
                "person": person["id"], "setup": setup.name, "seed": seed, "run_id": run_id,
                "saved": tools.saved, "expected": person["code"], "right": tools.saved == person["code"],
                "calls": len(calls), "tool_errors": tool_errors, "stopped": stopped, "seconds": total.seconds, "mwh": total.mwh,
                "reading_mwh": sum(c.reading.mwh for c in calls), "writing_mwh": sum(c.writing.mwh for c in calls),
                "tokens_in": sum(c.tokens_in for c in calls), "tokens_kept": sum(c.tokens_kept for c in calls),
                "tokens_out": sum(c.tokens_out for c in calls), "trace_id": root.trace_id}
            root.set_attributes({
                "gen_ai.output.messages": message("assistant", tools.saved or "no code saved"),
                "answer.saved": tools.saved or "none", "answer.expected": person["code"], "answer.right": record["right"], "stopped": stopped or "no",
                "energy.mwh": total.mwh, "energy.reading_mwh": record["reading_mwh"],
                "energy.writing_mwh": record["writing_mwh"]})
    return record
