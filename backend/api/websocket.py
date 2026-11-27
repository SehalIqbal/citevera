"""
ResearchFlow Server — WebSocket Handler
Real-time streaming of agent progress during pipeline execution.
Uses AgentProgress Pydantic model for structured event serialization.
"""
from __future__ import annotations
import asyncio
import json
import logging
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from core.state import AgentProgress, AgentStatus
from pipeline.orchestrator import PipelineOrchestrator

logger = logging.getLogger(__name__)
ws_router = APIRouter()


@ws_router.websocket("/ws/research")
async def websocket_research(ws: WebSocket):
    """
    WebSocket endpoint for real-time research pipeline execution.

    Client sends: {"type": "start", "query": "...", "deep_research": false}
    Server streams: AgentProgress events as JSON
    """
    await ws.accept()

    try:
        # Wait for the start message
        raw = await ws.receive_text()
        data = json.loads(raw)

        if data.get("type") != "start" or not data.get("query"):
            await ws.send_json({"type": "error", "message": "Send {type: 'start', query: '...'}"})
            await ws.close()
            return

        query = data["query"]
        deep_research = data.get("deep_research", False)

        # Progress callback that sends AgentProgress updates over WebSocket
        async def on_progress(agent: str, message: str, extra: dict):
            event_type = extra.pop("type", "agent_progress")

            # Build a structured AgentProgress event
            status_map = {
                "agent_start": AgentStatus.RUNNING,
                "agent_complete": AgentStatus.COMPLETED,
                "agent_progress": AgentStatus.RUNNING,
                "error": AgentStatus.FAILED,
                "refinement": AgentStatus.RUNNING,
            }
            progress = AgentProgress(
                agent=agent,
                status=status_map.get(event_type, AgentStatus.RUNNING),
                message=message,
                data=extra,
                timestamp=datetime.utcnow(),
            )

            payload = {
                "type": event_type,
                **progress.model_dump(mode="json"),
            }
            try:
                await ws.send_json(payload)
            except Exception:
                pass  # connection may have closed

        # Run the pipeline with progress streaming
        orchestrator = PipelineOrchestrator()
        result = await orchestrator.run(
            query=query,
            deep_research=deep_research,
            on_progress=on_progress,
        )

        # Send final result
        try:
            await ws.send_json({
                "type": "pipeline_complete",
                "session_id": result.session_id,
                "data": result.model_dump(mode="json"),
            })
        except Exception:
            logger.info("[WebSocket] Could not send final result — client likely disconnected")

    except WebSocketDisconnect:
        logger.info("[WebSocket] Client disconnected")
    except asyncio.CancelledError:
        logger.info("[WebSocket] Pipeline cancelled (client disconnected)")
    except json.JSONDecodeError:
        try:
            await ws.send_json({"type": "error", "message": "Invalid JSON"})
        except Exception:
            pass
    except Exception as e:
        logger.error(f"[WebSocket] Unexpected error: {e}")
        try:
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        try:
            await ws.close()
        except Exception:
            pass
