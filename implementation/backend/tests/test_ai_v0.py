import pytest

from app.ai.service import get_real_ai_service

GUIDE = dict(knowledge_id="guide_card", version=1, chunk_id="card_1",
             title="校园卡补办指南", source="合成示例", excerpt="请到一号窗口补办校园卡。")


def ask(question, chunks):
    return get_real_ai_service().generate_answer(
        dict(request_id="q1", question=question, chunks=chunks))


@pytest.mark.parametrize("guide", [GUIDE, dict(GUIDE, version=2, chunk_id="card_2",
                                             excerpt="请到二号窗口补办校园卡。")])
def test_answer_is_from_current_chunk(guide):
    result = ask("校园卡在哪里补办？", [dict(GUIDE, excerpt="借阅指南"), guide])
    assert result == dict(request_id="q1", status="ANSWERED",
                          answer=guide["excerpt"], citations=[guide])


@pytest.mark.parametrize("question,chunks", [
    ("图书馆几点关门？", [GUIDE]), ("校园卡在哪里补办？", []),
    ("校园卡怎么充值？", [GUIDE]), ("校园卡在哪里补办？", [dict(GUIDE, excerpt="缴费办法")]),
])
def test_no_evidence(question, chunks):
    assert ask(question, chunks) == dict(request_id="q1", status="NO_EVIDENCE",
                                        answer="暂无相关依据", citations=[])
