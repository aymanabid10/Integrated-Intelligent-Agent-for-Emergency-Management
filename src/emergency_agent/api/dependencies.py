from __future__ import annotations

from typing import Annotated, cast

from fastapi import Depends, Request

from emergency_agent.agent import EmergencyAgent


def get_agent(request: Request) -> EmergencyAgent:
    return cast(EmergencyAgent, request.app.state.agent)


AgentDep = Annotated[EmergencyAgent, Depends(get_agent)]
