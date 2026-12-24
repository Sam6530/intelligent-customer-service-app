"""V0 离线问答。仅摘录本次请求提供的校园卡补办指南。"""
from typing import Any

_FIELDS = ("knowledge_id", "version", "chunk_id", "title", "source", "excerpt")


class GuideService:
    def generate_answer(self, req: dict[str, Any]) -> dict[str, Any]:
        question = "".join(req["question"].split())
        request_id = req["request_id"]
        if "校园卡" in question and "补办" in question:
            for chunk in req["chunks"]:
                if not all(chunk.get(key) for key in _FIELDS):
                    continue
                text = chunk["excerpt"]
                if "校园卡" in text and "补办" in text:
                    return {
                        "request_id": request_id,
                        "status": "ANSWERED",
                        "answer": text,
                        "citations": [{key: chunk[key] for key in _FIELDS}],
                    }
        return {"request_id": request_id, "status": "NO_EVIDENCE",
                "answer": "暂无相关依据", "citations": []}


def get_real_ai_service() -> GuideService:
    return GuideService()
