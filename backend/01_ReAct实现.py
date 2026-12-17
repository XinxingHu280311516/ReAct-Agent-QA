# -*- coding: utf-8 -*-
"""ReAct 命令行入口（CLI）

与 Web 服务 main.py 共用 react_agent.py 里的 react_stream() 核心逻辑，
本文件只负责把每一步事件格式化打印到终端。

运行：
    cd backend
    python 01_ReAct实现.py
    python 01_ReAct实现.py "这个月有几天节假日？"   # 带问题参数
"""
import sys

from react_agent import react_stream, MODEL_NAME, TOOLS


def print_event(event: dict) -> None:
    """把 react_stream 产出的事件按类型格式化打印。"""
    t = event.get("type")

    if t == "step":
        print(f"\n--- 第 {event['step']} 轮 ---")
        print(f"思考：{event['thought']}")
        print(f"行动：{event['action']}")
        print(f"参数/内容：{event['action_output']}")

    elif t == "observation":
        print(f"观察（{event['tool']}）：{event['observation']}")

    elif t == "final":
        print(f"\n[最终答案] {event['answer']}")

    elif t == "error":
        print(f"[提示] {event['message']}")


if __name__ == '__main__':
    question = sys.argv[1] if len(sys.argv) > 1 else "这个月有几天节假日？"
    max_step = 5

    print(f"模型：{MODEL_NAME}")
    print(f"可用工具：{', '.join(TOOLS)}")
    print(f"问题：{question}")
    print("=" * 40)

    for event in react_stream(question, max_step):
        print_event(event)

    print("=" * 40)
    print("本次推理结束")
