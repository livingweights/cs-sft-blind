"""Apply the Token Factory chat template setting before running the pinned harness."""

from functools import wraps
import runpy
import sys

from harness.llm.openai_client import OpenAIClient


TOKEN_FACTORY_BASE_URL = "https://models.jarvislabs.net/v1"


def install_reasoning_effort(effort):
    original_init = OpenAIClient.__init__

    @wraps(original_init)
    def init(client, *args, **kwargs):
        original_init(client, *args, **kwargs)
        if str(client._client.base_url).rstrip("/") != TOKEN_FACTORY_BASE_URL:
            return

        completions = client._client.chat.completions
        original_create = completions.create

        @wraps(original_create)
        async def create(*args, **kwargs):
            extra_body = dict(kwargs.get("extra_body") or {})
            template = dict(extra_body.get("chat_template_kwargs") or {})
            template["reasoning_effort"] = client._reasoning_effort or effort
            extra_body["chat_template_kwargs"] = template
            kwargs["extra_body"] = extra_body
            return await original_create(*args, **kwargs)

        completions.create = create

    OpenAIClient.__init__ = init


if __name__ == "__main__":
    effort = sys.argv.pop(1)
    install_reasoning_effort(effort)
    runpy.run_module("harness.bench_runner", run_name="__main__")
