# -*- coding: utf-8 -*-
"""ReAct 核心模块

把原先命令行脚本中的 ReAct 循环抽取为「可逐步产出事件」的生成器，
使命令行入口（01_ReAct实现.py）与 Web 服务（main.py）共用同一套业务逻辑，
保证单一数据源、避免重复实现。

事件协议（前后端契约）：
- {"type": "step",        "step": int, "thought": str, "action": str, "action_output": Any}
- {"type": "observation", "step": int, "tool": str,  "observation": str}
- {"type": "final",       "answer": str}
- {"type": "error",       "message": str}
"""
import os
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Iterator, Dict, Any

import requests
from openai import OpenAI
from dotenv import load_dotenv

logger = logging.getLogger("react_agent")

# ---------------------------------------------------------------------------
# 配置加载：显式指定 .env 路径，避免依赖进程运行目录
# 目录结构：Project/.env、Project/backend/react_agent.py
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

API_KEY = os.getenv("API_KEY")
BASE_URL = os.getenv("BASE_URL")
# 模型名允许通过环境变量覆盖，默认保持与原有行为一致
MODEL_NAME = os.getenv("MODEL_NAME", "qwen3.8-flash")

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)


############################ 工具函数 ############################
def get_month():
    """无参数，获取当前月份，如 "9月"。"""
    return f"{datetime.today().month}月"


def get_holidays(month):
    """查询指定月份的法定节假日。month: 月份字符串，如 "9月"。"""
    holidays = {
        "1月": ["元旦：1月1日"],
        "2月": ["春节：1月28日-2月3日"],
        "3月": ["没有节假日"],
        "4月": ["清明节：4月4日-6日"],
        "5月": ["劳动节：5月1日-5日", "端午节：5月31日-6月2日"],
        "6月": ["没有节假日"],
        "7月": ["没有节假日"],
        "8月": ["没有节假日"],
        "9月": ["中秋节：9月25日-27日"],
        "10月": ["国庆节：10月1日-7日"],
        "11月": ["没有节假日"],
        "12月": ["元旦：12月31日"],
    }
    res = holidays.get(month, [])
    if res:
        return f"{month}节假日:{res}"
    return "工具调用失败，重新传入参数"


def get_weather(city_name: str = "广州", lang: str = "zh"):
    """查询指定城市的天气。city_name: 城市名，如 "北京"。"""
    url = "https://uapis.cn/api/v1/misc/weather"
    params = {"city": city_name, "lang": lang}
    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        return str(resp.json())
    except Exception as e:
        logger.warning("天气请求异常: %s", e)
        return "参数格式有误"


# 查询热榜
def get_hotboard(platform: str) -> str:
    """
    查询指定平台的实时热榜/热搜。
    参数 platform: 平台标识，例如 "weibo"（微博）、"zhihu"（知乎）、
                   "bilibili"（B站）、"douyin"（抖音）等。
    返回: 格式化的热榜列表字符串，或错误提示。
    """
    url = "https://uapis.cn/api/v1/misc/hotboard"

    params = {
        "type": platform,
        "limit": 20,
    }

    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        if data.get("code") and data["code"] != 200:
            return f"查询失败：{data.get('message', '未知错误')}"

        # 兼容不同返回格式
        items = data.get("list") or data.get("results") or []
        update_time = data.get("update_time", "N/A")

        if not items:
            return f"未查询到平台 {platform} 的热榜数据。"

        result = f"【{platform} 热榜】\n"
        result += f"更新时间：{update_time}（UTC）\n"
        result += f"共 {len(items)} 条\n"
        result += "-" * 30 + "\n"

        for item in items[:20]:
            index = item.get("index", "-")
            title = item.get("title", "无标题")
            hot_value = item.get("hot_value", "")

            hot_info = f"（热度：{hot_value}）" if hot_value else ""
            result += f"{index}. {title}{hot_info}\n"

        return result

    except requests.exceptions.Timeout:
        return f"查询 {platform} 热榜超时，请稍后重试。"
    except requests.exceptions.RequestException as e:
        return f"查询热榜时网络错误：{e}"
    except (KeyError, json.JSONDecodeError) as e:
        return f"解析热榜数据失败：{e}"

# 答案之书
def answer_book(question: str=""):
    url='https://uapis.cn/api/v1/answerbook/ask?'
    params={
        'question': question,
    }
    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        result = resp.json()
        return result
    except Exception as e:
        print(f"请求异常：",e)
        return str(e)


