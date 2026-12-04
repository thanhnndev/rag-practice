"""Tools listing API — exposes agent tool capabilities for client discovery."""
import logging

from fastapi import APIRouter, HTTPException

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/tools", tags=["tools"])


@router.get("")
def list_tools():
    """Return all available agent tools with name, description, and parameters."""
    try:
        from src.agent.tools import get_tool_schemas, TOOLS
    except Exception as exc:
        logger.error("Failed to import tools: %s", exc)
        return {"tools": []}

    # Build simplified listing from TOOLS registry
    tools_list = []
    for name, tool in TOOLS.items():
        tools_list.append({
            "name": name,
            "description": tool["description"],
            "parameters": tool["parameters"],
        })
    return {"tools": tools_list}


@router.get("/{name}/schema")
def get_tool_schema(name: str):
    """Return an individual tool schema in OpenAI function-calling format."""
    try:
        from src.agent.tools import get_tool_schemas, TOOLS
    except Exception as exc:
        logger.error("Failed to import tools: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="Tools unavailable: dependencies not configured",
        )

    if name not in TOOLS:
        raise HTTPException(status_code=404, detail=f"Tool '{name}' not found")

    schemas = get_tool_schemas()
    for schema in schemas:
        if schema["function"]["name"] == name:
            return schema

    raise HTTPException(status_code=404, detail=f"Tool '{name}' not found")
