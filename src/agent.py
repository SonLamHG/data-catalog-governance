"""
Agent loop supporting both Anthropic Claude and OpenAI APIs.
Receives user input, calls tools as needed, and returns results.
"""

import logging
from .config import ANTHROPIC_API_KEY, OPENAI_API_KEY, DEFAULT_MODEL, LOG_LEVEL, BASE_URL
from .tools import get_tool_schemas, execute_tool

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an intelligent AI assistant.
You can use the provided tools to complete tasks.
Think step by step and use tools when necessary."""


def _is_openai_model(model: str) -> bool:
    return model.startswith(("gpt-", "o1", "o3", "o4"))


def create_agent():
    """Create an agent client based on DEFAULT_MODEL."""
    if _is_openai_model(DEFAULT_MODEL):
        if not OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY is not configured. Check your .env file")
        from openai import OpenAI
        return OpenAI(api_key=OPENAI_API_KEY, base_url=BASE_URL)
    else:
        if not ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY is not configured. Check your .env file")
        from anthropic import Anthropic
        return Anthropic(api_key=ANTHROPIC_API_KEY, base_url=BASE_URL)


def _run_anthropic(client, user_input: str, max_turns: int) -> str:
    messages = [{"role": "user", "content": user_input}]
    tools = get_tool_schemas(provider="anthropic")

    for turn in range(max_turns):
        logger.info(f"Turn {turn + 1}/{max_turns}")
        response = client.messages.create(
            model=DEFAULT_MODEL, max_tokens=4096,
            system=SYSTEM_PROMPT, tools=tools, messages=messages,
        )

        if response.stop_reason == "end_turn":
            return "".join(b.text for b in response.content if hasattr(b, "text"))

        tool_results = []
        has_tool_use = False
        for block in response.content:
            if block.type == "tool_use":
                has_tool_use = True
                logger.info(f"Calling tool: {block.name}({block.input})")
                result = execute_tool(block.name, block.input)
                logger.info(f"Result: {result[:200]}")
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })

        if not has_tool_use:
            return "".join(b.text for b in response.content if hasattr(b, "text"))

        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": tool_results})

    return "Agent reached the maximum number of processing turns."


def _run_openai(client, user_input: str, max_turns: int) -> str:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_input},
    ]
    tools = get_tool_schemas(provider="openai")

    for turn in range(max_turns):
        logger.info(f"Turn {turn + 1}/{max_turns}")
        response = client.chat.completions.create(
            model=DEFAULT_MODEL, max_tokens=4096,
            tools=tools, messages=messages,
        )

        choice = response.choices[0]

        if choice.finish_reason != "tool_calls":
            return choice.message.content or ""

        messages.append(choice.message)

        for tc in choice.message.tool_calls:
            import json
            args = json.loads(tc.function.arguments)
            logger.info(f"Calling tool: {tc.function.name}({args})")
            result = execute_tool(tc.function.name, args)
            logger.info(f"Result: {result[:200]}")
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

    return "Agent reached the maximum number of processing turns."


def run_agent_loop(client, user_input: str, max_turns: int = 10) -> str:
    if _is_openai_model(DEFAULT_MODEL):
        return _run_openai(client, user_input, max_turns)
    return _run_anthropic(client, user_input, max_turns)


def main():
    """Interactive loop - enter a prompt and receive results."""
    client = create_agent()
    print(f"Agentic App [{DEFAULT_MODEL}] (type 'quit' to exit)")
    print("-" * 50)

    while True:
        user_input = input("\nYou: ").strip()
        if not user_input or user_input.lower() in ("quit", "exit", "q"):
            print("Bye!")
            break

        try:
            response = run_agent_loop(client, user_input)
            print(f"\nAgent: {response}")
        except Exception as e:
            logger.error(f"Error: {e}")
            print(f"\nError: {e}")


if __name__ == "__main__":
    main()