# 查询b站用户信息
def query_user(uid):
    response = requests.get(
        'https://uapis.cn/api/v1/social/bilibili/userinfo',
        params={'uid': uid},
    ).json()

    if 'code' in response:
        return f"查询失败：{response.get('message')}"

    name = response.get('name', '未知')
    sex = response.get('sex', '保密')
    level = response.get('level', '未知')
    return f'昵称:{name}   性别:{sex}   B站等级:{level}'


# 注册工具函数
TOOLS = {
    "get_month": get_month,
    "get_holidays": get_holidays,
    "get_weather": get_weather,
    "get_hotboard": get_hotboard,
    "answer_book": answer_book,
    "query_user": query_user,
}


############################ 大模型调用 & JSON 解析 ############################
def call_llm(prompt: str) -> str:
    """调用大模型返回文本结果。"""
    result = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
    )
    return result.choices[0].message.content


def parse_json(json_str: str):
    """将大模型输出的 JSON 字符串解析为 (thought, action, action_output)。"""
    try:
        start = json_str.find("{")
        end = json_str.rfind("}")
        data = json.loads(json_str[start:end + 1])
        return data.get("thought", ""), data.get("action", ""), data.get("action_output", "")
    except Exception:
        return "", "", ""


def build_prompt(content: str, question: str) -> str:
    """构建 ReAct 提示词模板。"""
    return f"""
    你是一个react智能体，请严格按照JSON的格式输出内容，严禁输出其他的无关的内容
    可使用的工具:
        - get_month: 无参数，获取当前的月份
        - get_holidays:有参数，获取月份的假期情况,(参数格式："4月")例如:"4月",查询4月的假期情况
        - get_weather:有参数，获取某个城市的天气，(参数格式："北京")例如："北京"，查询北京的天气情况
        - answer_book：有参数，带有主观色彩的问题，根据答案之书，随机给出答案
        - get_hotboard: 查询指定平台的实时热榜/热搜。参数为平台标识，例如："weibo"、"zhihu"、"bilibili"、"douyin"。
        - query_user:有参数，通过一个用户的UID（那一串纯数字ID），你可以查询到该用户的昵称、性别、头像、等级、签名等一系列公开的基本信息。
        - Final_Answer:结束或者给出最后的回答

    历史上下文信息:
    {content}
    问题:
    {question}
    输出的格式如下:
    {{
        "thought":"你的思考内容",
        "action":"工具名或Final_Answer",
        "action_output":"参数或者答案"
    }}

    """


############################ ReAct 流式核心 ############################
def react_stream(question: str, max_step: int = 5) -> Iterator[Dict[str, Any]]:
    """逐步产出 ReAct 事件：step / observation / final / error。

    每次调用使用独立的 history，服务无状态、天然可并发。
    """
    history = []

    for i in range(max_step):
        step_no = i + 1
        logger.info("ReAct 第 %s 轮 | 任务: %s", step_no, question)

        # 拼接历史记忆（修复原脚本 `"\n", join(history)` 的元组 bug）
        content = "\n".join(history)
        prompt = build_prompt(content, question)

        try:
            result = call_llm(prompt)
        except Exception as e:
            logger.exception("大模型调用失败")
            yield {"type": "error", "message": f"大模型调用失败：{e}"}
            return

        thought, action, action_output = parse_json(result or "")

        # JSON 解析失败：提示并进入下一轮重试
        if not thought or not action:
            logger.warning("第 %s 轮 JSON 解析失败: %r", step_no, result)
            yield {"type": "error", "message": f"第 {step_no} 轮 JSON 解析失败，正在重试…"}
            continue

        # 产出本轮的思考与行动
        yield {
            "type": "step",
            "step": step_no,
            "thought": thought,
            "action": action,
            "action_output": action_output,
        }
        history.append(f"thought:{thought},action:{action},action_output:{action_output}")

        # 最终回答
        if action == "Final_Answer":
            answer = action_output if isinstance(action_output, str) else json.dumps(action_output, ensure_ascii=False)
            logger.info("ReAct 结束 | 最终答案: %s", answer)
            yield {"type": "final", "answer": answer}
            return

        # 调用工具获得上下文补充
        if action in TOOLS:
            try:
                res = TOOLS[action](action_output) if action_output else TOOLS[action]()
            except Exception as e:
                res = "当前调用工具失败"
                logger.warning("工具 %s 调用失败: %s", action, e)
        else:
            res = "工具不存在"

        logger.info("ReAct 观察 | %s -> %s", action, res)
        yield {"type": "observation", "step": step_no, "tool": action, "observation": str(res)}
        history.append(f"Observation:{res}")

    # 达到最大轮数
    msg = "达到最大的执行轮数，结束整个循环"
    logger.info(msg)
    yield {"type": "error", "message": msg}
