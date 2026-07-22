from __future__ import annotations

import pytest
from pydantic import TypeAdapter

from image_index.application.dto import RemoteActivity
from image_index.infrastructure.providers.openai_compatible import CONTENT_JSON_SCHEMA

CONTENT_CASES = [
    ("人物", "室内", ["交谈"], ["人物"]),
    ("风景", "湖边", [], ["山", "湖泊"]),
    ("街景", "雨夜街道", ["步行"], ["人物", "车辆"]),
    ("演出", "舞台", ["演奏"], ["人物", "乐器"]),
    ("运动", "球场", ["比赛"], ["运动员"]),
    ("动物", "雪地", ["行走"], ["猫"]),
    ("食物", "餐桌", ["用餐"], ["菜肴"]),
    ("建筑", "城市", [], ["建筑"]),
    ("交通", "公路", ["行驶"], ["汽车"]),
    ("截图", "桌面软件", ["编辑"], ["用户界面"]),
    ("文档", "扫描页面", ["阅读"], ["文字"]),
    ("图表", "数据面板", ["分析"], ["图表"]),
    ("地图", "导航界面", ["导航"], ["地图"]),
    ("商品", "展示台", [], ["商品"]),
    ("室内", "客厅", [], ["家具"]),
    ("植物", "花园", [], ["花卉"]),
    ("海洋", "海岸", ["冲浪"], ["人物", "海浪"]),
    ("天空", "户外", [], ["云"]),
    ("机械", "工作台", ["维修"], ["机械部件"]),
    ("手工", "工作室", ["制作"], ["工具"]),
    ("多人", "会议室", ["讨论"], ["人物"]),
    ("儿童", "游乐场", ["玩耍"], ["人物"]),
    ("宠物", "住宅", ["休息"], ["狗"]),
    ("拼图", "多场景拼接", [], ["多幅图片"]),
    ("动画", "连续帧", ["移动"], ["动画角色"]),
    ("长图", "纵向页面", ["浏览"], ["页面内容"]),
    ("模糊图", "未知场景", [], ["未知主体"]),
    ("低光", "夜间室内", [], ["人物"]),
    ("空白", "纯色背景", [], ["无明确主体"]),
    ("自然", "森林", ["徒步"], ["人物", "树木"]),
]


@pytest.mark.parametrize(("theme", "scene", "activities", "subjects"), CONTENT_CASES)
def test_content_contract_examples(
    theme: str, scene: str, activities: list[str], subjects: list[str]
) -> None:
    payload = {
        "themes": [theme],
        "scene": scene,
        "activities": activities,
        "subject_categories": subjects,
        "description": f"一张关于{theme}的图片。",
        "confidence": 0.8,
    }
    schema = CONTENT_JSON_SCHEMA
    required = set(schema["required"])
    assert required <= payload.keys()
    assert schema["additionalProperties"] is False
    TypeAdapter(float).validate_python(payload["confidence"])


def test_remote_activity_only_becomes_a_batch_for_multiple_requests() -> None:
    single = RemoteActivity(
        visible=True,
        task_name="分析 sample.jpg",
        total_requests=1,
        completed_requests=1,
    )
    batch = RemoteActivity(
        visible=True,
        task_name="同步内容特征",
        total_requests=4,
        completed_requests=3,
    )

    assert not single.is_batch
    assert single.progress == 1.0
    assert batch.is_batch
    assert batch.progress == 0.75
