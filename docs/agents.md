# Agent Development Guide

## Overview

The `citizen-ai-engine` uses **Google ADK 2.x** (`google-adk`) as its primary multi-agent orchestration runtime. All specialized agents subclass `BaseAgent` and register tools.

## How to Create a New Specialized Agent

1. **Define Agent Responsibility**: Create a new folder under `app/agents/<agent_name>/`.
2. **Create Configuration**: Define `BaseAgentConfig` specifying name, description, model name, and system prompt.
3. **Define Tools**: Implement Python functions with clear type hints and Google-style docstrings.
4. **Implement Agent Subclass**: Inherit from `BaseAgent` and implement `async def execute(task_input, context)`.
5. **Register in `AgentRegistry`**: Add the agent instance to `deps.py`.
6. **Add Unit Test**: Add execution test in `tests/unit/test_agents.py`.
