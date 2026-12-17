# -*- coding: utf-8 -*-
"""ReAct Web 服务入口（FastAPI）

功能：
1. `POST /api/react`：接收用户问题，以 SSE（text/event-stream）流式返回
   ReAct 的「思考 / 行动 / 观察 / 最终答案」事件。
2. 挂载 `frontend/` 静态目录，同一服务即可访问前端页面（同源，规避跨域）。
3. 开启 CORS，便于前端独立调试。

启动：
    cd Project/backend
    python main.py
    或   uvicorn main:app --reload --port 8000
然后浏览器访问 http://127.0.0.1:8000/
"""
import json
import asyncio
import logging
from pathlib import Path
from typing import AsyncIterator, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from react_agent import react_stream, MODEL_NAME, TOOLS

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("web")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"

app = FastAPI(title="ReAct 智能体", description="ReAct 推理过程流式展示服务", version="1.0.0")

# 允许跨域（前端与后端同源时非必需，便于单独调试前端）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ReactRequest(BaseModel):
    question: str = Field(..., min_length=1, description="用户问题")
    max_step: int = Field(5, ge=1, le=10, description="最大推理轮数")


def _sse(data: dict) -> str:
    """将事件字典格式化为一条 SSE 帧。"""
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _event_stream(question: str, max_step: int) -> AsyncIterator[str]:
    """异步生成 SSE 帧，逐步推进同步的 ReAct 生成器。

    同步生成器中包含 openai / requests 阻塞调用，使用 asyncio.to_thread
    将其调度到线程池，避免阻塞事件循环，保证并发可用。
    """
    gen = react_stream(question, max_step)
    try:
        while True:
            # 用哨兵避免 StopIteration 在协程上下文中被转为 RuntimeError
            event = await asyncio.to_thread(lambda: next(gen, None))
            if event is None:
                break
            yield _sse(event)
    except asyncio.CancelledError:
        # 客户端断开连接时静默退出
        logger.info("客户端断开连接，停止推送")
        raise
    except Exception as e:  # 兜底：任何异常都以 error 事件回传
        logger.exception("流式推理发生异常")
        yield _sse({"type": "error", "message": f"服务端异常：{e}"})

    # 正常/异常结束都发送结束标记，前端据此关闭加载态
    yield "event: done\ndata: {}\n\n"


@app.get("/api/health")
def health():
    """健康检查，返回模型与可用工具信息。"""
    return {"status": "ok", "model": MODEL_NAME, "tools": list(TOOLS.keys())}


@app.post("/api/react")
async def react(req: ReactRequest):
    """以 SSE 流式方式执行一次 ReAct。"""
    logger.info("收到问题: %s | max_step=%s", req.question, req.max_step)
    return StreamingResponse(
        _event_stream(req.question, req.max_step),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# 静态托管前端页面（放在 API 路由之后注册，避免覆盖 /api 路由）
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
else:
    logger.warning("未找到前端目录: %s", FRONTEND_DIR)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8880)
